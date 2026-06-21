import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes import (
    audit,
    auth,
    campaigns,
    messages,
    overview,
    reports,
    settings_routes,
    stoplist,
    system,
    templates,
    users,
)
from app.config import AppConfig, load_config
from app.domain.dispatch import Gateways
from app.domain.errors import Conflict, Invalid, NotFound
from app.infra.clock import SystemClock
from app.infra.db import make_engine, make_session_factory
from app.infra.mobizon.client import DryRunGateway, MobizonGateway
from app.worker.loop import WorkerState, run_worker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def create_app(config: AppConfig | None = None) -> FastAPI:
    app_config = config or load_config()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(app_config.database_url)
        factory = make_session_factory(engine)
        clock = SystemClock()
        http_client = httpx.AsyncClient()
        gateways = Gateways(
            real=MobizonGateway(app_config.mobizon_base_url, app_config.mobizon_api_key, http_client),
            dry_run=DryRunGateway(),
        )
        worker_state = WorkerState()

        app.state.config = app_config
        app.state.engine = engine
        app.state.session_factory = factory
        app.state.clock = clock
        app.state.gateways = gateways
        app.state.worker_state = worker_state

        worker_task: asyncio.Task[None] | None = None
        if app_config.worker_enabled:
            worker_task = asyncio.create_task(
                run_worker(
                    engine,
                    factory,
                    gateways,
                    clock,
                    worker_state,
                    app_config.sms_force_dry_run,
                    app_config.worker_tick_seconds,
                )
            )
        try:
            yield
        finally:
            if worker_task is not None:
                worker_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await worker_task
            await http_client.aclose()
            await engine.dispose()

    app = FastAPI(title="Atamura SMS", lifespan=lifespan, docs_url=None, redoc_url=None)

    @app.exception_handler(NotFound)
    async def not_found_handler(_request: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": exc.message})

    @app.exception_handler(Conflict)
    async def conflict_handler(_request: Request, exc: Conflict) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": exc.message})

    @app.exception_handler(Invalid)
    async def invalid_handler(_request: Request, exc: Invalid) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": exc.message})

    api = "/api/v1"
    app.include_router(auth.router, prefix=api)
    app.include_router(users.router, prefix=api)
    app.include_router(templates.router, prefix=api)
    app.include_router(settings_routes.router, prefix=api)
    app.include_router(campaigns.router, prefix=api)
    app.include_router(messages.router, prefix=api)
    app.include_router(reports.router, prefix=api)
    app.include_router(overview.router, prefix=api)
    app.include_router(stoplist.router, prefix=api)
    app.include_router(audit.router, prefix=api)
    app.include_router(system.router, prefix="/api")
    return app


app = create_app()

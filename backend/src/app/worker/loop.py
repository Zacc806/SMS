import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.domain.dispatch import Gateways, dispatch_once, launch_due_stages
from app.domain.reconcile import mark_stuck_as_in_doubt, reconcile_in_doubt_once
from app.domain.status_poll import poll_statuses_once
from app.infra.clock import Clock
from app.infra.db import try_advisory_lock

logger = logging.getLogger("app.worker")


@dataclass
class WorkerState:
    last_tick_at: datetime | None = None
    running: bool = False


async def worker_tick(
    factory: async_sessionmaker[AsyncSession],
    gateways: Gateways,
    clock: Clock,
    force_dry_run: bool,
    tick_seconds: float,
) -> None:
    launched = await launch_due_stages(factory, clock)
    if launched:
        logger.info("launched %d scheduled stage(s)", launched)
    sent = await dispatch_once(factory, gateways, clock, force_dry_run, tick_seconds)
    if sent:
        logger.info("dispatched %d message(s)", sent)
    await reconcile_in_doubt_once(factory, gateways, clock)
    await poll_statuses_once(factory, gateways, clock)


async def run_worker(
    engine: AsyncEngine,
    factory: async_sessionmaker[AsyncSession],
    gateways: Gateways,
    clock: Clock,
    state: WorkerState,
    force_dry_run: bool,
    tick_seconds: float,
) -> None:
    # The advisory-lock connection is held open for the worker's lifetime: the lock
    # guarantees a single dispatcher even if a second app instance is started by mistake.
    async with engine.connect() as lock_conn:
        if not await try_advisory_lock(lock_conn):
            logger.error("another worker holds the advisory lock; worker NOT started")
            return
        stuck = await mark_stuck_as_in_doubt(factory)
        if stuck:
            logger.warning("recovered %d message(s) stuck in 'sending' -> in_doubt", stuck)
        state.running = True
        logger.info("worker loop started (tick=%ss)", tick_seconds)
        try:
            while True:
                try:
                    await worker_tick(factory, gateways, clock, force_dry_run, tick_seconds)
                    state.last_tick_at = clock.now()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("worker tick failed")
                await asyncio.sleep(tick_seconds)
        except asyncio.CancelledError:
            state.running = False
            raise

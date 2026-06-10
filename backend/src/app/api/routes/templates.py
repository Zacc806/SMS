from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from app.api.deps import Admin, Db, Viewer, client_ip, get_clock
from app.api.schemas import PreviewOut, PreviewRequest, SegmentsOut, TemplateOut, TemplateUpdate
from app.domain.rendering import render_template
from app.domain.segments import sms_segments
from app.infra.audit import record_audit
from app.infra.clock import Clock
from app.infra.models import Template

router = APIRouter(prefix="/templates", tags=["templates"])


def _template_out(template: Template, clock: Clock) -> TemplateOut:
    rendered = render_template(template.text, clock.now())
    info = sms_segments(rendered)
    return TemplateOut(
        stage_no=template.stage_no,
        text=template.text,
        rendered_example=rendered,
        segments_info=SegmentsOut(encoding=info.encoding, chars=info.chars, segments=info.segments),
        updated_at=template.updated_at,
    )


@router.get("")
async def list_templates(
    db: Db, _user: Viewer, clock: Annotated[Clock, Depends(get_clock)]
) -> list[TemplateOut]:
    rows = (await db.execute(select(Template).order_by(Template.stage_no))).scalars().all()
    return [_template_out(t, clock) for t in rows]


@router.put("/{stage_no}")
async def update_template(
    stage_no: int,
    body: TemplateUpdate,
    request: Request,
    db: Db,
    admin: Admin,
    clock: Annotated[Clock, Depends(get_clock)],
) -> TemplateOut:
    template = (
        await db.execute(select(Template).where(Template.stage_no == stage_no))
    ).scalar_one_or_none()
    if template is None:
        raise HTTPException(status_code=404, detail="Шаблон не найден")
    template.text = body.text
    template.updated_by = admin.id
    record_audit(
        db, user_id=admin.id, action="template.update", entity_type="template",
        entity_id=str(stage_no), payload={"text": body.text}, ip=client_ip(request),
    )
    await db.commit()
    await db.refresh(template)
    return _template_out(template, clock)


@router.post("/preview")
async def preview(
    body: PreviewRequest, _user: Viewer, clock: Annotated[Clock, Depends(get_clock)]
) -> PreviewOut:
    rendered = render_template(body.text, clock.now())
    info = sms_segments(rendered)
    return PreviewOut(
        rendered_example=rendered,
        segments_info=SegmentsOut(encoding=info.encoding, chars=info.chars, segments=info.segments),
    )

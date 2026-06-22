from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.domain.states import CampaignStatus, MessageStatus, Role, StageStatus


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


class LoginRequest(BaseModel):
    login: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: int
    login: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime


class UserCreate(BaseModel):
    login: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_.@-]+$")
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=128)
    role: Role


class UserPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=128)
    role: Role | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    is_active: bool | None = None


class SegmentsOut(BaseModel):
    encoding: Literal["GSM-7", "UCS-2"]
    chars: int
    segments: int


class TemplateOut(BaseModel):
    stage_no: int
    text: str
    rendered_example: str
    segments_info: SegmentsOut
    updated_at: datetime


class TemplateUpdate(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class PreviewRequest(BaseModel):
    text: str = Field(max_length=1000)


class PreviewOut(BaseModel):
    rendered_example: str
    segments_info: SegmentsOut


class SettingsOut(BaseModel):
    stage2_delay_days: int
    stage3_delay_days: int
    quiet_start: str
    quiet_end: str
    sender_name: str
    send_rate_per_minute: int
    dry_run: bool
    sending_halted: dict[str, Any] | None
    status_poll_minutes: int


class SettingsPatch(BaseModel):
    stage2_delay_days: int | None = None
    stage3_delay_days: int | None = None
    quiet_start: str | None = None
    quiet_end: str | None = None
    sender_name: str | None = None
    send_rate_per_minute: int | None = None
    dry_run: bool | None = None
    status_poll_minutes: int | None = None


class UploadErrorRow(BaseModel):
    row: int
    raw_phone: str
    raw_object: str
    code: Literal["invalid_phone", "duplicate_in_file", "stop_listed", "empty_object"]
    message: str


class UploadReportOut(BaseModel):
    upload_id: int
    filename: str
    total_rows: int
    valid: int
    invalid: int
    duplicates: int
    stoplisted: int
    new_vs_previous_stage: int
    applied: bool
    errors: list[UploadErrorRow]


class StageCounters(BaseModel):
    total: int = 0
    queued: int = 0
    sending: int = 0
    sent: int = 0
    delivered: int = 0
    undelivered: int = 0
    expired: int = 0
    status_unknown: int = 0
    failed: int = 0
    cancelled: int = 0
    in_doubt: int = 0


class StageOut(BaseModel):
    id: int
    stage_no: int
    status: StageStatus
    scheduled_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    recipients_count: int
    suggested_at: datetime | None
    last_upload: UploadReportOut | None
    counters: StageCounters


class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class CampaignRename(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class CampaignOut(BaseModel):
    id: int
    name: str
    status: CampaignStatus
    created_at: datetime
    completed_at: datetime | None
    stages: list[StageOut]


class CampaignListItem(BaseModel):
    id: int
    name: str
    status: CampaignStatus
    created_at: datetime
    stage_statuses: list[StageStatus]
    recipients_total: int


class ScheduleRequest(BaseModel):
    scheduled_at: datetime


class ConfirmUploadRequest(BaseModel):
    upload_id: int


class MessageOut(BaseModel):
    id: int
    campaign_id: int
    campaign_name: str
    stage_no: int
    phone: str
    object_name: str
    text: str | None
    status: MessageStatus
    attempts: int
    sent_at: datetime | None
    final_status_at: datetime | None
    provider_message_id: str | None
    provider_status: str | None
    segments: int | None
    last_error: str | None
    is_dry_run: bool
    created_at: datetime


class PhoneHistoryOut(BaseModel):
    phone: str
    in_stop_list: bool
    total_messages: int
    messages: list[MessageOut]


class ReportRow(BaseModel):
    stage_no: int
    total: int
    delivered: int
    undelivered: int
    failed: int
    pending: int
    delivered_pct: float


class ReportOut(BaseModel):
    campaign_id: int
    campaign_name: str
    rows: list[ReportRow]
    total_sent: int
    total_delivered: int
    delivered_pct: float


class StopListItem(BaseModel):
    phone: str
    reason: str
    added_at: datetime


class StopListAdd(BaseModel):
    phones: list[str] = Field(min_length=1, max_length=10000)
    reason: str = Field(default="", max_length=200)


class StopListAddResult(BaseModel):
    added: int
    invalid: list[str]


class AuditOut(BaseModel):
    id: int
    user_id: int | None
    user_login: str | None
    action: str
    entity_type: str
    entity_id: str
    payload: dict[str, Any]
    ip: str | None
    created_at: datetime


class BalanceOut(BaseModel):
    balance: str
    currency: str


class TestSendRequest(BaseModel):
    phone: str


class TestSendOut(BaseModel):
    phone: str
    provider_message_id: str
    dry_run: bool


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    db: bool
    worker_heartbeat_age_seconds: float | None


class OkOut(BaseModel):
    ok: bool = True


class OverviewStage(BaseModel):
    stage_no: int
    status: StageStatus
    total: int
    delivered: int
    undelivered: int
    failed: int
    pending: int


class OverviewCampaign(BaseModel):
    id: int
    name: str
    status: CampaignStatus
    total: int
    delivered: int
    undelivered: int
    failed: int
    pending: int
    cancelled: int
    delivered_pct: float
    stages: list[OverviewStage] = []


class OverviewOut(BaseModel):
    campaigns: list[OverviewCampaign]
    dry_run: bool
    sending_halted: dict[str, Any] | None
    sender_name: str
    send_rate_per_minute: int
    quiet_start: str
    quiet_end: str
    balance: str | None = None
    balance_currency: str | None = None
    worker_ok: bool
    worker_heartbeat_age_seconds: float | None = None

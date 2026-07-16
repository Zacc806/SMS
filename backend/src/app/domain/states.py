from enum import StrEnum


class Role(StrEnum):
    admin = "admin"
    operator = "operator"
    viewer = "viewer"


class CampaignStatus(StrEnum):
    draft = "draft"
    active = "active"
    paused = "paused"
    completed = "completed"
    cancelled = "cancelled"


class StageStatus(StrEnum):
    pending = "pending"
    list_uploaded = "list_uploaded"
    scheduled = "scheduled"
    sending = "sending"
    done = "done"
    skipped = "skipped"


class MessageStatus(StrEnum):
    queued = "queued"
    sending = "sending"
    sent = "sent"
    delivered = "delivered"
    undelivered = "undelivered"
    expired = "expired"
    status_unknown = "status_unknown"
    failed = "failed"
    cancelled = "cancelled"
    in_doubt = "in_doubt"


CAMPAIGN_TRANSITIONS: dict[CampaignStatus, frozenset[CampaignStatus]] = {
    CampaignStatus.draft: frozenset({CampaignStatus.active, CampaignStatus.cancelled}),
    CampaignStatus.active: frozenset(
        {CampaignStatus.paused, CampaignStatus.completed, CampaignStatus.cancelled}
    ),
    CampaignStatus.paused: frozenset({CampaignStatus.active, CampaignStatus.cancelled}),
    CampaignStatus.completed: frozenset(),
    CampaignStatus.cancelled: frozenset(),
}

STAGE_TRANSITIONS: dict[StageStatus, frozenset[StageStatus]] = {
    StageStatus.pending: frozenset({StageStatus.list_uploaded, StageStatus.skipped}),
    StageStatus.list_uploaded: frozenset(
        {StageStatus.scheduled, StageStatus.sending, StageStatus.skipped}
    ),
    StageStatus.scheduled: frozenset(
        {StageStatus.list_uploaded, StageStatus.sending, StageStatus.skipped}
    ),
    StageStatus.sending: frozenset({StageStatus.done}),
    # done -> sending: a requeue reopens a closed stage, otherwise the dispatcher
    # (which only picks from 'sending' stages) would never see the message again.
    StageStatus.done: frozenset({StageStatus.sending}),
    StageStatus.skipped: frozenset(),
}

MESSAGE_TRANSITIONS: dict[MessageStatus, frozenset[MessageStatus]] = {
    MessageStatus.queued: frozenset({MessageStatus.sending, MessageStatus.cancelled}),
    MessageStatus.sending: frozenset(
        {MessageStatus.sent, MessageStatus.queued, MessageStatus.failed, MessageStatus.in_doubt}
    ),
    MessageStatus.sent: frozenset(
        {
            MessageStatus.delivered,
            MessageStatus.undelivered,
            MessageStatus.expired,
            MessageStatus.status_unknown,
        }
    ),
    MessageStatus.in_doubt: frozenset({MessageStatus.sent, MessageStatus.queued}),
    MessageStatus.failed: frozenset({MessageStatus.queued}),
    MessageStatus.status_unknown: frozenset({MessageStatus.queued}),
    MessageStatus.delivered: frozenset(),
    MessageStatus.undelivered: frozenset(),
    MessageStatus.expired: frozenset(),
    MessageStatus.cancelled: frozenset(),
}

MESSAGE_TERMINAL = frozenset(
    {
        MessageStatus.delivered,
        MessageStatus.undelivered,
        MessageStatus.expired,
        MessageStatus.status_unknown,
        MessageStatus.failed,
        MessageStatus.cancelled,
    }
)

REQUEUEABLE = frozenset({MessageStatus.failed, MessageStatus.in_doubt, MessageStatus.status_unknown})

# Terminal campaign states: nothing can move them back to 'active', so a requeue there
# could never dispatch. Refuse it instead of parking the message in 'queued' forever.
REQUEUE_BLOCKING_CAMPAIGN = frozenset({CampaignStatus.completed, CampaignStatus.cancelled})


def can_transition[T](table: dict[T, frozenset[T]], frm: T, to: T) -> bool:
    return to in table[frm]

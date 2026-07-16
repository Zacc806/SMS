from app.domain.states import (
    CAMPAIGN_TRANSITIONS,
    MESSAGE_TERMINAL,
    MESSAGE_TRANSITIONS,
    STAGE_TRANSITIONS,
    CampaignStatus,
    MessageStatus,
    StageStatus,
    can_transition,
)


def test_campaign_pause_resume() -> None:
    assert can_transition(CAMPAIGN_TRANSITIONS, CampaignStatus.active, CampaignStatus.paused)
    assert can_transition(CAMPAIGN_TRANSITIONS, CampaignStatus.paused, CampaignStatus.active)
    assert not can_transition(CAMPAIGN_TRANSITIONS, CampaignStatus.completed, CampaignStatus.active)


def test_stage_cannot_reupload_after_sending() -> None:
    assert not can_transition(STAGE_TRANSITIONS, StageStatus.sending, StageStatus.list_uploaded)
    assert can_transition(STAGE_TRANSITIONS, StageStatus.scheduled, StageStatus.list_uploaded)


def test_stage_launch_paths() -> None:
    assert can_transition(STAGE_TRANSITIONS, StageStatus.list_uploaded, StageStatus.sending)
    assert can_transition(STAGE_TRANSITIONS, StageStatus.scheduled, StageStatus.sending)
    assert not can_transition(STAGE_TRANSITIONS, StageStatus.pending, StageStatus.sending)


def test_stage_reopens_for_requeue() -> None:
    assert can_transition(STAGE_TRANSITIONS, StageStatus.done, StageStatus.sending)
    assert not can_transition(STAGE_TRANSITIONS, StageStatus.skipped, StageStatus.sending)


def test_message_retry_and_requeue() -> None:
    assert can_transition(MESSAGE_TRANSITIONS, MessageStatus.sending, MessageStatus.queued)
    assert can_transition(MESSAGE_TRANSITIONS, MessageStatus.failed, MessageStatus.queued)
    assert can_transition(MESSAGE_TRANSITIONS, MessageStatus.in_doubt, MessageStatus.sent)
    assert not can_transition(MESSAGE_TRANSITIONS, MessageStatus.delivered, MessageStatus.queued)


def test_terminal_states_have_no_auto_exits() -> None:
    for status in MESSAGE_TERMINAL - {MessageStatus.failed, MessageStatus.status_unknown}:
        assert MESSAGE_TRANSITIONS[status] == frozenset()

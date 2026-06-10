from datetime import UTC, datetime, time

import pytest

from app.domain.quiet_hours import is_send_window

START = time(9, 0)
END = time(20, 0)


def almaty_utc(hour: int, minute: int) -> datetime:
    return datetime(2026, 6, 10, hour, minute, tzinfo=UTC) - (
        datetime(2026, 6, 10, 5, 0, tzinfo=UTC) - datetime(2026, 6, 10, 0, 0, tzinfo=UTC)
    )


@pytest.mark.parametrize(
    ("hour", "minute", "expected"),
    [(8, 59, False), (9, 0, True), (12, 0, True), (19, 59, True), (20, 0, False), (23, 0, False)],
)
def test_window_edges_in_almaty_time(hour: int, minute: int, expected: bool) -> None:
    assert is_send_window(almaty_utc(hour, minute), START, END) is expected


def test_overnight_window() -> None:
    assert is_send_window(almaty_utc(23, 0), time(22, 0), time(6, 0)) is True
    assert is_send_window(almaty_utc(12, 0), time(22, 0), time(6, 0)) is False

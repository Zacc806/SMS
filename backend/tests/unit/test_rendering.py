from datetime import UTC, datetime

from app.domain.rendering import ALMATY, payment_deadline, render_template

STAGE3 = (
    "Уважаемый собственник! Напоминаем о задолженности по эксплуатационным расходам ЖК. "
    "При неоплате до {дата} долг будет передан на судебное взыскание."
)


def test_deadline_is_tenth_of_next_month() -> None:
    now = datetime(2026, 6, 15, 12, 0, tzinfo=ALMATY)
    assert payment_deadline(now).isoformat() == "2026-07-10"


def test_december_rolls_to_january() -> None:
    now = datetime(2026, 12, 31, 23, 59, tzinfo=ALMATY)
    assert payment_deadline(now).isoformat() == "2027-01-10"


def test_render_substitutes_date_in_almaty_tz() -> None:
    utc_evening = datetime(2026, 6, 30, 20, 0, tzinfo=UTC)
    rendered = render_template(STAGE3, utc_evening)
    assert "до 10.08.2026" in rendered
    assert "{дата}" not in rendered


def test_render_without_placeholder_is_identity() -> None:
    now = datetime(2026, 6, 10, 10, 0, tzinfo=UTC)
    assert render_template("Оплатите вовремя.", now) == "Оплатите вовремя."

from datetime import date, datetime
from zoneinfo import ZoneInfo

ALMATY = ZoneInfo("Asia/Almaty")
DATE_PLACEHOLDER = "{дата}"


def payment_deadline(now_local: datetime) -> date:
    if now_local.month == 12:
        return date(now_local.year + 1, 1, 10)
    return date(now_local.year, now_local.month + 1, 10)


def format_deadline(deadline: date) -> str:
    return deadline.strftime("%d.%m.%Y")


def render_template(template: str, now_utc: datetime) -> str:
    now_local = now_utc.astimezone(ALMATY)
    return template.replace(DATE_PLACEHOLDER, format_deadline(payment_deadline(now_local)))

from datetime import datetime, time

from app.domain.rendering import ALMATY


def is_send_window(now_utc: datetime, start: time, end: time) -> bool:
    t = now_utc.astimezone(ALMATY).time()
    if start <= end:
        return start <= t < end
    return t >= start or t < end

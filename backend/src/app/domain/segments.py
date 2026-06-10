from dataclasses import dataclass
from typing import Literal

_GSM_BASIC = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
_GSM_EXTENSION = set("^{}\\[~]|€")

GSM_SINGLE = 160
GSM_MULTI = 153
UCS2_SINGLE = 70
UCS2_MULTI = 67


@dataclass(frozen=True)
class SegmentInfo:
    encoding: Literal["GSM-7", "UCS-2"]
    chars: int
    segments: int


def sms_segments(text: str) -> SegmentInfo:
    if all(c in _GSM_BASIC or c in _GSM_EXTENSION for c in text):
        septets = sum(2 if c in _GSM_EXTENSION else 1 for c in text)
        if septets <= GSM_SINGLE:
            return SegmentInfo("GSM-7", septets, 1 if septets else 0)
        return SegmentInfo("GSM-7", septets, -(-septets // GSM_MULTI))
    units = sum(2 if ord(c) > 0xFFFF else 1 for c in text)
    if units <= UCS2_SINGLE:
        return SegmentInfo("UCS-2", units, 1 if units else 0)
    return SegmentInfo("UCS-2", units, -(-units // UCS2_MULTI))

import re

# KZ mobile operator codes (Kcell/Activ, Beeline, Tele2/Altel, izi); geographic
# codes like 727 (Almaty) or 717 (Astana) also start with 7 and must be rejected.
MOBILE_PREFIXES = frozenset(
    {"700", "701", "702", "705", "706", "707", "708", "747", "771", "775", "776", "777", "778"}
)


def normalize_kz(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11 and digits[0] in "78":
        national = digits[1:]
    elif len(digits) == 10:
        national = digits
    else:
        return None
    if national[:3] not in MOBILE_PREFIXES:
        return None
    return f"+7{national}"

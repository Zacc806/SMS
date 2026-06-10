import pytest

from app.domain.phones import normalize_kz


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+77071234567", "+77071234567"),
        ("77071234567", "+77071234567"),
        ("87071234567", "+77071234567"),
        ("7071234567", "+77071234567"),
        ("8 (707) 123-45-67", "+77071234567"),
        ("+7 707 123 45 67", "+77071234567"),
        ("707-123-45-67", "+77071234567"),
        ("87011112233", "+77011112233"),
    ],
)
def test_normalizes_messy_formats(raw: str, expected: str) -> None:
    assert normalize_kz(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "abc",
        "8707123",
        "870712345678",
        "+77271234567"[:8],
        "123456789012345",
        "+12025551234",
        "+76011234567",
        "86011234567",
    ],
)
def test_rejects_invalid(raw: str) -> None:
    assert normalize_kz(raw) is None


def test_landline_727_is_rejected_as_non_mobile() -> None:
    assert normalize_kz("87271234567") is None

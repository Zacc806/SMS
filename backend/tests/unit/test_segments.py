from app.domain.segments import sms_segments

STAGE1 = (
    "Уважаемый собственник! Напоминаем о необходимости своевременной оплаты "
    "эксплуатационных расходов (содержание и управление домом)."
)


def test_empty_text() -> None:
    info = sms_segments("")
    assert info.segments == 0


def test_gsm_single_segment() -> None:
    info = sms_segments("Hello, payment due")
    assert info.encoding == "GSM-7"
    assert info.segments == 1


def test_gsm_boundary_160_161() -> None:
    assert sms_segments("a" * 160).segments == 1
    assert sms_segments("a" * 161).segments == 2


def test_gsm_extension_chars_count_double() -> None:
    assert sms_segments("{" * 80).chars == 160
    assert sms_segments("{" * 81).segments == 2


def test_cyrillic_is_ucs2() -> None:
    info = sms_segments("Привет")
    assert info.encoding == "UCS-2"
    assert info.segments == 1


def test_ucs2_boundaries() -> None:
    assert sms_segments("я" * 70).segments == 1
    assert sms_segments("я" * 71).segments == 2
    assert sms_segments("я" * 134).segments == 2
    assert sms_segments("я" * 135).segments == 3


def test_real_stage1_template() -> None:
    info = sms_segments(STAGE1)
    assert info.encoding == "UCS-2"
    assert info.chars == len(STAGE1)
    assert info.segments == -(-len(STAGE1) // 67)

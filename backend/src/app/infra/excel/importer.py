import io
from dataclasses import dataclass, field
from typing import Any

from openpyxl import load_workbook

from app.domain.errors import Invalid
from app.domain.phones import normalize_kz

MAX_ROWS = 50_000


@dataclass(frozen=True)
class ParsedRow:
    row: int
    phone: str
    object_name: str


@dataclass(frozen=True)
class RowError:
    row: int
    raw_phone: str
    raw_object: str
    code: str
    message: str


@dataclass
class ImportResult:
    total_rows: int = 0
    rows: list[ParsedRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    duplicates: int = 0
    stoplisted: int = 0

    @property
    def invalid(self) -> int:
        return sum(1 for e in self.errors if e.code == "invalid_phone")


def _cell_to_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    if isinstance(value, int):
        return str(value)
    return str(value).strip()


def parse_xlsx(content: bytes, stop_phones: frozenset[str]) -> ImportResult:
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise Invalid(f"Не удалось прочитать файл Excel: {exc}") from exc

    sheet = workbook.worksheets[0]
    result = ImportResult()
    seen: set[str] = set()
    for index, cells in enumerate(sheet.iter_rows(min_col=1, max_col=2, values_only=True), start=1):
        if index > MAX_ROWS:
            raise Invalid(f"Файл превышает лимит {MAX_ROWS} строк")
        raw_phone = _cell_to_str(cells[0] if len(cells) > 0 else None)
        raw_object = _cell_to_str(cells[1] if len(cells) > 1 else None)
        if not raw_phone and not raw_object:
            continue
        phone = normalize_kz(raw_phone)
        if index == 1 and phone is None:
            continue
        result.total_rows += 1
        if phone is None:
            result.errors.append(
                RowError(index, raw_phone, raw_object, "invalid_phone", "Не удалось распознать номер")
            )
            continue
        if phone in seen:
            result.duplicates += 1
            result.errors.append(
                RowError(index, raw_phone, raw_object, "duplicate_in_file", "Дубль номера в файле")
            )
            continue
        seen.add(phone)
        if phone in stop_phones:
            result.stoplisted += 1
            result.errors.append(
                RowError(index, raw_phone, raw_object, "stop_listed", "Номер в стоп-листе")
            )
            continue
        result.rows.append(ParsedRow(index, phone, raw_object))
    workbook.close()
    return result

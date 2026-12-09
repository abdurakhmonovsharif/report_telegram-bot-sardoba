"""Reading catalog files (iiko Excel exports or CSV) and planning their import.

Shared by the admin API (``POST /api/v1/{products,suppliers}/import``) and the
command line tools (``app.tools.import_products``, ``app.tools.import_suppliers``).

The planning part is pure: it compares the rows of a file with the records
already in the database and says what to create, update, leave alone and
hide. Applying the plan is the repository's job.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from app.core.product_text import clean_display_name, normalize_product_name
from app.core.units import KG, LITRE, PIECE, PORTION, unit_kind

# Units the admin panel offers; an iiko unit such as "шт." is stored as "шт".
UNIT_CHOICES = ("шт", "кг", "л", "порц")
_CANONICAL_UNIT = {PIECE: "шт", KG: "кг", LITRE: "л", PORTION: "порц"}

ALLOWED_EXTENSIONS = (".xlsx", ".xlsm", ".csv")


class CatalogFileError(ValueError):
    """The file cannot be read as a catalog; the message is shown to the admin (Russian)."""


@dataclass(frozen=True)
class CatalogKind:
    key: str
    table: str
    alias_table: str
    alias_fk: str
    code_column: str
    entity_type: str
    has_unit: bool
    has_warehouse: bool
    header_aliases: dict[str, set[str]]
    not_found: str
    name_label: str


PRODUCT_HEADERS = {
    "name": {"name", "наименование", "название", "товар", "продукт", "номенклатура"},
    "warehouse": {"warehouse", "склад", "категория", "группа", "category", "group"},
    "code": {"id", "external_id", "код", "артикул", "guid", "uuid", "code"},
    "unit": {"unit", "ед. изм", "ед.изм", "ед изм", "единица", "единица измерения"},
    "aliases": {"aliases", "синонимы", "варианты"},
}

SUPPLIER_HEADERS = {
    "name": {
        "name",
        "имя в системе",
        "поставщик",
        "наименование",
        "название",
        "контрагент",
        "supplier",
    },
    "code": {"id", "external_id", "external_code", "код", "code", "guid", "uuid"},
    "aliases": {"aliases", "синонимы", "варианты"},
}

PRODUCTS = CatalogKind(
    key="products",
    table="products",
    alias_table="product_aliases",
    alias_fk="product_id",
    code_column="external_id",
    entity_type="product",
    has_unit=True,
    has_warehouse=True,
    header_aliases=PRODUCT_HEADERS,
    not_found="Товар не найден.",
    name_label="товар",
)

SUPPLIERS = CatalogKind(
    key="suppliers",
    table="suppliers",
    alias_table="supplier_aliases",
    alias_fk="supplier_id",
    code_column="external_code",
    entity_type="supplier",
    has_unit=False,
    has_warehouse=False,
    header_aliases=SUPPLIER_HEADERS,
    not_found="Поставщик не найден.",
    name_label="поставщик",
)

KINDS = {PRODUCTS.key: PRODUCTS, SUPPLIERS.key: SUPPLIERS}


def canonical_unit(value: str | None) -> str | None:
    """"шт." -> "шт", "kg" -> "кг"; None for an empty or unknown unit."""
    kind = unit_kind(value)
    return _CANONICAL_UNIT.get(kind) if kind else None


def clean_code(value: Any) -> str | None:
    """Excel gives a numeric code as 123 or 123.0; both become "123"."""
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    return text or None


# -- reading files ---------------------------------------------------------------


def _normalize_header(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().rstrip(".:").split())


def _column_map(headers: list[Any], aliases: dict[str, set[str]]) -> dict[str, int] | None:
    mapping: dict[str, int] = {}
    for index, header in enumerate(headers):
        normalized = _normalize_header(header)
        for field_name, names in aliases.items():
            if field_name not in mapping and normalized in names:
                mapping[field_name] = index
                break
    return mapping if "name" in mapping else None


def _raw_rows(content: bytes, filename: str) -> list[list[Any]]:
    suffix = Path(filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise CatalogFileError("Поддерживаются только файлы .xlsx и .csv.")
    if suffix in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook

        try:
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:  # zipfile.BadZipFile, KeyError, InvalidFileException...
            raise CatalogFileError("Не удалось прочитать Excel-файл. Сохраните его в формате .xlsx.") from exc
        try:
            return [list(row) for row in workbook.active.iter_rows(values_only=True)]
        finally:
            workbook.close()

    for encoding in ("utf-8-sig", "cp1251"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise CatalogFileError("Не удалось прочитать CSV-файл: неизвестная кодировка.")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return [list(row) for row in csv.reader(io.StringIO(text), dialect)]


def read_catalog_rows(content: bytes, filename: str, kind: CatalogKind) -> list[dict[str, str]]:
    """Rows of the file as {"name", "code", ...} dicts; rows without a name are dropped."""
    raw_rows = _raw_rows(content, filename)
    aliases = kind.header_aliases

    # The header is the first row that has a recognisable name column.
    for header_index, row in enumerate(raw_rows[:20]):
        mapping = _column_map(row, aliases)
        if mapping is not None:
            break
    else:
        names = "«Наименование»" if kind is PRODUCTS else "«Имя в системе» или «Поставщик»"
        raise CatalogFileError(f"Не найдена строка заголовков: нужна колонка {names}.")

    # iiko exports split the header over two rows ("Товар | Ед. изм." above
    # "Код | Наименование"): use the lower row and take extra columns from the upper one.
    if header_index + 1 < len(raw_rows):
        lower_mapping = _column_map(raw_rows[header_index + 1], aliases)
        if lower_mapping is not None:
            upper_header = raw_rows[header_index]
            header_index += 1
            mapping = lower_mapping
            for index, header in enumerate(upper_header):
                normalized = _normalize_header(header)
                for field_name, names in aliases.items():
                    if (
                        field_name != "name"
                        and field_name not in mapping
                        and index not in mapping.values()
                        and normalized in names
                    ):
                        mapping[field_name] = index

    rows: list[dict[str, str]] = []
    for row in raw_rows[header_index + 1 :]:
        record: dict[str, str] = {}
        for field_name, index in mapping.items():
            value = row[index] if index < len(row) else None
            if field_name == "code":
                record[field_name] = clean_code(value) or ""
            else:
                record[field_name] = str(value).strip() if value is not None else ""
        if record.get("name"):
            rows.append(record)
    return rows


def read_catalog_file(path: Path, kind: CatalogKind) -> list[dict[str, str]]:
    return read_catalog_rows(path.read_bytes(), path.name, kind)


# -- planning --------------------------------------------------------------------


@dataclass
class ImportSummary:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    deactivated: int = 0
    skipped: int = 0
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "created": self.created,
            "updated": self.updated,
            "unchanged": self.unchanged,
            "deactivated": self.deactivated,
            "skipped": self.skipped,
            "warnings": list(self.warnings),
        }


@dataclass
class ImportPlan:
    creates: list[dict[str, Any]] = field(default_factory=list)
    # (record id, changed fields)
    updates: list[tuple[int, dict[str, Any]]] = field(default_factory=list)
    # alias texts to add to a record created or found by this import: (record id or create index, aliases)
    aliases_for_existing: dict[int, list[str]] = field(default_factory=dict)
    seen_ids: set[int] = field(default_factory=set)
    summary: ImportSummary = field(default_factory=ImportSummary)


MAX_WARNINGS = 50


def _warn(summary: ImportSummary, text: str) -> None:
    if len(summary.warnings) < MAX_WARNINGS:
        summary.warnings.append(text)
    elif len(summary.warnings) == MAX_WARNINGS:
        summary.warnings.append("… и другие предупреждения.")


def plan_import(
    kind: CatalogKind,
    rows: Iterable[dict[str, str]],
    existing: Iterable[dict[str, Any]],
    *,
    normalize_warehouse=None,
    default_warehouse: str | None = None,
) -> ImportPlan:
    """Compare file rows with the records in the database.

    ``existing`` rows carry id, code, name, normalized_name, is_active and, for
    products, unit and warehouse_slug. A row is matched by code first, then by
    the normalized name. Nothing is written here.
    """
    plan = ImportPlan()
    summary = plan.summary
    records = list(existing)
    by_code = {record["code"]: record for record in records if record.get("code")}
    by_name: dict[str, dict[str, Any]] = {}
    for record in records:
        by_name.setdefault(record["normalized_name"], record)

    file_codes: dict[str, str] = {}
    file_names: dict[str, str] = {}
    created_names: set[str] = set()
    created_codes: set[str] = set()

    for line_number, row in enumerate(rows, start=1):
        name = clean_display_name(row.get("name") or "")
        normalized = normalize_product_name(name)
        if not name or not normalized:
            summary.skipped += 1
            continue
        code = clean_code(row.get("code"))

        if normalized in file_names:
            summary.skipped += 1
            _warn(summary, f"«{name}» повторяется в файле (как «{file_names[normalized]}»), строка пропущена.")
            continue
        file_names[normalized] = name

        if code and code in file_codes:
            _warn(summary, f"Код {code} повторяется («{file_codes[code]}» и «{name}»): второй загружен без кода.")
            code = None
        elif code:
            file_codes[code] = name

        unit: str | None = None
        if kind.has_unit and row.get("unit"):
            unit = canonical_unit(row.get("unit"))
            if unit is None:
                _warn(summary, f"«{name}»: неизвестная единица «{row.get('unit')}», оставлена прежняя.")
        warehouse: str | None = None
        if kind.has_warehouse:
            raw_warehouse = row.get("warehouse")
            warehouse = (normalize_warehouse(raw_warehouse) if normalize_warehouse and raw_warehouse else None) or default_warehouse
        aliases = [alias.strip() for alias in (row.get("aliases") or "").split(";") if alias.strip()]

        record = by_code.get(code) if code else None
        if record is None:
            record = by_name.get(normalized)
            if record is not None and record["id"] in plan.seen_ids:
                # Another row (with another code) already took this record.
                record = None

        if record is None:
            if code and (code in by_code or code in created_codes):
                _warn(summary, f"Код {code} уже занят, «{name}» загружен без кода.")
                code = None
            if normalized in by_name or normalized in created_names:
                summary.skipped += 1
                _warn(summary, f"«{name}» уже есть в справочнике, строка пропущена.")
                continue
            values: dict[str, Any] = {"code": code, "name": name, "normalized_name": normalized}
            if kind.has_unit:
                values["unit"] = unit
            if kind.has_warehouse:
                values["warehouse_slug"] = warehouse
            values["aliases"] = aliases
            plan.creates.append(values)
            created_names.add(normalized)
            if code:
                created_codes.add(code)
            summary.created += 1
            continue

        plan.seen_ids.add(record["id"])
        changes: dict[str, Any] = {}
        if record["name"] != name:
            other = by_name.get(normalized)
            if other is not None and other["id"] != record["id"]:
                _warn(summary, f"«{name}»: такое название уже у другой записи, название не изменено.")
            else:
                changes["name"] = name
                changes["normalized_name"] = normalized
        if code and record.get("code") != code:
            owner = by_code.get(code)
            if owner is not None and owner["id"] != record["id"]:
                _warn(summary, f"Код {code} уже занят «{owner['name']}», у «{name}» код не изменён.")
            else:
                changes["code"] = code
        if kind.has_unit and unit and record.get("unit") != unit:
            changes["unit"] = unit
        if kind.has_warehouse and warehouse and record.get("warehouse_slug") != warehouse:
            changes["warehouse_slug"] = warehouse
        if not record.get("is_active", True):
            changes["is_active"] = True
        if aliases:
            plan.aliases_for_existing[record["id"]] = aliases
        if changes:
            plan.updates.append((record["id"], changes))
            summary.updated += 1
        else:
            summary.unchanged += 1
    return plan


def ids_to_deactivate(
    existing: Iterable[dict[str, Any]],
    seen_ids: set[int],
    *,
    source: str | None = None,
) -> list[int]:
    """Active records missing from the file (only those of ``source`` when given)."""
    return [
        int(record["id"])
        for record in existing
        if record.get("is_active", True)
        and record["id"] not in seen_ids
        and (source is None or record.get("source") == source)
    ]

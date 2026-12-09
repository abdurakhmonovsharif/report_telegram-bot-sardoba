"""Load the product catalog (nomenclature) into the bot's database.

Usage:
    python -m app.tools.import_products nomenclature.xlsx
    python -m app.tools.import_products app/db/seeds/products_from_telegram.csv --source telegram_seed
    python -m app.tools.import_products export.xlsx --warehouse kitchen --deactivate-missing

The file can be an iiko nomenclature export (.xlsx) or a .csv. Columns are found
by their header, in Russian or English:

    name       Наименование / Название / Товар / name             (required)
    warehouse  Склад / Категория / warehouse                       (bar, kitchen, supplies, meat or Бар, Кухня, Средства, Мясо)
    id         Код / Артикул / Id / external_id                    (iiko product id, optional)
    unit       Ед. изм / Единица / unit                            (optional)
    aliases    Синонимы / aliases, separated by ";"                (optional)

--warehouse sets the warehouse for rows without one.
--deactivate-missing turns off products of the same --source that are not in the file.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.core.product_text import clean_display_name, extract_volume
from app.db.database import Database

HEADER_ALIASES = {
    "name": {"name", "наименование", "название", "товар", "продукт", "номенклатура"},
    "warehouse": {"warehouse", "склад", "категория", "группа", "category", "group"},
    "external_id": {"id", "external_id", "код", "артикул", "guid", "uuid", "code"},
    "unit": {"unit", "ед. изм", "ед.изм", "ед изм", "единица", "единица измерения"},
    "aliases": {"aliases", "синонимы", "варианты"},
}


def _normalize_header(value: Any) -> str:
    return str(value or "").strip().lower().rstrip(".:")


def _column_map(headers: list[Any]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for index, header in enumerate(headers):
        normalized = _normalize_header(header)
        for field, names in HEADER_ALIASES.items():
            if field not in mapping and normalized in names:
                mapping[field] = index
    if "name" not in mapping:
        raise SystemExit(f"Не найдена колонка с названием товара. Заголовки: {headers}")
    return mapping


def read_rows(path: Path) -> list[dict[str, str]]:
    if path.suffix.lower() in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook

        sheet = load_workbook(path, read_only=True, data_only=True).active
        raw_rows = [list(row) for row in sheet.iter_rows(values_only=True)]
    else:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            raw_rows = list(csv.reader(handle))

    # The header is the first row that has a recognisable name column.
    for header_index, row in enumerate(raw_rows[:20]):
        try:
            mapping = _column_map(row)
            break
        except SystemExit:
            continue
    else:
        raise SystemExit("Не найдена строка заголовков (нужна колонка «Наименование» или «name»).")

    # iiko exports split the header over two rows ("Товар | Ед. изм." above
    # "Код | Наименование"): use the lower row and take extra columns from the upper one.
    upper_header: list[Any] | None = None
    if header_index + 1 < len(raw_rows):
        try:
            lower_mapping = _column_map(raw_rows[header_index + 1])
        except SystemExit:
            lower_mapping = None
        if lower_mapping is not None:
            upper_header = raw_rows[header_index]
            header_index += 1
            mapping = lower_mapping
    if upper_header is not None:
        for index, header in enumerate(upper_header):
            normalized = _normalize_header(header)
            for field, names in HEADER_ALIASES.items():
                if field != "name" and field not in mapping and index not in mapping.values() and normalized in names:
                    mapping[field] = index

    rows: list[dict[str, str]] = []
    for row in raw_rows[header_index + 1 :]:
        record = {
            field: str(row[index]).strip() if index < len(row) and row[index] is not None else ""
            for field, index in mapping.items()
        }
        if record.get("name"):
            rows.append(record)
    return rows


async def import_products(
    *,
    settings: Settings,
    path: Path,
    source: str,
    default_warehouse: str | None,
    deactivate_missing: bool,
) -> None:
    rows = read_rows(path)
    db = Database(settings)
    await db.connect()
    try:
        kept: list[int] = []
        skipped = 0
        seen_codes: dict[str, str] = {}
        for row in rows:
            code = row.get("external_id") or ""
            if code and code in seen_codes:
                # The same code on two different products would make the second
                # overwrite the first, so keep both and import this one by name only.
                print(f"Внимание: код {code} повторяется («{seen_codes[code]}» и «{row['name']}»)")
                row = {**row, "external_id": ""}
            elif code:
                seen_codes[code] = row["name"]
            warehouse = settings.normalize_warehouse_slug(row.get("warehouse")) or default_warehouse
            name = clean_display_name(row["name"])
            if not name:
                skipped += 1
                continue
            aliases = [alias.strip() for alias in (row.get("aliases") or "").split(";") if alias.strip()]
            product_id = await db.upsert_product(
                name=name,
                warehouse_slug=warehouse,
                external_id=row.get("external_id") or None,
                unit=row.get("unit") or None,
                volume=extract_volume(name),
                source=source,
                aliases=aliases,
            )
            if product_id in kept:
                print(f"Внимание: «{name}» совпадает с уже загруженным товаром (id {product_id})")
            kept.append(product_id)
        deactivated = 0
        if deactivate_missing:
            deactivated = await db.deactivate_products_not_in(source=source, keep_ids=kept)
        print(f"Загружено товаров: {len(set(kept))}, пропущено строк: {skipped}, выключено: {deactivated}")
    finally:
        await db.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description="Import the product catalog into the bot database.")
    parser.add_argument("path", type=Path)
    parser.add_argument("--source", default="excel", help="label stored with the products, e.g. iiko_export")
    parser.add_argument("--warehouse", default=None, help="bar, kitchen, supplies or meat for rows without one")
    parser.add_argument("--deactivate-missing", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    default_warehouse = settings.normalize_warehouse_slug(args.warehouse) if args.warehouse else None
    asyncio.run(
        import_products(
            settings=settings,
            path=args.path,
            source=args.source,
            default_warehouse=default_warehouse,
            deactivate_missing=args.deactivate_missing,
        )
    )


if __name__ == "__main__":
    main()

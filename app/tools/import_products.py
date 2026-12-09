"""Load the product catalog (nomenclature) into the bot's database.

Usage:
    python -m app.tools.import_products nomenclature.xlsx
    python -m app.tools.import_products app/db/seeds/products_from_telegram.csv --source telegram_seed
    python -m app.tools.import_products export.xlsx --warehouse kitchen --deactivate-missing

The same import is in the admin panel («Товары» → «Импорт из Excel»).
The file can be an iiko nomenclature export (.xlsx) or a .csv. Columns are found
by their header, in Russian or English:

    name       Наименование / Название / Товар / name             (required)
    warehouse  Склад / Категория / warehouse                       (bar, kitchen, supplies, meat or Бар, Кухня, Средства, Мясо)
    code       Код / Артикул / Id / external_id                    (iiko product code, optional)
    unit       Ед. изм / Единица / unit                            (optional)
    aliases    Синонимы / aliases, separated by ";"                (optional)

A row is matched to a product by code first, then by name.
--warehouse sets the warehouse for rows without one.
--deactivate-missing turns off products of the same --source that are not in the file.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from app.config import get_settings
from app.services.catalog_import import PRODUCTS, read_catalog_file
from app.tools._catalog_cli import run_import


def read_rows(path: Path) -> list[dict[str, str]]:
    return read_catalog_file(path, PRODUCTS)


def main() -> None:
    parser = argparse.ArgumentParser(description="Import the product catalog into the bot database.")
    parser.add_argument("path", type=Path)
    parser.add_argument("--source", default="excel", help="label stored with the products, e.g. iiko_export")
    parser.add_argument("--warehouse", default=None, help="bar, kitchen, supplies or meat for rows without one")
    parser.add_argument("--deactivate-missing", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    default_warehouse = settings.normalize_warehouse_slug(args.warehouse) if args.warehouse else None
    raise SystemExit(
        asyncio.run(
            run_import(
                kind=PRODUCTS,
                settings=settings,
                path=args.path,
                source=args.source,
                deactivate_missing=args.deactivate_missing,
                default_warehouse=default_warehouse,
            )
        )
    )


if __name__ == "__main__":
    main()

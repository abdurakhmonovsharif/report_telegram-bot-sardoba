"""Load the supplier catalog (поставщики) into the bot's database.

Usage:
    python -m app.tools.import_suppliers "Поставщики.xlsx"
    python -m app.tools.import_suppliers suppliers.csv --deactivate-missing

The same import is in the admin panel («Поставщики» → «Импорт из Excel»).
The file is the iiko «Поставщики» export (.xlsx) or a .csv with the columns

    code   Код                                   (optional)
    name   Имя в системе / Поставщик / Наименование   (required)

Other columns (Подразделение, Ответственный) are ignored.
--deactivate-missing turns off suppliers of the same --source that are not in the file.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from app.config import get_settings
from app.services.catalog_import import SUPPLIERS
from app.tools._catalog_cli import run_import


def main() -> None:
    parser = argparse.ArgumentParser(description="Import the supplier catalog into the bot database.")
    parser.add_argument("path", type=Path)
    parser.add_argument("--source", default="excel", help="label stored with the suppliers, e.g. iiko_export")
    parser.add_argument("--deactivate-missing", action="store_true")
    args = parser.parse_args()

    raise SystemExit(
        asyncio.run(
            run_import(
                kind=SUPPLIERS,
                settings=get_settings(),
                path=args.path,
                source=args.source,
                deactivate_missing=args.deactivate_missing,
            )
        )
    )


if __name__ == "__main__":
    main()

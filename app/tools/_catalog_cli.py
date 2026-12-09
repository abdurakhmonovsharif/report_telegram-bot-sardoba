"""Shared runner for the catalog import commands (products and suppliers)."""

from __future__ import annotations

import sys
from pathlib import Path

from app.api.errors import APIError
from app.config import Settings
from app.db.catalog_repository import CatalogRepository
from app.db.database import Database
from app.services.catalog_import import CatalogKind
from app.services.catalog_service import CatalogService


async def run_import(
    *,
    kind: CatalogKind,
    settings: Settings,
    path: Path,
    source: str,
    deactivate_missing: bool,
    default_warehouse: str | None = None,
) -> int:
    db = Database(settings)
    await db.connect()
    try:
        service = CatalogService(
            CatalogRepository(db),
            kind,
            normalize_warehouse=settings.normalize_warehouse_slug,
        )
        try:
            summary = await service.import_file(
                path.read_bytes(),
                path.name,
                deactivate_missing=deactivate_missing,
                source=source,
                # Only records that came from the same source are turned off.
                deactivate_source=source,
                default_warehouse=default_warehouse,
                log=False,
            )
        except APIError as exc:
            print(f"Ошибка: {exc.message}", file=sys.stderr)
            return 1
    finally:
        await db.disconnect()

    for warning in summary.warnings:
        print(f"Внимание: {warning}")
    print(
        f"Добавлено: {summary.created}, обновлено: {summary.updated}, без изменений: {summary.unchanged}, "
        f"скрыто: {summary.deactivated}, пропущено строк: {summary.skipped}"
    )
    return 0

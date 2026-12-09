"""Admin panel CRUD and Excel import for the product and supplier catalogs.

Every change is written to the audit log and bumps the catalog version, so
the bot (same process) reloads its in-memory catalog on the next lookup.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from app.api.errors import APIError
from app.core.product_text import clean_display_name, extract_volume, normalize_product_name
from app.services import catalog_events
from app.services.catalog_import import (
    UNIT_CHOICES,
    CatalogFileError,
    CatalogKind,
    ImportSummary,
    canonical_unit,
    clean_code,
    ids_to_deactivate,
    plan_import,
    read_catalog_rows,
)

MAX_NAME_LENGTH = 255
MAX_CODE_LENGTH = 64
MAX_IMPORT_BYTES = 10 * 1024 * 1024

AuditFn = Callable[..., Awaitable[None]]


def _field_error(status_code: int, code: str, field: str, message: str) -> APIError:
    return APIError(status_code=status_code, code=code, message=message, details={"fields": {field: message}})


def public_record(kind: CatalogKind, row: dict[str, Any]) -> dict[str, Any]:
    record = {
        "id": int(row["id"]),
        "code": row.get("code"),
        "name": row.get("name"),
        "is_active": bool(row.get("is_active", True)),
        "source": row.get("source"),
        "synced_at": row.get("synced_at"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }
    if kind.has_unit:
        record["unit"] = row.get("unit")
        record["warehouse_slug"] = row.get("warehouse_slug")
    return record


class CatalogService:
    def __init__(
        self,
        repo: Any,
        kind: CatalogKind,
        *,
        audit: AuditFn | None = None,
        admin_id: int | None = None,
        normalize_warehouse: Callable[[str | None], str | None] | None = None,
    ) -> None:
        self.repo = repo
        self.kind = kind
        self.audit = audit
        self.admin_id = admin_id
        self.normalize_warehouse = normalize_warehouse

    # -- helpers -----------------------------------------------------------------

    async def _log(self, action: str, message: str, entity_id: int | None = None, meta: dict | None = None) -> None:
        if self.audit is None:
            return
        await self.audit(
            actor_type="admin",
            actor_admin_id=self.admin_id,
            action_type=action,
            entity_type=self.kind.entity_type,
            entity_id=entity_id,
            message=message,
            meta=meta,
        )

    def _changed(self) -> None:
        catalog_events.bump(self.kind.key)

    async def _require(self, record_id: int) -> dict[str, Any]:
        row = await self.repo.get(self.kind, record_id)
        if row is None:
            raise APIError(status_code=404, code="not_found", message=self.kind.not_found)
        return row

    def _clean_name(self, value: Any) -> str:
        name = clean_display_name(str(value or ""))
        if not name or not normalize_product_name(name):
            raise _field_error(422, "validation_error", "name", "Укажите наименование.")
        if len(name) > MAX_NAME_LENGTH:
            raise _field_error(422, "validation_error", "name", f"Наименование длиннее {MAX_NAME_LENGTH} символов.")
        return name

    @staticmethod
    def _clean_code(value: Any) -> str | None:
        code = clean_code(value)
        if code and len(code) > MAX_CODE_LENGTH:
            raise _field_error(422, "validation_error", "code", f"Код длиннее {MAX_CODE_LENGTH} символов.")
        return code

    @staticmethod
    def _clean_unit(value: Any) -> str | None:
        text = str(value or "").strip()
        if not text:
            return None
        unit = canonical_unit(text)
        if unit is None:
            raise _field_error(
                422,
                "validation_error",
                "unit",
                f"Недопустимая единица измерения. Возможные: {', '.join(UNIT_CHOICES)}.",
            )
        return unit

    async def _check_unique(self, *, code: str | None, normalized: str | None, exclude_id: int | None) -> None:
        if code:
            other = await self.repo.find_by_code(self.kind, code, exclude_id=exclude_id)
            if other is not None:
                raise _field_error(409, "duplicate_code", "code", f"Код «{code}» уже используется: «{other['name']}».")
        if normalized:
            other = await self.repo.find_by_name(self.kind, normalized, exclude_id=exclude_id)
            if other is not None:
                raise _field_error(
                    409,
                    "duplicate_name",
                    "name",
                    f"Запись с таким наименованием уже существует: «{other['name']}».",
                )

    # -- CRUD --------------------------------------------------------------------

    async def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: str | None = None,
        is_active: bool | None = None,
        sort: str = "name",
    ) -> tuple[list[dict[str, Any]], int]:
        page = max(page, 1)
        page_size = min(max(page_size, 1), 200)
        rows, total = await self.repo.list(
            self.kind,
            search=search,
            is_active=is_active,
            sort=sort or "name",
            limit=page_size,
            offset=(page - 1) * page_size,
        )
        return [public_record(self.kind, row) for row in rows], total

    async def get(self, record_id: int) -> dict[str, Any]:
        return public_record(self.kind, await self._require(record_id))

    async def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = self._clean_name(payload.get("name"))
        code = self._clean_code(payload.get("code"))
        normalized = normalize_product_name(name)
        values: dict[str, Any] = {
            "code": code,
            "name": name,
            "normalized_name": normalized,
            "is_active": True if payload.get("is_active") is None else bool(payload.get("is_active")),
        }
        if self.kind.has_unit:
            values["unit"] = self._clean_unit(payload.get("unit"))
            values["volume"] = extract_volume(name)
        await self._check_unique(code=code, normalized=normalized, exclude_id=None)
        row = await self.repo.insert(self.kind, values, source="admin")
        self._changed()
        record = public_record(self.kind, row)
        await self._log("create", f"Создан {self.kind.name_label} «{name}»", record["id"], {"code": code})
        return record

    async def update(self, record_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        current = await self._require(record_id)
        values: dict[str, Any] = {}
        normalized: str | None = None
        code: str | None = None
        if "name" in payload and payload["name"] is not None:
            name = self._clean_name(payload["name"])
            if name != current.get("name"):
                normalized = normalize_product_name(name)
                values.update(name=name, normalized_name=normalized)
                if self.kind.has_unit:
                    values["volume"] = extract_volume(name)
                if normalized == current.get("normalized_name"):
                    normalized = None  # only the spelling changed: no clash possible
        if "code" in payload:
            code = self._clean_code(payload["code"])
            if code != current.get("code"):
                values["code"] = code
            else:
                code = None
        if self.kind.has_unit and "unit" in payload:
            unit = self._clean_unit(payload["unit"])
            if unit != current.get("unit"):
                values["unit"] = unit
        if "is_active" in payload and payload["is_active"] is not None:
            if bool(payload["is_active"]) != bool(current.get("is_active")):
                values["is_active"] = bool(payload["is_active"])

        if not values:
            return public_record(self.kind, current)
        await self._check_unique(code=code, normalized=normalized, exclude_id=record_id)
        row = await self.repo.update(self.kind, record_id, values)
        self._changed()
        record = public_record(self.kind, row or current)
        changes = {
            key: {"from": current.get(key), "to": value}
            for key, value in values.items()
            if key not in {"normalized_name", "volume"}
        }
        await self._log("update", f"Изменён {self.kind.name_label} «{record['name']}»", record_id, {"changes": changes})
        return record

    async def delete(self, record_id: int) -> dict[str, Any]:
        current = await self._require(record_id)
        await self.repo.delete(self.kind, record_id)
        self._changed()
        await self._log(
            "delete",
            f"Удалён {self.kind.name_label} «{current['name']}»",
            record_id,
            {"code": current.get("code"), "name": current.get("name")},
        )
        return {"id": record_id, "deleted": True}

    # -- import ------------------------------------------------------------------

    async def import_file(
        self,
        content: bytes,
        filename: str,
        *,
        deactivate_missing: bool = False,
        source: str = "excel",
        deactivate_source: str | None = None,
        default_warehouse: str | None = None,
        log: bool = True,
    ) -> ImportSummary:
        if not content:
            raise _field_error(422, "validation_error", "file", "Файл пустой.")
        if len(content) > MAX_IMPORT_BYTES:
            raise _field_error(413, "file_too_large", "file", "Файл больше 10 МБ.")
        try:
            rows = read_catalog_rows(content, filename, self.kind)
        except CatalogFileError as exc:
            raise _field_error(422, "invalid_file", "file", str(exc)) from exc
        if not rows:
            raise _field_error(422, "invalid_file", "file", "В файле нет ни одной строки с наименованием.")
        return await self.import_rows(
            rows,
            deactivate_missing=deactivate_missing,
            source=source,
            deactivate_source=deactivate_source,
            default_warehouse=default_warehouse,
            filename=filename,
            log=log,
        )

    async def import_rows(
        self,
        rows: list[dict[str, str]],
        *,
        deactivate_missing: bool = False,
        source: str = "excel",
        deactivate_source: str | None = None,
        default_warehouse: str | None = None,
        filename: str | None = None,
        log: bool = True,
    ) -> ImportSummary:
        existing = await self.repo.all(self.kind)
        plan = plan_import(
            self.kind,
            rows,
            existing,
            normalize_warehouse=self.normalize_warehouse,
            default_warehouse=default_warehouse,
        )
        for values in plan.creates:
            if self.kind.has_unit:
                values["volume"] = extract_volume(values["name"])
            row = await self.repo.insert(self.kind, values, source=source)
            plan.seen_ids.add(int(row["id"]))
        for record_id, values in plan.updates:
            if self.kind.has_unit and "name" in values:
                values["volume"] = extract_volume(values["name"])
            await self.repo.update(self.kind, record_id, values, source=source)
        for record_id, aliases in plan.aliases_for_existing.items():
            await self.repo.add_aliases(self.kind, record_id, aliases, source=source)
        if deactivate_missing:
            ids = ids_to_deactivate(existing, plan.seen_ids, source=deactivate_source)
            plan.summary.deactivated = await self.repo.deactivate(self.kind, ids)

        summary = plan.summary
        if summary.created or summary.updated or summary.deactivated:
            self._changed()
        if log:
            await self._log(
                "import",
                f"Импорт ({self.kind.key}) из файла {filename or ''}: добавлено {summary.created}, "
                f"обновлено {summary.updated}, скрыто {summary.deactivated}".strip(),
                None,
                {**summary.as_dict(), "warnings": summary.warnings[:10], "filename": filename},
            )
        return summary

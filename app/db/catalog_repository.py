"""SQL for the product and supplier catalogs edited in the admin panel.

Both tables share one shape (code, name, normalized_name, is_active, source,
timestamps); products add unit and warehouse_slug. The repository returns rows
with a common ``code`` key whatever the column is called.
"""

from __future__ import annotations

from typing import Any

from app.core.product_text import normalize_product_name
from app.services.catalog_import import CatalogKind

SORTS = {
    "name": "t.name",
    "code": "t.{code}",
    "updated_at": "t.updated_at",
    "created_at": "t.created_at",
    "unit": "t.unit",
    "is_active": "t.is_active",
}


class CatalogRepository:
    def __init__(self, db: Any) -> None:
        self.db = db

    @staticmethod
    def _columns(kind: CatalogKind) -> str:
        extra = ", t.unit, t.warehouse_slug" if kind.has_unit else ""
        return (
            f"t.id, t.{kind.code_column} AS code, t.name, t.normalized_name, t.is_active, t.source,"
            f" t.synced_at, t.created_at, t.updated_at{extra}"
        )

    async def list(
        self,
        kind: CatalogKind,
        *,
        search: str | None,
        is_active: bool | None,
        sort: str,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        params: list[Any] = []
        conditions: list[str] = []

        def add(value: Any) -> str:
            params.append(value)
            return f"${len(params)}"

        if search and search.strip():
            text = search.strip()
            like = add(f"%{text}%")
            normalized = normalize_product_name(text)
            clause = f"(t.name ILIKE {like} OR t.{kind.code_column} ILIKE {like}"
            if normalized:
                clause += f" OR t.normalized_name LIKE {add(f'%{normalized}%')}"
            conditions.append(clause + ")")
        if is_active is not None:
            conditions.append(f"t.is_active = {add(is_active)}")
        where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        descending = sort.startswith("-")
        sort_key = sort.lstrip("-")
        if sort_key not in SORTS or (sort_key == "unit" and not kind.has_unit):
            sort_key = "name"
        order_column = SORTS[sort_key].format(code=kind.code_column)
        direction = "DESC" if descending else "ASC"
        nulls = "NULLS LAST"

        total = int(await self.db.fetchval(f"SELECT COUNT(*)::INT FROM {kind.table} t {where_sql}", *params) or 0)
        limit_ref = add(limit)
        offset_ref = add(offset)
        rows = await self.db.fetch(
            f"""
            SELECT {self._columns(kind)}
            FROM {kind.table} t
            {where_sql}
            ORDER BY {order_column} {direction} {nulls}, t.id ASC
            LIMIT {limit_ref} OFFSET {offset_ref}
            """,
            *params,
        )
        return rows, total

    async def get(self, kind: CatalogKind, record_id: int) -> dict[str, Any] | None:
        return await self.db.fetchrow(
            f"SELECT {self._columns(kind)} FROM {kind.table} t WHERE t.id = $1",
            record_id,
        )

    async def all(self, kind: CatalogKind) -> list[dict[str, Any]]:
        return await self.db.fetch(f"SELECT {self._columns(kind)} FROM {kind.table} t ORDER BY t.id")

    async def find_by_code(self, kind: CatalogKind, code: str, *, exclude_id: int | None = None) -> dict[str, Any] | None:
        return await self.db.fetchrow(
            f"""
            SELECT {self._columns(kind)} FROM {kind.table} t
            WHERE t.{kind.code_column} = $1 AND ($2::BIGINT IS NULL OR t.id <> $2)
            LIMIT 1
            """,
            code,
            exclude_id,
        )

    async def find_by_name(
        self, kind: CatalogKind, normalized_name: str, *, exclude_id: int | None = None
    ) -> dict[str, Any] | None:
        return await self.db.fetchrow(
            f"""
            SELECT {self._columns(kind)} FROM {kind.table} t
            WHERE t.normalized_name = $1 AND ($2::BIGINT IS NULL OR t.id <> $2)
            ORDER BY t.id
            LIMIT 1
            """,
            normalized_name,
            exclude_id,
        )

    def _assignments(self, kind: CatalogKind, values: dict[str, Any]) -> tuple[list[str], list[Any]]:
        columns: list[str] = []
        params: list[Any] = []
        for key, value in values.items():
            if key == "aliases":
                continue
            if key in {"unit", "warehouse_slug"} and not kind.has_unit:
                continue
            column = kind.code_column if key == "code" else key
            columns.append(column)
            params.append(value)
        return columns, params

    async def insert(self, kind: CatalogKind, values: dict[str, Any], *, source: str) -> dict[str, Any]:
        columns, params = self._assignments(kind, values)
        columns.append("source")
        params.append(source)
        placeholders = [f"${index}" for index in range(1, len(params) + 1)]
        if source != "admin":
            # Loaded from a file: remember when it was last synced.
            columns.append("synced_at")
            placeholders.append("NOW()")
        row = await self.db.fetchrow(
            f"""
            INSERT INTO {kind.table} ({', '.join(columns)})
            VALUES ({', '.join(placeholders)})
            RETURNING id
            """,
            *params,
        )
        record_id = int(row["id"])
        if values.get("aliases"):
            await self.add_aliases(kind, record_id, values["aliases"], source=source)
        return await self.get(kind, record_id) or {"id": record_id}

    async def update(
        self,
        kind: CatalogKind,
        record_id: int,
        values: dict[str, Any],
        *,
        source: str | None = None,
    ) -> dict[str, Any] | None:
        columns, params = self._assignments(kind, values)
        sets = [f"{column} = ${index}" for index, column in enumerate(columns, start=2)]
        if source is not None:
            params.append(source)
            sets += [f"source = ${len(params) + 1}", "synced_at = NOW()"]
        sets.append("updated_at = NOW()")
        await self.db.execute(
            f"UPDATE {kind.table} SET {', '.join(sets)} WHERE id = $1",
            record_id,
            *params,
        )
        return await self.get(kind, record_id)

    async def delete(self, kind: CatalogKind, record_id: int) -> bool:
        result = await self.db.execute(f"DELETE FROM {kind.table} WHERE id = $1", record_id)
        return bool(result) and result.split()[-1] != "0"

    async def deactivate(self, kind: CatalogKind, ids: list[int]) -> int:
        if not ids:
            return 0
        result = await self.db.execute(
            f"""
            UPDATE {kind.table} SET is_active = FALSE, updated_at = NOW()
            WHERE is_active AND id = ANY($1::BIGINT[])
            """,
            ids,
        )
        return int(result.split()[-1]) if result else 0

    async def add_aliases(self, kind: CatalogKind, record_id: int, aliases: list[str], *, source: str) -> None:
        for alias in aliases:
            normalized = normalize_product_name(alias)
            if not normalized:
                continue
            await self.db.execute(
                f"""
                INSERT INTO {kind.alias_table} ({kind.alias_fk}, alias, normalized_alias, source)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT ({kind.alias_fk}, normalized_alias) DO NOTHING
                """,
                record_id,
                alias,
                normalized,
                source,
            )

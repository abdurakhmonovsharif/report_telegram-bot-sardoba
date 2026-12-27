from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import asyncpg

from app.config import Settings
from app.core.security import hash_password, validate_admin_login, validate_admin_password

STATIC_WAREHOUSE_SLUGS = ("bar", "kitchen", "supplies", "meat")
MIGRATION_ADVISORY_LOCK_ID = 771_240_507_001


def _record_to_dict(record: asyncpg.Record | None) -> dict[str, Any] | None:
    return dict(record) if record else None


def _json_dumps(payload: dict[str, Any] | None) -> str:
    return json.dumps(payload or {}, ensure_ascii=False, default=str)


def _normalize_request_line_items(line_items: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    normalized_items: list[dict[str, str]] = []
    for raw_item in line_items or []:
        if not isinstance(raw_item, dict):
            continue

        product_name = str(raw_item.get("product_name") or "").strip()
        quantity = str(raw_item.get("quantity") or "").strip()
        unit_price = str(raw_item.get("unit_price") or "").strip()

        if not product_name or not quantity:
            continue

        item = {
            "product_name": product_name,
            "quantity": quantity,
        }
        if unit_price:
            item["unit_price"] = unit_price
        # Catalog link, when the product was picked from the iiko nomenclature.
        for key in ("product_id", "external_id", "raw_name", "in_catalog", "unit"):
            value = raw_item.get(key)
            if value not in (None, ""):
                item[key] = value
        normalized_items.append(item)

    return normalized_items


REQUEST_CODE_PREFIXES = {"arrival": "PRI", "act_spisaniya": "SPS"}


def _request_code(*, operation_type: str, request_id: int, created_at: datetime | None) -> str:
    prefix = REQUEST_CODE_PREFIXES.get(operation_type, "AKT")
    ts = (created_at or datetime.now(timezone.utc)).strftime("%Y%m%d")
    return f"{prefix}-{ts}-{request_id:06d}"


class Database:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        self.pool = await asyncpg.create_pool(
            dsn=self.settings.database_url,
            min_size=1,
            max_size=10,
            command_timeout=60,
        )
        if self.settings.auto_migrate:
            await self.apply_schema()
        await self.seed_default_admin()

    async def disconnect(self) -> None:
        if self.pool:
            await self.pool.close()
            self.pool = None

    def _require_pool(self) -> asyncpg.Pool:
        if not self.pool:
            raise RuntimeError("Database pool is not initialized")
        return self.pool

    # ========================
    # SCHEMA + MIGRATION
    # ========================
    async def apply_schema(self) -> None:
        pool = self._require_pool()

        base_dir = Path(__file__).parent
        schema_file = base_dir / "schema.sql"
        migrations_dir = base_dir / "migrations"

        async with pool.acquire() as connection:
            await connection.execute("SELECT pg_advisory_lock($1::BIGINT)", MIGRATION_ADVISORY_LOCK_ID)
            try:
                if schema_file.exists():
                    schema_sql = schema_file.read_text(encoding="utf-8")
                    if schema_sql.strip():
                        try:
                            await connection.execute(schema_sql)
                        except Exception as exc:
                            if "already exists" not in str(exc).lower():
                                raise

                await connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version TEXT PRIMARY KEY,
                        applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )

                applied_versions = {
                    row["version"]
                    for row in await connection.fetch("SELECT version FROM schema_migrations")
                }

                if migrations_dir.exists():
                    for migration_file in sorted(migrations_dir.glob("*.sql")):
                        if migration_file.name in applied_versions:
                            continue

                        migration_sql = migration_file.read_text(encoding="utf-8")
                        async with connection.transaction():
                            await connection.execute(migration_sql)
                            await connection.execute(
                                """
                                INSERT INTO schema_migrations (version)
                                VALUES ($1)
                                ON CONFLICT (version) DO NOTHING
                                """,
                                migration_file.name,
                            )
            finally:
                await connection.execute("SELECT pg_advisory_unlock($1::BIGINT)", MIGRATION_ADVISORY_LOCK_ID)

    # ========================
    # ADMIN SEED
    # ========================
    async def seed_default_admin(self) -> None:
        login = validate_admin_login(self.settings.admin_seed_login)
        password = validate_admin_password(self.settings.admin_seed_password)
        await self.execute(
            """
            INSERT INTO admin_users (login, password_hash, full_name, is_active)
            VALUES ($1, $2, $3, TRUE)
            ON CONFLICT (login)
            DO UPDATE SET
                password_hash = EXCLUDED.password_hash,
                full_name = EXCLUDED.full_name,
                is_active = TRUE,
                updated_at = NOW()
            """,
            login,
            hash_password(password),
            self.settings.admin_seed_name,
        )

    # ========================
    # BASE METHODS
    # ========================
    async def fetch(self, query: str, *args: Any) -> list[dict[str, Any]]:
        async with self._require_pool().acquire() as conn:
            rows = await conn.fetch(query, *args)
        return [dict(row) for row in rows]

    async def fetchrow(self, query: str, *args: Any) -> dict[str, Any] | None:
        async with self._require_pool().acquire() as conn:
            row = await conn.fetchrow(query, *args)
        return _record_to_dict(row)

    async def fetchval(self, query: str, *args: Any) -> Any:
        async with self._require_pool().acquire() as conn:
            return await conn.fetchval(query, *args)

    async def execute(self, query: str, *args: Any) -> str:
        async with self._require_pool().acquire() as conn:
            return await conn.execute(query, *args)

    async def executemany(self, query: str, args: list[tuple[Any, ...]]) -> None:
        if not args:
            return
        async with self._require_pool().acquire() as conn:
            await conn.executemany(query, args)

    # ========================
    # LOGS + AUDIT
    # ========================
    async def log_event(
        self,
        *,
        level: str,
        event_type: str,
        message: str,
        context: dict[str, Any] | None = None,
        stack_trace: str | None = None,
    ) -> None:
        try:
            await self.execute(
                """
                INSERT INTO system_logs (event_type, level, message, context, stack_trace)
                VALUES ($1, $2, $3, $4::jsonb, $5)
                """,
                event_type,
                level.upper(),
                message,
                _json_dumps(context),
                stack_trace,
            )
        except Exception as exc:
            print("log_event failed:", exc)

    async def log_audit(
        self,
        *,
        actor_type: str,
        action_type: str,
        entity_type: str,
        message: str,
        actor_user_id: int | None = None,
        actor_admin_id: int | None = None,
        entity_id: int | None = None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        try:
            await self.execute(
                """
                INSERT INTO audit_logs (
                    actor_type,
                    actor_user_id,
                    actor_admin_id,
                    action_type,
                    entity_type,
                    entity_id,
                    message,
                    meta
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb)
                """,
                actor_type,
                actor_user_id,
                actor_admin_id,
                action_type,
                entity_type,
                entity_id,
                message,
                _json_dumps(meta),
            )
        except Exception as exc:
            print("log_audit failed:", exc)

    # ========================
    # USERS
    # ========================
    async def upsert_user(
        self,
        telegram_id: int,
        name: str,
        *,
        first_name: str | None = None,
        last_name: str | None = None,
        username: str | None = None,
    ) -> dict[str, Any]:
        record = await self.fetchrow(
            """
            INSERT INTO users (
                telegram_id,
                name,
                first_name,
                last_name,
                username,
                first_seen_at,
                last_seen_at
            )
            VALUES ($1, $2, $3, $4, $5, NOW(), NOW())
            ON CONFLICT (telegram_id)
            DO UPDATE SET
                name = EXCLUDED.name,
                first_name = COALESCE(EXCLUDED.first_name, users.first_name),
                last_name = COALESCE(EXCLUDED.last_name, users.last_name),
                username = COALESCE(EXCLUDED.username, users.username),
                updated_at = NOW(),
                last_seen_at = NOW()
            RETURNING *
            """,
            telegram_id,
            name,
            first_name,
            last_name,
            username,
        )
        if record is None:
            raise RuntimeError("Failed to upsert user")
        return record

    async def get_user_by_telegram_id(self, telegram_id: int) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            SELECT *
            FROM users
            WHERE telegram_id = $1
            """,
            telegram_id,
        )

    async def update_user_language(self, telegram_id: int, language: str) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            UPDATE users
            SET language = $2, updated_at = NOW(), last_seen_at = NOW()
            WHERE telegram_id = $1
            RETURNING *
            """,
            telegram_id,
            language,
        )

    async def update_user_contact(
        self,
        *,
        telegram_id: int,
        phone_number: str,
        full_name: str,
        first_name: str | None = None,
        last_name: str | None = None,
        username: str | None = None,
    ) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            INSERT INTO users (
                telegram_id,
                name,
                first_name,
                last_name,
                username,
                phone_number,
                first_seen_at,
                last_seen_at
            )
            VALUES ($1, $2, $3, $4, $5, $6, NOW(), NOW())
            ON CONFLICT (telegram_id)
            DO UPDATE SET
                name = EXCLUDED.name,
                first_name = COALESCE(EXCLUDED.first_name, users.first_name),
                last_name = COALESCE(EXCLUDED.last_name, users.last_name),
                username = COALESCE(EXCLUDED.username, users.username),
                phone_number = EXCLUDED.phone_number,
                updated_at = NOW(),
                last_seen_at = NOW()
            RETURNING *
            """,
            telegram_id,
            full_name,
            first_name,
            last_name,
            username,
            phone_number,
        )

    async def update_user_avatar(
        self,
        *,
        telegram_id: int,
        file_id: str,
        file_unique_id: str | None = None,
        width: int | None = None,
        height: int | None = None,
        file_size: int | None = None,
    ) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            UPDATE users
            SET
                avatar_file_id = $2,
                avatar_file_unique_id = $3,
                avatar_width = $4,
                avatar_height = $5,
                avatar_file_size = $6,
                updated_at = NOW(),
                last_seen_at = NOW()
            WHERE telegram_id = $1
            RETURNING *
            """,
            telegram_id,
            file_id,
            file_unique_id,
            width,
            height,
            file_size,
        )

    # ========================
    # BRANCHES + WAREHOUSES
    # ========================
    async def list_bot_branches(self) -> list[dict[str, Any]]:
        return await self.fetch(
            """
            SELECT id, code, slug, bot_name, admin_name, sort_order, is_active, created_at, updated_at
            FROM branches
            WHERE is_active = TRUE
            ORDER BY sort_order, id
            """
        )

    async def get_branch_by_slug(self, slug: str) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            SELECT id, code, slug, bot_name, admin_name, sort_order, is_active, created_at, updated_at
            FROM branches
            WHERE slug = $1
            """,
            slug,
        )

    async def get_branch_by_id(self, branch_id: int) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            SELECT id, code, slug, bot_name, admin_name, sort_order, is_active, created_at, updated_at
            FROM branches
            WHERE id = $1
            """,
            branch_id,
        )

    async def list_active_warehouses(self) -> list[dict[str, Any]]:
        return await self.fetch(
            """
            SELECT
                id,
                slug,
                name,
                description,
                is_active,
                sort_order,
                group_chat_id,
                group_chat_title,
                group_linked_at,
                created_at,
                updated_at
            FROM warehouses
            WHERE is_active = TRUE
              AND slug = ANY($1::TEXT[])
            ORDER BY sort_order, id
            """,
            list(STATIC_WAREHOUSE_SLUGS),
        )

    async def get_warehouse_by_id(self, warehouse_id: int) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            SELECT
                id,
                slug,
                name,
                description,
                is_active,
                sort_order,
                group_chat_id,
                group_chat_title,
                group_linked_at,
                created_at,
                updated_at
            FROM warehouses
            WHERE id = $1
            """,
            warehouse_id,
        )

    async def get_warehouse_by_slug(self, slug: str) -> dict[str, Any] | None:
        normalized_slug = self.settings.normalize_warehouse_slug(slug) or slug.strip().lower()
        return await self.fetchrow(
            """
            SELECT
                id,
                slug,
                name,
                description,
                is_active,
                sort_order,
                group_chat_id,
                group_chat_title,
                group_linked_at,
                created_at,
                updated_at
            FROM warehouses
            WHERE slug = $1
            """,
            normalized_slug,
        )

    async def get_active_warehouse_by_name(self, name: str) -> dict[str, Any] | None:
        normalized_slug = self.settings.normalize_warehouse_slug(name)
        return await self.fetchrow(
            """
            SELECT
                id,
                slug,
                name,
                description,
                is_active,
                sort_order,
                group_chat_id,
                group_chat_title,
                group_linked_at,
                created_at,
                updated_at
            FROM warehouses
            WHERE is_active = TRUE
              AND (LOWER(name) = LOWER($1) OR slug = $2)
            ORDER BY sort_order, id
            LIMIT 1
            """,
            name.strip(),
            normalized_slug,
        )

    async def bind_warehouse_group(
        self,
        *,
        warehouse_id: int,
        group_chat_id: int,
        group_chat_title: str | None,
    ) -> dict[str, Any] | None:
        async with self._require_pool().acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "DELETE FROM warehouse_branch_group_bindings WHERE group_chat_id = $1",
                    group_chat_id,
                )
                row = await conn.fetchrow(
                    """
                    UPDATE warehouses
                    SET
                        group_chat_id = $2,
                        group_chat_title = $3,
                        group_linked_at = NOW(),
                        updated_at = NOW()
                    WHERE id = $1
                    RETURNING *
                    """,
                    warehouse_id,
                    group_chat_id,
                    group_chat_title,
                )
        return _record_to_dict(row)

    async def list_warehouse_branch_groups(self, warehouse_id: int) -> list[dict[str, Any]]:
        return await self.fetch(
            """
            SELECT
                wbg.warehouse_id,
                wbg.branch_id,
                b.slug AS branch_slug,
                b.bot_name AS branch_bot_name,
                b.admin_name AS branch_admin_name,
                wbg.group_chat_id,
                wbg.group_chat_title,
                wbg.group_linked_at
            FROM warehouse_branch_group_bindings wbg
            JOIN branches b ON b.id = wbg.branch_id
            WHERE wbg.warehouse_id = $1
            ORDER BY b.sort_order, b.id
            """,
            warehouse_id,
        )

    async def bind_warehouse_branch_group(
        self,
        *,
        warehouse_id: int,
        branch_id: int,
        group_chat_id: int,
        group_chat_title: str | None,
    ) -> dict[str, Any] | None:
        """Link a group to one branch of a warehouse; a group holds only one warehouse role."""
        async with self._require_pool().acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    """
                    UPDATE warehouses
                    SET group_chat_id = NULL, group_chat_title = NULL, group_linked_at = NULL, updated_at = NOW()
                    WHERE group_chat_id = $1
                    """,
                    group_chat_id,
                )
                await conn.execute(
                    """
                    DELETE FROM warehouse_branch_group_bindings
                    WHERE group_chat_id = $1
                      AND NOT (warehouse_id = $2 AND branch_id = $3)
                    """,
                    group_chat_id,
                    warehouse_id,
                    branch_id,
                )
                row = await conn.fetchrow(
                    """
                    INSERT INTO warehouse_branch_group_bindings (
                        warehouse_id,
                        branch_id,
                        group_chat_id,
                        group_chat_title,
                        group_linked_at,
                        created_at,
                        updated_at
                    )
                    VALUES ($1, $2, $3, $4, NOW(), NOW(), NOW())
                    ON CONFLICT (warehouse_id, branch_id)
                    DO UPDATE SET
                        group_chat_id = EXCLUDED.group_chat_id,
                        group_chat_title = EXCLUDED.group_chat_title,
                        group_linked_at = NOW(),
                        updated_at = NOW()
                    RETURNING *
                    """,
                    warehouse_id,
                    branch_id,
                    group_chat_id,
                    group_chat_title,
                )
        return _record_to_dict(row)

    async def get_operation_group_binding(self, operation_type: str) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            SELECT
                operation_type,
                group_chat_id,
                group_chat_title,
                group_linked_at,
                created_at,
                updated_at
            FROM operation_group_bindings
            WHERE operation_type = $1
            """,
            operation_type,
        )

    async def bind_operation_group(
        self,
        *,
        operation_type: str,
        group_chat_id: int,
        group_chat_title: str | None,
    ) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            INSERT INTO operation_group_bindings (
                operation_type,
                group_chat_id,
                group_chat_title,
                group_linked_at,
                created_at,
                updated_at
            )
            VALUES ($1, $2, $3, NOW(), NOW(), NOW())
            ON CONFLICT (operation_type)
            DO UPDATE SET
                group_chat_id = EXCLUDED.group_chat_id,
                group_chat_title = EXCLUDED.group_chat_title,
                group_linked_at = NOW(),
                updated_at = NOW()
            RETURNING *
            """,
            operation_type,
            group_chat_id,
            group_chat_title,
        )

    # ========================
    # ADMIN USERS
    # ========================
    async def get_admin_by_login(self, login: str) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            SELECT id, login, password_hash, full_name, is_active, last_login_at, created_at, updated_at
            FROM admin_users
            WHERE login = $1
            """,
            login.strip(),
        )

    async def get_admin_by_id(self, admin_id: int) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            SELECT id, login, password_hash, full_name, is_active, last_login_at, created_at, updated_at
            FROM admin_users
            WHERE id = $1
            """,
            admin_id,
        )

    async def update_admin_last_login(self, admin_id: int) -> None:
        await self.execute(
            """
            UPDATE admin_users
            SET last_login_at = NOW(), updated_at = NOW()
            WHERE id = $1
            """,
            admin_id,
        )

    async def update_admin_login(self, *, admin_id: int, login: str) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            UPDATE admin_users
            SET login = $2, updated_at = NOW()
            WHERE id = $1
            RETURNING id, login, password_hash, full_name, is_active, last_login_at, created_at, updated_at
            """,
            admin_id,
            login,
        )

    async def update_admin_password_hash(
        self,
        *,
        admin_id: int,
        password_hash: str,
    ) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            UPDATE admin_users
            SET password_hash = $2, updated_at = NOW()
            WHERE id = $1
            RETURNING id, login, password_hash, full_name, is_active, last_login_at, created_at, updated_at
            """,
            admin_id,
            password_hash,
        )

    # ========================
    # REQUESTS
    # ========================
    async def create_request(
        self,
        *,
        user_id: int,
        operation_type: str,
        branch: str,
        warehouse: str,
        branch_id: int | None = None,
        warehouse_id: int | None = None,
        transfer_type: str | None = None,
        from_branch_id: int | None = None,
        to_branch_id: int | None = None,
        from_warehouse_id: int | None = None,
        to_warehouse_id: int | None = None,
        transfer_kind: str | None = None,
        source_branch: str | None = None,
        source_branch_id: int | None = None,
        source_warehouse: str | None = None,
        source_warehouse_id: int | None = None,
        supplier_name: str | None = None,
        supplier_id: int | None = None,
        supplier_code: str | None = None,
        supplier_in_catalog: bool | None = None,
        request_date: Any | None = None,
        comment: str | None = None,
        category: str | None = None,
        info_text: str | None = None,
        product_name: str | None = None,
        quantity: str | None = None,
        line_items: list[dict[str, Any]] | None = None,
        notification_status: str = "sent",
        photos: list[str | dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        pool = self._require_pool()
        normalized_line_items = _normalize_request_line_items(line_items)
        normalized_product_name = (product_name or "").strip() or None
        normalized_quantity = (quantity or "").strip() or None

        if not normalized_line_items and operation_type == "arrival" and normalized_product_name and normalized_quantity:
            normalized_line_items = [
                {
                    "product_name": normalized_product_name,
                    "quantity": normalized_quantity,
                }
            ]

        if normalized_line_items:
            normalized_product_name = normalized_product_name or normalized_line_items[0]["product_name"]
            normalized_quantity = normalized_quantity or normalized_line_items[0]["quantity"]

        async with pool.acquire() as connection:
            async with connection.transaction():
                inserted = await connection.fetchrow(
                    """
                    INSERT INTO requests (
                        operation_type,
                        branch,
                        warehouse,
                        branch_id,
                        warehouse_id,
                        transfer_type,
                        from_branch_id,
                        to_branch_id,
                        from_warehouse_id,
                        to_warehouse_id,
                        transfer_kind,
                        source_branch,
                        source_branch_id,
                        source_warehouse,
                        source_warehouse_id,
                        supplier_name,
                        date,
                        comment,
                        category,
                        info_text,
                        product_name,
                        quantity,
                        line_items,
                        status,
                        notification_status,
                        source,
                        completed_at,
                        user_id,
                        created_at,
                        updated_at
                    )
                    VALUES (
                        $1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                        $11, $12, $13, $14, $15, $16, $17, $18, $19, $20,
                        $21, $22, $23, 'completed', $24, 'bot', NOW(), $25, NOW(), NOW()
                    )
                    RETURNING *
                    """,
                    operation_type,
                    branch,
                    warehouse,
                    branch_id,
                    warehouse_id,
                    transfer_type,
                    from_branch_id,
                    to_branch_id,
                    from_warehouse_id,
                    to_warehouse_id,
                    transfer_kind,
                    source_branch,
                    source_branch_id,
                    source_warehouse,
                    source_warehouse_id,
                    supplier_name,
                    request_date,
                    comment,
                    category,
                    info_text,
                    normalized_product_name,
                    normalized_quantity,
                    json.dumps(normalized_line_items, ensure_ascii=False),
                    notification_status,
                    user_id,
                )
                if inserted is None:
                    raise RuntimeError("Failed to create request")

                request_id = int(inserted["id"])
                request_code = _request_code(
                    operation_type=operation_type,
                    request_id=request_id,
                    created_at=inserted["created_at"],
                )

                updated_request = await connection.fetchrow(
                    """
                    UPDATE requests
                    SET code = $2,
                        supplier_id = $3,
                        supplier_code = $4,
                        supplier_in_catalog = $5,
                        updated_at = NOW()
                    WHERE id = $1
                    RETURNING *
                    """,
                    request_id,
                    request_code,
                    supplier_id,
                    supplier_code,
                    supplier_in_catalog,
                )
                if updated_request is None:
                    raise RuntimeError("Failed to finalize request code")

                photo_rows: list[tuple[Any, ...]] = []
                for index, photo in enumerate(photos or []):
                    if isinstance(photo, str):
                        file_id = photo
                        unique_id = None
                        width = None
                        height = None
                        file_size = None
                    else:
                        file_id = photo.get("telegram_file_id")
                        if not file_id:
                            continue
                        unique_id = photo.get("telegram_file_unique_id")
                        width = photo.get("width")
                        height = photo.get("height")
                        file_size = photo.get("file_size")

                    photo_rows.append(
                        (
                            request_id,
                            str(file_id),
                            unique_id,
                            width,
                            height,
                            file_size,
                            user_id,
                            index,
                        )
                    )

                if photo_rows:
                    await connection.executemany(
                        """
                        INSERT INTO request_photos (
                            request_id,
                            telegram_file_id,
                            telegram_file_unique_id,
                            width,
                            height,
                            file_size,
                            uploaded_by_user_id,
                            sort_order
                        )
                        VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                        """,
                        photo_rows,
                    )

        return dict(updated_request)

    async def update_request_notification_status(
        self,
        *,
        request_id: int,
        notification_status: str,
    ) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            UPDATE requests
            SET notification_status = $2, updated_at = NOW()
            WHERE id = $1
            RETURNING *
            """,
            request_id,
            notification_status,
        )

    async def get_request_photo_by_id(self, photo_id: int) -> dict[str, Any] | None:
        return await self.fetchrow(
            """
            SELECT
                rp.id,
                rp.request_id,
                rp.telegram_file_id,
                rp.telegram_file_unique_id,
                rp.width,
                rp.height,
                rp.file_size,
                rp.uploaded_by_user_id,
                rp.sort_order,
                rp.created_at,
                r.code AS operation_code
            FROM request_photos rp
            JOIN requests r ON r.id = rp.request_id
            WHERE rp.id = $1
            """,
            photo_id,
        )

    # ========================
    # LEGACY ADMIN HELPERS
    # ========================
    async def list_users(self, limit: int, offset: int) -> list[dict[str, Any]]:
        return await self.fetch(
            """
            SELECT id, telegram_id, name, role, language, created_at, updated_at
            FROM users
            ORDER BY created_at DESC
            LIMIT $1 OFFSET $2
            """,
            limit,
            offset,
        )

    async def list_requests(
        self,
        limit: int,
        offset: int,
        operation_type: str | None = None,
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                r.id,
                r.code,
                r.operation_type,
                r.branch,
                r.warehouse,
                r.supplier_name,
                r.date,
                r.comment,
                r.line_items,
                r.created_at,
                r.user_id,
                u.telegram_id AS user_telegram_id,
                u.name AS user_name,
                COALESCE(
                    ARRAY_AGG(rp.telegram_file_id) FILTER (WHERE rp.id IS NOT NULL),
                    ARRAY[]::TEXT[]
                ) AS photos
            FROM requests r
            JOIN users u ON u.id = r.user_id
            LEFT JOIN request_photos rp ON rp.request_id = r.id
        """

        params: list[Any] = []
        if operation_type:
            query += " WHERE r.operation_type = $1"
            params.append(operation_type)

        query += """
            GROUP BY r.id, u.telegram_id, u.name
            ORDER BY r.created_at DESC
        """

        params.extend([limit, offset])
        query += f" LIMIT ${len(params) - 1} OFFSET ${len(params)}"
        rows = await self.fetch(query, *params)
        for row in rows:
            line_items = row.get("line_items")
            if isinstance(line_items, str):
                try:
                    row["line_items"] = json.loads(line_items)
                except json.JSONDecodeError:
                    row["line_items"] = []
        return rows

    async def list_logs(
        self,
        limit: int,
        offset: int,
        level: str | None = None,
    ) -> list[dict[str, Any]]:
        query = """
            SELECT id, event_type, level, message, context, stack_trace, created_at
            FROM system_logs
        """
        params: list[Any] = []

        if level:
            query += " WHERE level = $1"
            params.append(level.upper())

        params.extend([limit, offset])
        query += " ORDER BY created_at DESC"
        query += f" LIMIT ${len(params) - 1} OFFSET ${len(params)}"
        return await self.fetch(query, *params)

    async def get_stats(self) -> dict[str, Any]:
        row = await self.fetchrow(
            """
            SELECT
                (SELECT COUNT(*) FROM users) AS users_total,
                (SELECT COUNT(*) FROM requests) AS requests_total,
                (SELECT COUNT(*) FROM requests WHERE operation_type = 'arrival') AS arrivals_total,
                (SELECT COUNT(*) FROM requests WHERE operation_type = 'act_razbora') AS transfers_total,
                (SELECT COUNT(*) FROM requests WHERE operation_type = 'act_spisaniya') AS writeoffs_total,
                (SELECT COUNT(*) FROM system_logs WHERE level = 'ERROR') AS errors_total,
                (
                    SELECT COUNT(*)
                    FROM system_logs
                    WHERE level = 'ERROR'
                      AND created_at >= NOW() - INTERVAL '24 hours'
                ) AS errors_last_24h
            """
        )
        return row or {}

    # -- product catalog ---------------------------------------------------------

    async def list_active_products(self) -> list[dict[str, Any]]:
        return await self.fetch(
            """
            SELECT
                p.id,
                p.name,
                p.warehouse_slug,
                p.external_id,
                p.unit,
                p.volume,
                COALESCE(
                    ARRAY_AGG(a.alias ORDER BY a.id) FILTER (WHERE a.id IS NOT NULL),
                    ARRAY[]::TEXT[]
                ) AS aliases
            FROM products p
            LEFT JOIN product_aliases a ON a.product_id = p.id
            WHERE p.is_active
            GROUP BY p.id
            ORDER BY p.name
            """
        )

    async def list_frequent_line_items(
        self,
        warehouse_slug: str,
        days: int = 120,
        limit: int = 300,
    ) -> list[dict[str, Any]]:
        """How often each product name was used in this warehouse's requests lately."""
        return await self.fetch(
            """
            SELECT
                li->>'product_name' AS product_name,
                li->>'product_id' AS product_id,
                COUNT(*) AS uses
            FROM requests r
            JOIN warehouses w ON w.id = r.warehouse_id
            CROSS JOIN LATERAL jsonb_array_elements(COALESCE(r.line_items, '[]'::jsonb)) li
            WHERE w.slug = $1
              AND COALESCE(r.completed_at, r.updated_at) >= NOW() - make_interval(days => $2)
              AND COALESCE(li->>'product_name', '') <> ''
            GROUP BY 1, 2
            ORDER BY uses DESC
            LIMIT $3
            """,
            warehouse_slug,
            days,
            limit,
        )

    async def add_product_alias(self, *, product_id: int, alias: str, source: str) -> None:
        from app.core.product_text import normalize_product_name

        normalized = normalize_product_name(alias)
        if not normalized:
            return
        await self.execute(
            """
            INSERT INTO product_aliases (product_id, alias, normalized_alias, source)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (product_id, normalized_alias) DO NOTHING
            """,
            product_id,
            alias,
            normalized,
            source,
        )

    # -- supplier catalog --------------------------------------------------------

    async def list_active_suppliers(self) -> list[dict[str, Any]]:
        return await self.fetch(
            """
            SELECT
                s.id,
                s.name,
                s.external_code AS code,
                COALESCE(
                    ARRAY_AGG(a.alias ORDER BY a.id) FILTER (WHERE a.id IS NOT NULL),
                    ARRAY[]::TEXT[]
                ) AS aliases
            FROM suppliers s
            LEFT JOIN supplier_aliases a ON a.supplier_id = s.id
            WHERE s.is_active
            GROUP BY s.id
            ORDER BY s.name
            """
        )

    async def list_frequent_suppliers(
        self,
        warehouse_slug: str,
        days: int = 180,
        limit: int = 300,
    ) -> list[dict[str, Any]]:
        """How often each supplier was used in this warehouse's arrivals lately."""
        return await self.fetch(
            """
            SELECT r.supplier_id, r.supplier_name, COUNT(*) AS uses
            FROM requests r
            JOIN warehouses w ON w.id = r.warehouse_id
            WHERE w.slug = $1
              AND r.operation_type = 'arrival'
              AND COALESCE(r.completed_at, r.updated_at) >= NOW() - make_interval(days => $2)
              AND (r.supplier_id IS NOT NULL OR COALESCE(r.supplier_name, '') <> '')
            GROUP BY 1, 2
            ORDER BY uses DESC
            LIMIT $3
            """,
            warehouse_slug,
            days,
            limit,
        )

    async def add_supplier_alias(self, *, supplier_id: int, alias: str, source: str) -> None:
        from app.services.supplier_catalog import normalize_supplier_name

        normalized = normalize_supplier_name(alias)
        if not normalized:
            return
        await self.execute(
            """
            INSERT INTO supplier_aliases (supplier_id, alias, normalized_alias, source)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (supplier_id, normalized_alias) DO NOTHING
            """,
            supplier_id,
            alias,
            normalized,
            source,
        )

    async def upsert_product(
        self,
        *,
        name: str,
        warehouse_slug: str | None,
        external_id: str | None = None,
        unit: str | None = None,
        volume: float | None = None,
        source: str = "manual",
        aliases: list[str] | None = None,
    ) -> int:
        from app.core.product_text import normalize_product_name

        normalized = normalize_product_name(name)
        async with self._require_pool().acquire() as conn:
            async with conn.transaction():
                existing = None
                if external_id:
                    existing = await conn.fetchval("SELECT id FROM products WHERE external_id = $1", external_id)
                if existing is None:
                    existing = await conn.fetchval(
                        """
                        SELECT id FROM products
                        WHERE COALESCE(warehouse_slug, '') = COALESCE($1, '') AND normalized_name = $2
                        """,
                        warehouse_slug,
                        normalized,
                    )
                if existing is None:
                    product_id = await conn.fetchval(
                        """
                        INSERT INTO products (external_id, name, normalized_name, warehouse_slug, unit, volume, source, synced_at)
                        VALUES ($1, $2, $3, $4, $5, $6, $7, NOW())
                        RETURNING id
                        """,
                        external_id,
                        name,
                        normalized,
                        warehouse_slug,
                        unit,
                        volume,
                        source,
                    )
                else:
                    product_id = existing
                    await conn.execute(
                        """
                        UPDATE products
                        SET external_id = COALESCE($2, external_id),
                            name = $3,
                            normalized_name = $4,
                            warehouse_slug = $5,
                            unit = COALESCE($6, unit),
                            volume = COALESCE($7, volume),
                            source = $8,
                            is_active = TRUE,
                            synced_at = NOW(),
                            updated_at = NOW()
                        WHERE id = $1
                        """,
                        product_id,
                        external_id,
                        name,
                        normalized,
                        warehouse_slug,
                        unit,
                        volume,
                        source,
                    )
                for alias in aliases or []:
                    alias_normalized = normalize_product_name(alias)
                    if alias_normalized and alias_normalized != normalized:
                        await conn.execute(
                            """
                            INSERT INTO product_aliases (product_id, alias, normalized_alias, source)
                            VALUES ($1, $2, $3, $4)
                            ON CONFLICT (product_id, normalized_alias) DO NOTHING
                            """,
                            product_id,
                            alias,
                            alias_normalized,
                            source,
                        )
        return int(product_id)

    async def deactivate_products_not_in(self, *, source: str, keep_ids: list[int]) -> int:
        result = await self.execute(
            """
            UPDATE products SET is_active = FALSE, updated_at = NOW()
            WHERE source = $1 AND is_active AND NOT (id = ANY($2::BIGINT[]))
            """,
            source,
            keep_ids,
        )
        return int(result.split()[-1]) if result else 0

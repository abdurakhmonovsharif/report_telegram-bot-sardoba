"""Admin panel catalogs: file parsing, the import planner, the CRUD service and the API."""

from __future__ import annotations

import csv
import io
import unittest
from datetime import datetime, timezone
from typing import Any
from unittest.mock import patch

import openpyxl

from app.api.errors import APIError
from app.services import catalog_events
from app.services.catalog_import import (
    PRODUCTS,
    SUPPLIERS,
    CatalogFileError,
    CatalogKind,
    canonical_unit,
    clean_code,
    ids_to_deactivate,
    plan_import,
    read_catalog_rows,
)
from app.services.catalog_service import CatalogService


def xlsx_bytes(rows: list[list[Any]]) -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def csv_bytes(rows: list[list[Any]], *, delimiter: str = ",", encoding: str = "utf-8") -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter)
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue().encode(encoding)


SUPPLIER_FILE = [
    ["Код", "Имя в системе", "Подразделение", "Ответственный"],
    ["291", "Dry fruit", "Sardoba-5, Sardoba-Geofizika", "Все подразделения"],
    [216, "Esse change", "Sardoba-5", "Все подразделения"],
    ["", "", "", ""],
    ["779", "Аброр баликчи", "Sardoba-5", "Все подразделения"],
]


class ParsingTests(unittest.TestCase):
    def test_supplier_xlsx_layout(self) -> None:
        rows = read_catalog_rows(xlsx_bytes(SUPPLIER_FILE), "Поставщики.xlsx", SUPPLIERS)
        self.assertEqual(
            rows,
            [
                {"code": "291", "name": "Dry fruit"},
                {"code": "216", "name": "Esse change"},
                {"code": "779", "name": "Аброр баликчи"},
            ],
        )

    def test_supplier_header_postavshik_and_csv_cp1251_semicolon(self) -> None:
        content = csv_bytes(
            [["Поставщик", "Код"], ["Ака Икром", "136"]], delimiter=";", encoding="cp1251"
        )
        rows = read_catalog_rows(content, "s.csv", SUPPLIERS)
        self.assertEqual(rows, [{"code": "136", "name": "Ака Икром"}])

    def test_product_iiko_two_row_header_xlsx(self) -> None:
        content = xlsx_bytes(
            [
                ["Номенклатура остатков"],
                ["Товар", None, None, "Ед. изм.", "Остаток"],
                ["Код", "Наименование", None, None, None],
                ["01927", "Bagizagan Isabella", None, "шт", 3],
                [None, None, None, None, None],
            ]
        )
        rows = read_catalog_rows(content, "nom.xlsx", PRODUCTS)
        self.assertEqual(rows, [{"code": "01927", "name": "Bagizagan Isabella", "unit": "шт"}])

    def test_product_simple_csv(self) -> None:
        content = csv_bytes([["Код", "Наименование", "Ед. изм."], ["5", "Помидор", "кг"]])
        rows = read_catalog_rows(content, "p.csv", PRODUCTS)
        self.assertEqual(rows[0]["name"], "Помидор")
        self.assertEqual(rows[0]["code"], "5")

    def test_bad_extension_and_missing_header(self) -> None:
        with self.assertRaises(CatalogFileError) as ctx:
            read_catalog_rows(b"x", "file.pdf", SUPPLIERS)
        self.assertIn(".xlsx", str(ctx.exception))
        with self.assertRaises(CatalogFileError):
            read_catalog_rows(csv_bytes([["a", "b"], ["1", "2"]]), "x.csv", SUPPLIERS)

    def test_helpers(self) -> None:
        self.assertEqual(clean_code(123.0), "123")
        self.assertIsNone(clean_code("  "))
        self.assertEqual(canonical_unit("кг"), "кг")
        self.assertEqual(canonical_unit("шт."), "шт")
        self.assertIsNone(canonical_unit("коробка"))


def existing(id: int, name: str, code: str | None = None, *, is_active: bool = True, source: str = "excel", **extra) -> dict:
    from app.core.product_text import normalize_product_name

    return {
        "id": id,
        "code": code,
        "name": name,
        "normalized_name": normalize_product_name(name),
        "is_active": is_active,
        "source": source,
        **extra,
    }


class PlannerTests(unittest.TestCase):
    def test_create_update_unchanged_and_duplicates(self) -> None:
        rows = [
            {"code": "1", "name": "Dry fruit"},  # unchanged
            {"code": "2", "name": "Esse change new"},  # renamed by code
            {"code": "3", "name": "Kapital"},  # new
            {"code": "4", "name": "kapital"},  # same name twice in the file
            {"code": "", "name": "Магик фрут"},  # matched by name, code stays
            {"code": "", "name": ""},  # no name
        ]
        current = [
            existing(10, "Dry fruit", "1"),
            existing(11, "Esse change", "2"),
            existing(12, "Магик фрут", "145", is_active=False),
            existing(13, "Old supplier", "9"),
        ]
        plan = plan_import(SUPPLIERS, rows, current)
        summary = plan.summary
        self.assertEqual([c["name"] for c in plan.creates], ["Kapital"])
        updated = dict(plan.updates)
        self.assertEqual(updated[11]["name"], "Esse change new")
        self.assertTrue(updated[12]["is_active"])  # reactivated
        self.assertEqual(summary.created, 1)
        self.assertEqual(summary.updated, 2)
        self.assertEqual(summary.unchanged, 1)
        self.assertGreaterEqual(summary.skipped, 1)
        self.assertTrue(summary.warnings)
        self.assertEqual(ids_to_deactivate(current, plan.seen_ids), [13])

    def test_deactivate_only_same_source(self) -> None:
        current = [existing(1, "A", source="iiko"), existing(2, "B", source="admin")]
        self.assertEqual(ids_to_deactivate(current, set(), source="iiko"), [1])

    def test_product_unit_is_checked(self) -> None:
        plan = plan_import(PRODUCTS, [{"name": "Помидор", "unit": "коробка"}], [])
        self.assertEqual(plan.creates[0]["name"], "Помидор")
        self.assertIsNone(plan.creates[0].get("unit"))
        self.assertTrue(any("коробка" in warning for warning in plan.summary.warnings))


class FakeRepo:
    """In-memory stand-in for CatalogRepository."""

    def __init__(self) -> None:
        self.rows: dict[str, dict[int, dict]] = {"products": {}, "suppliers": {}}
        self.aliases: list[tuple] = []
        self.next_id = 1

    def _table(self, kind: CatalogKind) -> dict[int, dict]:
        return self.rows[kind.key]

    async def list(self, kind, *, search=None, is_active=None, sort="name", limit=20, offset=0):
        rows = list(self._table(kind).values())
        if search:
            needle = search.lower()
            rows = [r for r in rows if needle in r["name"].lower() or needle in (r["code"] or "").lower()]
        if is_active is not None:
            rows = [r for r in rows if r["is_active"] == is_active]
        rows.sort(key=lambda r: r["name"].lower())
        return rows[offset : offset + limit], len(rows)

    async def get(self, kind, record_id):
        row = self._table(kind).get(record_id)
        return dict(row) if row else None

    async def all(self, kind):
        return [dict(r) for r in self._table(kind).values()]

    async def find_by_code(self, kind, code, *, exclude_id=None):
        return next((r for r in self._table(kind).values() if r["code"] == code and r["id"] != exclude_id), None)

    async def find_by_name(self, kind, normalized, *, exclude_id=None):
        return next(
            (r for r in self._table(kind).values() if r["normalized_name"] == normalized and r["id"] != exclude_id),
            None,
        )

    async def insert(self, kind, values, *, source):
        now = datetime.now(timezone.utc)
        row = {
            "id": self.next_id,
            "code": values.get("code"),
            "name": values["name"],
            "normalized_name": values["normalized_name"],
            "is_active": values.get("is_active", True),
            "source": source,
            "synced_at": None,
            "created_at": now,
            "updated_at": now,
        }
        if kind.has_unit:
            row["unit"] = values.get("unit")
            row["warehouse_slug"] = values.get("warehouse_slug")
        self._table(kind)[self.next_id] = row
        self.next_id += 1
        for alias in values.get("aliases") or ():
            self.aliases.append((row["id"], alias))
        return dict(row)

    async def update(self, kind, record_id, values, *, source=None):
        row = self._table(kind)[record_id]
        for key, value in values.items():
            if key in row:
                row[key] = value
        if source:
            row["source"] = source
        return dict(row)

    async def delete(self, kind, record_id):
        return self._table(kind).pop(record_id, None) is not None

    async def deactivate(self, kind, ids):
        for record_id in ids:
            self._table(kind)[record_id]["is_active"] = False
        return len(ids)

    async def add_aliases(self, kind, record_id, aliases, *, source):
        for alias in aliases:
            self.aliases.append((record_id, alias))


class AuditSpy:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def __call__(self, **kwargs) -> None:
        self.calls.append(kwargs)


class CatalogServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.repo = FakeRepo()
        self.audit = AuditSpy()
        self.suppliers = CatalogService(self.repo, SUPPLIERS, audit=self.audit, admin_id=5)
        self.products = CatalogService(self.repo, PRODUCTS, audit=self.audit, admin_id=5)

    async def test_create_get_update_delete_supplier(self) -> None:
        version = catalog_events.version(catalog_events.SUPPLIERS)
        created = await self.suppliers.create({"code": " 291 ", "name": "Dry fruit"})
        self.assertEqual(created["code"], "291")
        self.assertTrue(created["is_active"])
        self.assertNotIn("unit", created)
        self.assertGreater(catalog_events.version(catalog_events.SUPPLIERS), version)

        fetched = await self.suppliers.get(created["id"])
        self.assertEqual(fetched["name"], "Dry fruit")

        updated = await self.suppliers.update(created["id"], {"name": "Dry fruits", "is_active": False})
        self.assertEqual(updated["name"], "Dry fruits")
        self.assertFalse(updated["is_active"])

        result = await self.suppliers.delete(created["id"])
        self.assertTrue(result["deleted"])
        with self.assertRaises(APIError) as ctx:
            await self.suppliers.get(created["id"])
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(ctx.exception.message, "Поставщик не найден.")

        actions = [call["action_type"] for call in self.audit.calls]
        self.assertEqual(actions, ["create", "update", "delete"])
        self.assertTrue(all(call["entity_type"] == "supplier" for call in self.audit.calls))
        self.assertTrue(all(call["actor_admin_id"] == 5 for call in self.audit.calls))

    async def test_validation_errors_in_russian(self) -> None:
        with self.assertRaises(APIError) as ctx:
            await self.suppliers.create({"name": "  "})
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(ctx.exception.details["fields"]["name"], "Укажите наименование.")

        with self.assertRaises(APIError) as ctx:
            await self.products.create({"name": "Помидор", "unit": "коробка"})
        self.assertIn("unit", ctx.exception.details["fields"])

    async def test_duplicates_return_409(self) -> None:
        await self.suppliers.create({"code": "1", "name": "Kapital"})
        with self.assertRaises(APIError) as ctx:
            await self.suppliers.create({"code": "1", "name": "Other"})
        self.assertEqual((ctx.exception.status_code, ctx.exception.code), (409, "duplicate_code"))
        with self.assertRaises(APIError) as ctx:
            await self.suppliers.create({"code": "2", "name": "  kapital "})
        self.assertEqual((ctx.exception.status_code, ctx.exception.code), (409, "duplicate_name"))

        other = await self.suppliers.create({"code": "3", "name": "Astoria"})
        with self.assertRaises(APIError) as ctx:
            await self.suppliers.update(other["id"], {"code": "1"})
        self.assertEqual(ctx.exception.code, "duplicate_code")

    async def test_product_unit_and_list(self) -> None:
        await self.products.create({"code": "5", "name": "Помидор", "unit": "кг"})
        await self.products.create({"code": "6", "name": "Fanta 0,5", "unit": "шт"})
        items, total = await self.products.list(search="пом")
        self.assertEqual(total, 1)
        self.assertEqual(items[0]["unit"], "кг")
        items, total = await self.products.list(page=1, page_size=1)
        self.assertEqual((len(items), total), (1, 2))

    async def test_import_file_and_deactivate_missing(self) -> None:
        await self.suppliers.create({"code": "999", "name": "Old supplier"})
        summary = await self.suppliers.import_file(
            xlsx_bytes(SUPPLIER_FILE), "Поставщики.xlsx", deactivate_missing=True
        )
        self.assertEqual(summary.as_dict()["created"], 3)
        self.assertEqual(summary.deactivated, 1)
        names = sorted(r["name"] for r in self.repo.rows["suppliers"].values() if r["is_active"])
        self.assertEqual(names, ["Dry fruit", "Esse change", "Аброр баликчи"])

        again = await self.suppliers.import_file(xlsx_bytes(SUPPLIER_FILE), "Поставщики.xlsx")
        self.assertEqual((again.created, again.updated, again.unchanged), (0, 0, 3))
        self.assertEqual(self.audit.calls[-1]["action_type"], "import")

    async def test_import_rejects_bad_files(self) -> None:
        for content, name in ((b"", "a.xlsx"), (b"hello", "a.pdf"), (csv_bytes([["x"], ["y"]]), "a.csv")):
            with self.assertRaises(APIError) as ctx:
                await self.suppliers.import_file(content, name)
            self.assertIn(ctx.exception.status_code, (413, 422))
            self.assertIn("file", ctx.exception.details["fields"])


class FakeApiDB:
    def __init__(self) -> None:
        self.audit = AuditSpy()

    async def log_audit(self, **kwargs) -> None:
        await self.audit(**kwargs)


class CatalogApiTests(unittest.TestCase):
    def setUp(self) -> None:
        from fastapi.testclient import TestClient

        from app.api.app import create_api_app
        from app.api.dependencies import get_current_admin, get_db
        from app.config import Settings

        settings = Settings(_env_file=None, BOT_TOKEN="1:test", DATABASE_URL="postgresql://localhost/sardoba_test")
        self.app = create_api_app(settings)
        self.repo = FakeRepo()
        self.db = FakeApiDB()
        self.app.state.db = self.db  # normally set when the app starts
        self.app.state.settings = settings
        self.get_current_admin = get_current_admin
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.app.dependency_overrides[get_current_admin] = lambda: {"id": 1, "login": "admin"}
        self.patcher = patch("app.api.routes.catalog_items.CatalogRepository", lambda db: self.repo)
        self.patcher.start()
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.patcher.stop()

    def test_requires_admin(self) -> None:
        del self.app.dependency_overrides[self.get_current_admin]
        for method, path in (("get", "/api/v1/suppliers"), ("post", "/api/v1/products"), ("delete", "/api/v1/suppliers/1")):
            response = getattr(self.client, method)(path)
            self.assertEqual(response.status_code, 401, path)

    def test_crud_flow(self) -> None:
        response = self.client.post("/api/v1/products", json={"code": "5", "name": "Помидор", "unit": "кг"})
        self.assertEqual(response.status_code, 201, response.text)
        product = response.json()["data"]
        self.assertEqual(product["unit"], "кг")

        response = self.client.post("/api/v1/products", json={"code": "5", "name": "Огурец"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "duplicate_code")

        response = self.client.post("/api/v1/products", json={"name": ""})
        self.assertEqual(response.status_code, 422)

        response = self.client.get("/api/v1/products", params={"search": "пом"})
        body = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["meta"]["total"], 1)
        self.assertEqual(body["data"][0]["name"], "Помидор")

        response = self.client.put(f"/api/v1/products/{product['id']}", json={"is_active": False})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["data"]["is_active"])

        response = self.client.delete(f"/api/v1/products/{product['id']}")
        self.assertEqual(response.status_code, 200)
        response = self.client.get(f"/api/v1/products/{product['id']}")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["message"], "Товар не найден.")
        self.assertEqual([c["action_type"] for c in self.db.audit.calls], ["create", "update", "delete"])

    def test_import_endpoint(self) -> None:
        response = self.client.post(
            "/api/v1/suppliers/import",
            files={"file": ("Поставщики.xlsx", xlsx_bytes(SUPPLIER_FILE), "application/octet-stream")},
            data={"deactivate_missing": "true"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()["data"]
        self.assertEqual(
            {key: data[key] for key in ("created", "updated", "unchanged", "deactivated")},
            {"created": 3, "updated": 0, "unchanged": 0, "deactivated": 0},
        )
        self.assertIn("warnings", data)

        response = self.client.post(
            "/api/v1/suppliers/import",
            files={"file": ("doc.pdf", b"%PDF", "application/pdf")},
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn(".xlsx", response.json()["error"]["message"])

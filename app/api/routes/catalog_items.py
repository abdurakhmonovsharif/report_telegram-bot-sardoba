"""Products (товары) and suppliers (поставщики) for the admin panel.

    GET    /api/v1/{products|suppliers}            list: search, is_active, sort, page, page_size
    GET    /api/v1/{products|suppliers}/{id}
    POST   /api/v1/{products|suppliers}            create
    PUT    /api/v1/{products|suppliers}/{id}       update (only the fields sent)
    DELETE /api/v1/{products|suppliers}/{id}
    POST   /api/v1/{products|suppliers}/import     multipart: file (.xlsx/.csv), deactivate_missing
"""

# No "from __future__ import annotations": FastAPI must see the payload model class
# that each router is built with, not the name of a local variable.
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Path, Query, Request, UploadFile
from pydantic import BaseModel, ConfigDict

from app.api.dependencies import get_current_admin, get_db
from app.api.responses import ok, paginated
from app.db.catalog_repository import CatalogRepository
from app.db.database import Database
from app.services.catalog_import import PRODUCTS, SUPPLIERS, CatalogKind
from app.services.catalog_service import CatalogService


class ProductPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str | None = None
    name: str | None = None
    unit: str | None = None
    is_active: bool | None = None


class SupplierPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str | None = None
    name: str | None = None
    is_active: bool | None = None


def _service(kind: CatalogKind, request: Request, db: Database, admin: dict[str, Any]) -> CatalogService:
    settings = getattr(request.app.state, "settings", None)
    return CatalogService(
        CatalogRepository(db),
        kind,
        audit=db.log_audit,
        admin_id=admin.get("id") if admin else None,
        normalize_warehouse=getattr(settings, "normalize_warehouse_slug", None),
    )


def _build_router(kind: CatalogKind, payload_model: type[BaseModel], tag: str) -> APIRouter:
    router = APIRouter(prefix=f"/api/v1/{kind.key}", tags=[tag])

    @router.get("")
    async def list_items(
        request: Request,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=200),
        search: str | None = Query(default=None),
        is_active: bool | None = Query(default=None),
        sort: str = Query(default="name"),
        db: Database = Depends(get_db),
        admin: dict = Depends(get_current_admin),
    ) -> dict:
        items, total = await _service(kind, request, db, admin).list(
            page=page, page_size=page_size, search=search, is_active=is_active, sort=sort
        )
        return paginated(items=items, total=total, page=page, page_size=page_size)

    @router.post("/import")
    async def import_items(
        request: Request,
        file: UploadFile = File(...),
        deactivate_missing: bool = Form(default=False),
        db: Database = Depends(get_db),
        admin: dict = Depends(get_current_admin),
    ) -> dict:
        content = await file.read()
        summary = await _service(kind, request, db, admin).import_file(
            content,
            file.filename or "",
            deactivate_missing=deactivate_missing,
            source="excel",
        )
        return ok(summary.as_dict())

    @router.get("/{item_id}")
    async def get_item(
        request: Request,
        item_id: int = Path(..., ge=1),
        db: Database = Depends(get_db),
        admin: dict = Depends(get_current_admin),
    ) -> dict:
        return ok(await _service(kind, request, db, admin).get(item_id))

    @router.post("", status_code=201)
    async def create_item(
        request: Request,
        payload: payload_model,  # type: ignore[valid-type]
        db: Database = Depends(get_db),
        admin: dict = Depends(get_current_admin),
    ) -> dict:
        return ok(await _service(kind, request, db, admin).create(payload.model_dump()))

    @router.put("/{item_id}")
    async def update_item(
        request: Request,
        payload: payload_model,  # type: ignore[valid-type]
        item_id: int = Path(..., ge=1),
        db: Database = Depends(get_db),
        admin: dict = Depends(get_current_admin),
    ) -> dict:
        return ok(await _service(kind, request, db, admin).update(item_id, payload.model_dump(exclude_unset=True)))

    @router.delete("/{item_id}")
    async def delete_item(
        request: Request,
        item_id: int = Path(..., ge=1),
        db: Database = Depends(get_db),
        admin: dict = Depends(get_current_admin),
    ) -> dict:
        return ok(await _service(kind, request, db, admin).delete(item_id))

    return router


products_router = _build_router(PRODUCTS, ProductPayload, "products")
suppliers_router = _build_router(SUPPLIERS, SupplierPayload, "suppliers")

"""Supplier catalog used by the arrival flow to check the supplier name.

Works like the product catalog: the active suppliers (imported from the iiko
«Поставщики» export in the admin panel) are kept in memory; a typed name is
matched exactly by name, remembered alias or code, otherwise the closest
suppliers are suggested. With no suppliers loaded the check is off and the
typed name is kept as before.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Iterable, Protocol

from rapidfuzz import process

from app.core.product_text import normalize_product_name
from app.services import catalog_events
from app.services.product_catalog import (
    CACHE_TTL_SECONDS,
    RELATIVE_SCORE_WINDOW,
    SUGGESTION_LIMIT,
    SUGGESTION_SCORE_CUTOFF,
    _best_alias_score,
)

FREQUENT_LIMIT = 6
FREQUENT_DAYS = 180
SEARCH_LIMIT = 100

_QUOTES_RE = re.compile(r"[\"'«»“”„`\\]")


def normalize_supplier_name(text: str) -> str:
    return normalize_product_name(_QUOTES_RE.sub(" ", text or ""))


@dataclass(frozen=True)
class Supplier:
    id: int
    name: str
    code: str | None = None
    aliases: tuple[str, ...] = ()

    @property
    def normalized(self) -> str:
        return normalize_supplier_name(self.name)


@dataclass
class SupplierMatch:
    exact: Supplier | None = None
    suggestions: list[Supplier] = field(default_factory=list)
    catalog_active: bool = True


class SupplierStore(Protocol):
    async def list_active_suppliers(self) -> list[dict[str, Any]]: ...

    async def add_supplier_alias(self, *, supplier_id: int, alias: str, source: str) -> None: ...


class SupplierCatalog:
    def __init__(
        self,
        store: SupplierStore | None = None,
        suppliers: Iterable[Supplier] | None = None,
        *,
        allow_unknown: bool = True,
    ) -> None:
        self._store = store
        self.allow_unknown = allow_unknown
        self._loaded_at = 0.0
        self._version = catalog_events.version(catalog_events.SUPPLIERS)
        self._suppliers: dict[int, Supplier] = {}
        self._by_key: dict[str, Supplier] = {}
        self._by_code: dict[str, Supplier] = {}
        self._frequent: dict[str, tuple[float, list[Supplier]]] = {}
        if suppliers is not None:
            self._index(list(suppliers))
            self._loaded_at = float("inf")

    # -- loading -----------------------------------------------------------------

    def _index(self, suppliers: list[Supplier]) -> None:
        self._suppliers = {supplier.id: supplier for supplier in suppliers}
        by_key: dict[str, Supplier] = {}
        by_code: dict[str, Supplier] = {}
        for supplier in sorted(suppliers, key=lambda item: item.id):
            for key in (supplier.normalized, *(normalize_supplier_name(alias) for alias in supplier.aliases)):
                if key:
                    by_key.setdefault(key, supplier)
            if supplier.code:
                by_code.setdefault(supplier.code.strip().lower(), supplier)
        self._by_key = by_key
        self._by_code = by_code

    async def refresh(self, *, force: bool = False) -> None:
        if self._store is None:
            return
        current_version = catalog_events.version(catalog_events.SUPPLIERS)
        changed = current_version != self._version
        if not force and not changed and time.monotonic() - self._loaded_at < CACHE_TTL_SECONDS:
            return
        rows = await self._store.list_active_suppliers()
        self._index(
            [
                Supplier(
                    id=int(row["id"]),
                    name=str(row["name"]),
                    code=row.get("code"),
                    aliases=tuple(row.get("aliases") or ()),
                )
                for row in rows
            ]
        )
        if changed:
            self._frequent.clear()
        self._version = current_version
        self._loaded_at = time.monotonic()

    # -- queries -----------------------------------------------------------------

    def has_suppliers(self) -> bool:
        return bool(self._suppliers)

    def get(self, supplier_id: int) -> Supplier | None:
        return self._suppliers.get(supplier_id)

    def browse(self) -> list[Supplier]:
        return sorted(self._suppliers.values(), key=lambda supplier: supplier.name.lower())

    def find_exact(self, text: str) -> Supplier | None:
        stripped = (text or "").strip().lower()
        if stripped and stripped in self._by_code:
            return self._by_code[stripped]
        key = normalize_supplier_name(text)
        return self._by_key.get(key) if key else None

    def _ranked(self, text: str, *, limit: int, cutoff: float) -> list[Supplier]:
        query = normalize_supplier_name(text)
        if not query or not self._suppliers:
            return []
        choices = {
            supplier.id: " | ".join(normalize_supplier_name(name) for name in (supplier.name, *supplier.aliases))
            for supplier in self._suppliers.values()
        }
        scored: dict[int, float] = {}
        for _, score, supplier_id in process.extract(
            query, choices, scorer=_best_alias_score, limit=limit * 3, score_cutoff=cutoff
        ):
            scored[supplier_id] = max(scored.get(supplier_id, 0.0), score)
        if not scored:
            return []
        best = max(scored.values())
        ranked = sorted(
            (item for item in scored.items() if item[1] >= best - RELATIVE_SCORE_WINDOW),
            key=lambda item: (-item[1], self._suppliers[item[0]].name.lower()),
        )
        return [self._suppliers[supplier_id] for supplier_id, _ in ranked[:limit]]

    def match(self, text: str) -> SupplierMatch:
        if not self.has_suppliers():
            return SupplierMatch(catalog_active=False)
        exact = self.find_exact(text)
        if exact is not None:
            return SupplierMatch(exact=exact)
        return SupplierMatch(
            suggestions=self._ranked(text, limit=SUGGESTION_LIMIT, cutoff=SUGGESTION_SCORE_CUTOFF)
        )

    def search(self, text: str, *, limit: int = SEARCH_LIMIT) -> list[Supplier]:
        """Suppliers for the live search: name or code prefix matches A–Z, then fuzzy ones."""
        query = normalize_supplier_name(text)
        if not query:
            return self.browse()[:limit]
        code_query = (text or "").strip().lower()
        prefix = [
            supplier
            for supplier in self._suppliers.values()
            if (supplier.code and supplier.code.lower().startswith(code_query))
            or any(
                normalize_supplier_name(name).startswith(query) or f" {query}" in normalize_supplier_name(name)
                for name in (supplier.name, *supplier.aliases)
            )
        ]
        prefix.sort(key=lambda supplier: supplier.name.lower())
        result = prefix[:limit]
        if len(result) < 5 and len(query) >= 3:
            seen = {supplier.id for supplier in result}
            for supplier in self._ranked(text, limit=limit, cutoff=70):
                if supplier.id not in seen:
                    result.append(supplier)
                    seen.add(supplier.id)
                if len(result) >= limit:
                    break
        return result

    async def frequent(self, warehouse_slug: str | None, limit: int = FREQUENT_LIMIT) -> list[Supplier]:
        """Suppliers this warehouse used most in recent arrivals, most used first."""
        loader = getattr(self._store, "list_frequent_suppliers", None)
        if not warehouse_slug or loader is None:
            return []
        await self.refresh()
        cached = self._frequent.get(warehouse_slug)
        if cached is not None and time.monotonic() - cached[0] < CACHE_TTL_SECONDS:
            return cached[1][:limit]
        try:
            rows = await loader(warehouse_slug, days=FREQUENT_DAYS)
        except Exception:
            return cached[1][:limit] if cached is not None else []

        uses: dict[int, int] = {}
        for row in rows:
            supplier = None
            raw_id = row.get("supplier_id")
            if raw_id is not None:
                supplier = self._suppliers.get(int(raw_id))
            if supplier is None:
                supplier = self.find_exact(str(row.get("supplier_name") or ""))
            if supplier is None:
                continue
            uses[supplier.id] = uses.get(supplier.id, 0) + int(row.get("uses") or 0)

        ranked = sorted(uses, key=lambda supplier_id: (-uses[supplier_id], self._suppliers[supplier_id].name.lower()))
        suppliers = [self._suppliers[supplier_id] for supplier_id in ranked]
        self._frequent[warehouse_slug] = (time.monotonic(), suppliers)
        return suppliers[:limit]

    async def all_by_use(self, warehouse_slug: str | None) -> list[Supplier]:
        """For the empty inline search: the warehouse's frequent suppliers first, then A–Z."""
        frequent = await self.frequent(warehouse_slug, limit=SEARCH_LIMIT)
        seen = {supplier.id for supplier in frequent}
        return frequent + [supplier for supplier in self.browse() if supplier.id not in seen]

    async def remember_alias(self, supplier: Supplier, typed_text: str) -> None:
        """Remember that ``typed_text`` means ``supplier`` so it matches exactly next time."""
        key = normalize_supplier_name(typed_text)
        if not key or key == supplier.normalized:
            return
        self._by_key.setdefault(key, supplier)
        if self._store is not None:
            await self._store.add_supplier_alias(supplier_id=supplier.id, alias=typed_text.strip(), source="bot_pick")

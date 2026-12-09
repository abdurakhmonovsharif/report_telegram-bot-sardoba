"""Product catalog used by the bot to check product names.

The catalog keeps the active products (later synced from iiko) in memory and
answers two questions:

* ``match``: is this typed name a known product, and if not, which products
  did the person most likely mean?
* ``search``: products for the live inline search, as the person types;
* ``browse``: every product of one warehouse, for the search opened empty.

Nothing here locks a person into one warehouse: a typed name is matched and
searched across all products. The warehouse only decides the order, through
each product's "home" warehouse (its own slug, or one guessed from its name).

Where the products come from is not this class's concern: they are read from
the ``products`` table, which is filled by ``app.tools.import_products`` from an
iiko Excel export today and can be filled by an iiko API sync later.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Iterable, Protocol

from rapidfuzz import fuzz, process

from app.core.product_icons import product_home_warehouse
from app.services import catalog_events
from app.core.product_text import extract_volume, normalize_product_name, strip_volume

SUGGESTION_SCORE_CUTOFF = 65
# Only suggest products scoring close to the best one, so a clear typo gets one answer.
RELATIVE_SCORE_WINDOW = 12
SUGGESTION_LIMIT = 5
SEARCH_LIMIT = 100
# Fallback only: admin panel changes reload the catalog at once (catalog_events).
CACHE_TTL_SECONDS = 60
FREQUENT_LIMIT = 6
FREQUENT_DAYS = 120


@dataclass(frozen=True)
class Product:
    id: int
    name: str
    warehouse_slug: str | None = None
    external_id: str | None = None
    unit: str | None = None
    volume: float | None = None
    aliases: tuple[str, ...] = ()

    @property
    def normalized(self) -> str:
        return normalize_product_name(self.name)


@dataclass
class MatchResult:
    exact: Product | None = None
    suggestions: list[Product] = field(default_factory=list)
    catalog_active: bool = True

    @property
    def is_exact(self) -> bool:
        return self.exact is not None


class ProductStore(Protocol):
    async def list_active_products(self) -> list[dict[str, Any]]: ...

    async def add_product_alias(self, *, product_id: int, alias: str, source: str) -> None: ...


def _volumes_conflict(query_volume: float | None, product_volume: float | None) -> bool:
    return (
        query_volume is not None
        and product_volume is not None
        and abs(query_volume - product_volume) > 1e-6
    )


class ProductCatalog:
    def __init__(
        self,
        store: ProductStore | None = None,
        products: Iterable[Product] | None = None,
        *,
        allow_unknown: bool = True,
    ) -> None:
        self._store = store
        self.allow_unknown = allow_unknown
        self._loaded_at = 0.0
        self._version = catalog_events.version(catalog_events.PRODUCTS)
        self._products: dict[int, Product] = {}
        self._by_key: dict[tuple[str | None, str], Product] = {}
        self._home: dict[int, str | None] = {}
        # warehouse slug -> (loaded at, products by recent use, most used first)
        self._frequent: dict[str, tuple[float, list[Product]]] = {}
        if products is not None:
            self._index(list(products))
            self._loaded_at = float("inf")

    # -- loading -----------------------------------------------------------------

    def _index(self, products: list[Product]) -> None:
        self._products = {product.id: product for product in products}
        self._home = {
            product.id: product_home_warehouse(product.name, product.unit, product.warehouse_slug)
            for product in products
        }
        by_key: dict[tuple[str | None, str], Product] = {}
        for product in products:
            keys = [product.normalized, *(normalize_product_name(alias) for alias in product.aliases)]
            for key in keys:
                if key:
                    by_key.setdefault((product.warehouse_slug, key), product)
        self._by_key = by_key

    async def refresh(self, *, force: bool = False) -> None:
        if self._store is None:
            return
        current_version = catalog_events.version(catalog_events.PRODUCTS)
        changed = current_version != self._version
        if not force and not changed and time.monotonic() - self._loaded_at < CACHE_TTL_SECONDS:
            return
        rows = await self._store.list_active_products()
        if changed:
            self._frequent.clear()
        self._version = current_version
        products = [
            Product(
                id=int(row["id"]),
                name=str(row["name"]),
                warehouse_slug=row.get("warehouse_slug"),
                external_id=row.get("external_id"),
                unit=row.get("unit"),
                volume=float(row["volume"]) if row.get("volume") is not None else None,
                aliases=tuple(row.get("aliases") or ()),
            )
            for row in rows
        ]
        self._index(products)
        self._loaded_at = time.monotonic()

    # -- queries -----------------------------------------------------------------

    def _scope(self, warehouse_slug: str | None) -> list[Product]:
        if warehouse_slug is None:
            return list(self._products.values())
        return [
            product
            for product in self._products.values()
            if product.warehouse_slug in {warehouse_slug, None}
        ]

    def has_products(self, warehouse_slug: str | None = None) -> bool:
        # Any warehouse may take any product, so one product anywhere turns the check on.
        return bool(self._products)

    def home(self, product: Product) -> str | None:
        """The warehouse the product belongs to (None: no home, listed in every warehouse)."""
        if product.id in self._home:
            return self._home[product.id]
        return product_home_warehouse(product.name, product.unit, product.warehouse_slug)

    def browse(self, warehouse_slug: str | None) -> list[Product]:
        """Every product of the warehouse A–Z, then the products without a home A–Z."""
        by_name = sorted(self._products.values(), key=lambda product: product.name.lower())
        if warehouse_slug is None:
            return by_name
        own = [product for product in by_name if self.home(product) == warehouse_slug]
        homeless = [product for product in by_name if self.home(product) is None]
        return own + homeless

    def get(self, product_id: int) -> Product | None:
        return self._products.get(product_id)

    def find_exact(self, text: str, warehouse_slug: str | None) -> Product | None:
        key = normalize_product_name(text)
        if not key:
            return None
        for slug in (warehouse_slug, None):
            product = self._by_key.get((slug, key))
            if product is not None:
                return product
        # No lock: a product of another warehouse is still the product the person typed.
        for (_, product_key), product in self._by_key.items():
            if product_key == key:
                return product
        return None

    def _ranked(self, text: str, warehouse_slug: str | None, *, limit: int, cutoff: float) -> list[Product]:
        candidates = self._scope(None)
        query = normalize_product_name(text)
        if not query or not candidates:
            return []
        query_volume = extract_volume(text)
        query_core = strip_volume(query) or query

        same_volume: dict[int, str] = {}
        other_volume: dict[int, str] = {}
        for product in candidates:
            product_volume = product.volume if product.volume is not None else extract_volume(product.name)
            names = [product.name, *product.aliases]
            key = " | ".join(strip_volume(normalize_product_name(name)) for name in names)
            if _volumes_conflict(query_volume, product_volume):
                other_volume[product.id] = key
            else:
                same_volume[product.id] = key

        ranked = self._score(query_core, same_volume, limit=limit, cutoff=cutoff)
        if not ranked:
            # Nothing with the typed volume: show the same product in other volumes,
            # never as an exact match, so the person picks the right one consciously.
            ranked = self._score(query_core, other_volume, limit=limit, cutoff=cutoff)
        products = [self._products[product_id] for product_id in ranked]
        # The matches left are all close to the best one: the warehouse's own products first.
        return sorted(products, key=lambda product: self.home(product) not in {warehouse_slug, None})

    def _score(self, query: str, choices: dict[int, str], *, limit: int, cutoff: float) -> list[int]:
        if not choices:
            return []
        scored: dict[int, float] = {}
        for _, score, product_id in process.extract(
            query,
            choices,
            scorer=_best_alias_score,
            limit=limit * 3,
            score_cutoff=cutoff,
        ):
            scored[product_id] = max(scored.get(product_id, 0.0), score)
        if not scored:
            return []
        best = max(scored.values())
        ranked = sorted(
            (item for item in scored.items() if item[1] >= best - RELATIVE_SCORE_WINDOW),
            key=lambda item: (-item[1], self._products[item[0]].name),
        )
        return [product_id for product_id, _ in ranked[:limit]]

    def match(self, text: str, warehouse_slug: str | None) -> MatchResult:
        if not self.has_products(warehouse_slug):
            return MatchResult(catalog_active=False)
        exact = self.find_exact(text, warehouse_slug)
        if exact is not None:
            return MatchResult(exact=exact)
        return MatchResult(
            suggestions=self._ranked(
                text,
                warehouse_slug,
                limit=SUGGESTION_LIMIT,
                cutoff=SUGGESTION_SCORE_CUTOFF,
            )
        )

    def search(self, text: str, warehouse_slug: str | None, *, limit: int = SEARCH_LIMIT) -> list[Product]:
        """Products for the live search across all warehouses: prefix matches first, then
        fuzzy ones; within each, the warehouse's own products before the others."""
        scope = self._scope(None)
        query = normalize_product_name(text)
        if not query:
            return self.browse(warehouse_slug)[:limit]

        prefix = [
            product
            for product in scope
            if any(
                normalize_product_name(name).startswith(query) or f" {query}" in normalize_product_name(name)
                for name in (product.name, *product.aliases)
            )
        ]
        prefix.sort(
            key=lambda product: (self.home(product) not in {warehouse_slug, None}, product.name.lower())
        )
        result = prefix[:limit]
        if len(result) < 5 and len(query) >= 4:
            seen = {product.id for product in result}
            for product in self._ranked(text, warehouse_slug, limit=limit, cutoff=70):
                if product.id not in seen:
                    result.append(product)
                    seen.add(product.id)
                if len(result) >= limit:
                    break
        return result

    async def frequent(self, warehouse_slug: str | None, limit: int = FREQUENT_LIMIT) -> list[Product]:
        """Products this warehouse used most in recent requests, most used first."""
        loader = getattr(self._store, "list_frequent_line_items", None)
        if not warehouse_slug or loader is None:
            return []
        cached = self._frequent.get(warehouse_slug)
        if cached is not None and time.monotonic() - cached[0] < CACHE_TTL_SECONDS:
            return cached[1][:limit]

        await self.refresh()
        try:
            rows = await loader(warehouse_slug, days=FREQUENT_DAYS)
        except Exception:
            return cached[1][:limit] if cached is not None else []

        uses: dict[int, int] = {}
        for row in rows:
            product = None
            raw_id = str(row.get("product_id") or "").strip()
            if raw_id.isdigit():
                product = self._products.get(int(raw_id))
            if product is None:
                product = self.find_exact(str(row.get("product_name") or ""), warehouse_slug)
            if product is None or self.home(product) not in {warehouse_slug, None}:
                continue
            uses[product.id] = uses.get(product.id, 0) + int(row.get("uses") or 0)

        ranked = sorted(uses, key=lambda product_id: (-uses[product_id], self._products[product_id].name.lower()))
        products = [self._products[product_id] for product_id in ranked]
        self._frequent[warehouse_slug] = (time.monotonic(), products)
        return products[:limit]

    async def remember_alias(self, product: Product, typed_text: str) -> None:
        """Remember that ``typed_text`` means ``product`` so it matches exactly next time."""
        key = normalize_product_name(typed_text)
        if not key or key == product.normalized:
            return
        self._by_key.setdefault((product.warehouse_slug, key), product)
        if self._store is not None:
            await self._store.add_product_alias(product_id=product.id, alias=typed_text.strip(), source="bot_pick")


def product_in_scope(product: Product, warehouse_slug: str | None) -> bool:
    return warehouse_slug is None or product.warehouse_slug in {warehouse_slug, None}


def _best_alias_score(query: str, choice: str, **kwargs: Any) -> float:
    return max(
        max(fuzz.WRatio(query, option), fuzz.token_set_ratio(query, option))
        for option in choice.split(" | ")
        if option
    ) if choice else 0.0

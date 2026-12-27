"""Live product search through Telegram inline mode.

The product prompts carry a "🔎 Найти товар" button that opens
``@bot <query>`` in the user's input field. As the user types, Telegram sends
inline queries here and shows the matching products. Picking one sends the
exact catalog name to the chat, which the normal product step then accepts as
an exact match.

Opened empty, the search lists every product of the warehouse chosen in the
flow (its most used products first, then A–Z), 50 per page so the person can
scroll through all of them. Once something is typed, all warehouses are
searched: a bar arrival can still find «помидор». The warehouse's own products
come first.

At the arrival's supplier step the same search lists suppliers instead
(the warehouse's most used first, then A–Z); picking one sends its exact name.

Inline mode must be switched on for the bot in @BotFather (/setinline).
"""

from __future__ import annotations

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    InlineQuery,
    InlineQueryResultArticle,
    InlineQueryResultsButton,
    InputTextMessageContent,
)

from app.bot.handlers.common import get_user_language
from app.bot.i18n import t
from app.bot.picker_style import SUPPLIER_EMOJI, show_icons, with_icon
from app.config import Settings
from app.core.product_icons import product_icon
from app.core.units import unit_label
from app.bot.states import ActRazboraStates, ActSpisaniyaStates, ArrivalStates
from app.db.database import Database
from app.services.product_catalog import ProductCatalog
from app.services.supplier_catalog import SupplierCatalog

router = Router(name="product_search")

WAREHOUSE_LABELS = {
    "bar": "Бар",
    "kitchen": "Кухня",
    "supplies": "Средства",
    "meat": "Мясо",
}

PAGE_SIZE = 50

# Steps that search in the warehouse chosen earlier in the flow.
WAREHOUSE_PRODUCT_STATES = {
    ArrivalStates.waiting_product_name.state,
    ActSpisaniyaStates.waiting_product_name.state,
}
SUPPLIER_STATES = {ArrivalStates.waiting_supplier.state}
ACT_PRODUCT_STATES = {
    ActRazboraStates.waiting_product_name.state,
    ActRazboraStates.waiting_nomenclature_name.state,
}


async def _warehouse_scope(state: FSMContext | None) -> tuple[bool, str | None]:
    """(is the user at a product step, warehouse slug to search in)."""
    if state is None:
        return False, None
    current = await state.get_state()
    data = await state.get_data()
    if current in WAREHOUSE_PRODUCT_STATES:
        return True, data.get("warehouse_slug")
    if current in ACT_PRODUCT_STATES:
        return True, "meat"
    return False, None


@router.inline_query()
async def product_inline_search(
    inline_query: InlineQuery,
    db: Database,
    catalog: ProductCatalog | None = None,
    state: FSMContext | None = None,
    settings: Settings | None = None,
    supplier_catalog: SupplierCatalog | None = None,
) -> None:
    lang = await get_user_language(db, inline_query.from_user)
    if state is not None and supplier_catalog is not None and await state.get_state() in SUPPLIER_STATES:
        data = await state.get_data()
        await _supplier_inline_search(inline_query, supplier_catalog, data.get("warehouse_slug"), lang)
        return
    at_product_step, warehouse_slug = await _warehouse_scope(state)

    if catalog is None or not at_product_step:
        await inline_query.answer(
            [],
            cache_time=1,
            is_personal=True,
            button=InlineQueryResultsButton(text=t("product_search_start_first", lang), start_parameter="start"),
        )
        return

    await catalog.refresh()
    query = (inline_query.query or "").strip()
    if query:
        # Typed: every warehouse, the chosen warehouse's products first.
        products = catalog.search(query, warehouse_slug)
    else:
        # Nothing typed yet: the whole warehouse, most used products first, then A–Z.
        products = catalog.browse(warehouse_slug)
        frequent = await catalog.frequent(warehouse_slug, limit=len(products) or 1) if warehouse_slug else []
        seen = {product.id for product in frequent}
        products = frequent + [product for product in products if product.id not in seen]

    raw_offset = str(getattr(inline_query, "offset", "") or "")
    offset = int(raw_offset) if raw_offset.isdigit() else 0
    page = products[offset : offset + PAGE_SIZE]
    next_offset = str(offset + PAGE_SIZE) if offset + PAGE_SIZE < len(products) else ""
    public_base_url = getattr(settings, "public_base_url", None)
    thumbnail_size = 256 if public_base_url else 72

    results = []
    for product in page:
        icon = product_icon(product.name, product.unit)
        # No picture unless icons are switched on (PICKER_SHOW_ICONS).
        thumbnail = (
            {
                "thumbnail_url": icon.picture_url(public_base_url),
                "thumbnail_width": thumbnail_size,
                "thumbnail_height": thumbnail_size,
            }
            if show_icons()
            else {}
        )
        results.append(
            InlineQueryResultArticle(
                id=str(product.id),
                title=with_icon(icon.emoji, product.name),
                **thumbnail,
                description=" · ".join(
                    part
                    for part in (unit_label(product.unit, lang), WAREHOUSE_LABELS.get(catalog.home(product) or "", ""))
                    if part
                ),
                input_message_content=InputTextMessageContent(message_text=product.name),
            )
        )
    if offset:
        # A later page of the same list: no "nothing found" row at the end.
        await inline_query.answer(results, cache_time=1, is_personal=True, next_offset=next_offset)
        return
    if not results:
        results = [
            InlineQueryResultArticle(
                id="none",
                title=t("product_search_no_results", lang),
                description=inline_query.query or "",
                input_message_content=InputTextMessageContent(message_text=inline_query.query or "-"),
            )
        ]
    await inline_query.answer(results, cache_time=1, is_personal=True, next_offset=next_offset)


def _page(items: list, inline_query: InlineQuery) -> tuple[list, int, str]:
    raw_offset = str(getattr(inline_query, "offset", "") or "")
    offset = int(raw_offset) if raw_offset.isdigit() else 0
    page = items[offset : offset + PAGE_SIZE]
    next_offset = str(offset + PAGE_SIZE) if offset + PAGE_SIZE < len(items) else ""
    return page, offset, next_offset


async def _supplier_inline_search(
    inline_query: InlineQuery,
    catalog: SupplierCatalog,
    warehouse_slug: str | None,
    lang: str,
) -> None:
    await catalog.refresh()
    query = (inline_query.query or "").strip()
    suppliers = catalog.search(query) if query else await catalog.all_by_use(warehouse_slug)
    page, offset, next_offset = _page(suppliers, inline_query)
    results = [
        InlineQueryResultArticle(
            id=f"sup{supplier.id}",
            title=with_icon(SUPPLIER_EMOJI, supplier.name),
            description=f"Код: {supplier.code}" if supplier.code else None,
            input_message_content=InputTextMessageContent(message_text=supplier.name),
        )
        for supplier in page
    ]
    if not results and not offset:
        results = [
            InlineQueryResultArticle(
                id="none",
                title=t("product_search_no_results", lang),
                description=inline_query.query or "",
                input_message_content=InputTextMessageContent(message_text=inline_query.query or "-"),
            )
        ]
    await inline_query.answer(results, cache_time=1, is_personal=True, next_offset=next_offset)

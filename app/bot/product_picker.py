"""Shared product-name step for the arrival and act razbora flows.

A product name can come in three ways:

* picked in the live inline search (the bot receives the exact catalog name);
* typed by hand and matching a product or a remembered alias exactly;
* typed by hand with a typo or an unknown word: the bot answers
  "«…» у нас нет. Вы имеете в виду:" with buttons for the closest products.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot.i18n import t
from app.core.product_icons import product_icon
from app.bot.picker_style import with_icon
from app.core.product_text import clean_display_name
from app.core.units import unit_label
from app.services.product_catalog import Product, ProductCatalog

PENDING_RAW_KEY = "pending_product_raw"
MAX_BUTTON_TEXT = 40


@dataclass
class PickedProduct:
    name: str
    product_id: int | None = None
    external_id: str | None = None
    raw_name: str | None = None
    in_catalog: bool | None = None
    unit: str | None = None

    def as_fields(self) -> dict[str, Any]:
        fields: dict[str, Any] = {"product_name": self.name}
        if self.product_id is not None:
            fields["product_id"] = self.product_id
        if self.external_id:
            fields["external_id"] = self.external_id
        if self.raw_name and self.raw_name != self.name:
            fields["raw_name"] = self.raw_name
        if self.in_catalog is not None:
            fields["in_catalog"] = self.in_catalog
        if self.unit:
            fields["unit"] = self.unit
        return fields


def _shorten(text: str, limit: int = MAX_BUTTON_TEXT) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _product_label(product: Product, lang: str) -> str:
    label = with_icon(product_icon(product.name, product.unit).emoji, product.name)
    if product.unit:
        label = f"{label} · {unit_label(product.unit, lang)}"
    return _shorten(label)


def product_search_keyboard(
    lang: str,
    *,
    query: str = "",
    frequent: list[Product] | None = None,
    prefix: str | None = None,
) -> InlineKeyboardMarkup:
    """The search button, with the warehouse's most used products above it."""
    builder = InlineKeyboardBuilder()
    if prefix:
        for product in frequent or ():
            builder.button(text=_product_label(product, lang), callback_data=f"{prefix}:prod:pick:{product.id}")
    builder.button(text=t("product_search_button", lang), switch_inline_query_current_chat=query, style="primary")
    builder.adjust(1)
    return builder.as_markup()


async def product_prompt_keyboard(
    *,
    lang: str,
    catalog: ProductCatalog | None,
    warehouse_slug: str | None,
    prefix: str,
) -> InlineKeyboardMarkup:
    """Keyboard for a product prompt: frequent products, then the search button."""
    frequent: list[Product] = []
    if catalog is not None and warehouse_slug:
        try:
            frequent = await catalog.frequent(warehouse_slug)
        except Exception:
            frequent = []
    return product_search_keyboard(lang, frequent=frequent, prefix=prefix)


def picked_product_text(name: str, unit: str | None, lang: str) -> str:
    """«✅ помидор · kg» shown when a product is chosen."""
    if unit:
        return t("product_picked_unit", lang, name=name, unit=unit_label(unit, lang))
    return t("product_picked", lang, name=name)


def product_suggestions_keyboard(
    *,
    prefix: str,
    products: list[Product],
    raw_text: str,
    lang: str,
    allow_unknown: bool,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for index, product in enumerate(products):
        builder.button(
            text=_product_label(product, lang),
            callback_data=f"{prefix}:prod:pick:{product.id}",
            style="primary" if index == 0 else None,
        )
    builder.button(text=t("product_search_button", lang), switch_inline_query_current_chat=raw_text[:64])
    builder.button(text=t("product_retype_button", lang), callback_data=f"{prefix}:prod:retype")
    if allow_unknown:
        builder.button(
            text=_shorten(t("product_unknown_button", lang, text=raw_text), 60),
            callback_data=f"{prefix}:prod:unknown",
        )
    builder.adjust(1)
    return builder.as_markup()


def _from_product(product: Product, raw_text: str) -> PickedProduct:
    return PickedProduct(
        name=product.name,
        product_id=product.id,
        external_id=product.external_id,
        raw_name=raw_text,
        in_catalog=True,
        unit=product.unit,
    )


async def resolve_typed_product(
    *,
    message: Message,
    state: FSMContext,
    catalog: ProductCatalog | None,
    warehouse_slug: str | None,
    prefix: str,
    lang: str,
) -> PickedProduct | None:
    """Check a typed name. Returns the product to use, or None after asking the user."""
    raw_text = clean_display_name(message.text or "")
    if catalog is None:
        return PickedProduct(name=raw_text)

    await catalog.refresh()
    result = catalog.match(raw_text, warehouse_slug)
    if not result.catalog_active:
        return PickedProduct(name=raw_text)
    if result.exact is not None:
        # Forget an older typo, so a later button press is not saved as its alias.
        await state.update_data(**{PENDING_RAW_KEY: None})
        return _from_product(result.exact, raw_text)

    await state.update_data(**{PENDING_RAW_KEY: raw_text})
    text_key = "product_not_found_suggest" if result.suggestions else "product_not_found_no_suggestions"
    await message.answer(
        t(text_key, lang, text=raw_text),
        reply_markup=product_suggestions_keyboard(
            prefix=prefix,
            products=result.suggestions,
            raw_text=raw_text,
            lang=lang,
            allow_unknown=getattr(catalog, "allow_unknown", True),
        ),
    )
    return None


async def resolve_product_callback(
    *,
    callback: CallbackQuery,
    state: FSMContext,
    catalog: ProductCatalog | None,
    lang: str,
) -> tuple[str, PickedProduct | None]:
    """Handle a press on a suggestion button.

    Returns ("picked", product), ("retype", None) or ("invalid", None).
    """
    action = (callback.data or "").split(":prod:", 1)[-1]
    data = await state.get_data()
    raw_text = str(data.get(PENDING_RAW_KEY) or "")

    if action == "retype":
        await state.update_data(**{PENDING_RAW_KEY: None})
        return "retype", None

    if action == "unknown":
        if not raw_text or (catalog is not None and not getattr(catalog, "allow_unknown", True)):
            return "invalid", None
        await state.update_data(**{PENDING_RAW_KEY: None})
        return "picked", PickedProduct(name=raw_text, raw_name=raw_text, in_catalog=False)

    if action.startswith("pick:") and catalog is not None:
        try:
            product_id = int(action.split(":", 1)[1])
        except ValueError:
            return "invalid", None
        await catalog.refresh()
        product = catalog.get(product_id)
        if product is None:
            return "invalid", None
        if raw_text:
            try:
                await catalog.remember_alias(product, raw_text)
            except Exception:
                pass
        await state.update_data(**{PENDING_RAW_KEY: None})
        return "picked", _from_product(product, raw_text)

    return "invalid", None

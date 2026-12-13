"""Supplier step of the arrival flow, the same way products are picked.

A supplier can be:

* pressed among the warehouse's most used suppliers under the prompt;
* picked in the live inline search (the bot receives the exact supplier name);
* typed by hand and matching a supplier name, remembered alias or code exactly;
* typed with a typo: the bot answers «Поставщика «…» нет в списке. Вы имеете в виду:»
  with the closest suppliers, a search button and «type again».

Only suppliers from the list can be chosen. New suppliers are added in the admin
panel, never from the bot: there is no "not in the list" button, and with no
suppliers in the database the bot asks to contact the admin.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot.i18n import t
from app.bot.picker_style import SUPPLIER_EMOJI, with_icon
from app.bot.product_picker import _shorten
from app.core.product_text import clean_display_name
from app.services.supplier_catalog import Supplier, SupplierCatalog

PENDING_SUPPLIER_KEY = "pending_supplier_raw"
CALLBACK_PART = ":sup:"


@dataclass
class PickedSupplier:
    name: str
    supplier_id: int | None = None
    code: str | None = None
    in_catalog: bool | None = None

    def as_fields(self) -> dict[str, Any]:
        return {
            "supplier_name": self.name,
            "supplier_id": self.supplier_id,
            "supplier_code": self.code,
            "supplier_in_catalog": self.in_catalog,
        }


def _supplier_label(supplier: Supplier) -> str:
    return _shorten(with_icon(SUPPLIER_EMOJI, supplier.name))


def _from_supplier(supplier: Supplier) -> PickedSupplier:
    return PickedSupplier(name=supplier.name, supplier_id=supplier.id, code=supplier.code, in_catalog=True)


def supplier_search_keyboard(
    lang: str,
    *,
    prefix: str,
    frequent: list[Supplier] | None = None,
    query: str = "",
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for supplier in frequent or ():
        builder.button(text=_supplier_label(supplier), callback_data=f"{prefix}{CALLBACK_PART}pick:{supplier.id}")
    builder.button(text=t("supplier_search_button", lang), switch_inline_query_current_chat=query, style="primary")
    builder.adjust(1)
    return builder.as_markup()


async def supplier_prompt(
    *,
    lang: str,
    catalog: SupplierCatalog | None,
    warehouse_slug: str | None,
    prefix: str,
) -> tuple[str, InlineKeyboardMarkup | None]:
    """Prompt text and keyboard for the supplier step (no keyboard when there is no list)."""
    if catalog is None:
        return t("supplier_catalog_unavailable", lang), None
    try:
        await catalog.refresh()
    except Exception:
        # The list could not be loaded just now: still offer the search, a typed name is checked again.
        return t("supplier_prompt_catalog", lang), supplier_search_keyboard(lang, prefix=prefix)
    if not catalog.has_suppliers():
        return t("supplier_catalog_unavailable", lang), None
    try:
        frequent = await catalog.frequent(warehouse_slug)
    except Exception:
        frequent = []
    return t("supplier_prompt_catalog", lang), supplier_search_keyboard(lang, prefix=prefix, frequent=frequent)


def supplier_suggestions_keyboard(
    *,
    prefix: str,
    suppliers: list[Supplier],
    raw_text: str,
    lang: str,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for index, supplier in enumerate(suppliers):
        builder.button(
            text=_supplier_label(supplier),
            callback_data=f"{prefix}{CALLBACK_PART}pick:{supplier.id}",
            style="primary" if index == 0 else None,
        )
    builder.button(text=t("supplier_search_button", lang), switch_inline_query_current_chat=raw_text[:64])
    builder.button(text=t("product_retype_button", lang), callback_data=f"{prefix}{CALLBACK_PART}retype")
    builder.adjust(1)
    return builder.as_markup()


async def resolve_typed_supplier(
    *,
    message: Message,
    state: FSMContext,
    catalog: SupplierCatalog | None,
    prefix: str,
    lang: str,
) -> PickedSupplier | None:
    """Check a typed supplier. Returns the supplier to use, or None after asking the user."""
    raw_text = clean_display_name(message.text or "")
    result = None
    if catalog is not None:
        await catalog.refresh()
        result = catalog.match(raw_text)
    if result is None or not result.catalog_active:
        # No supplier list loaded: nothing can be chosen, and a typed name is never kept.
        await message.answer(t("supplier_catalog_unavailable", lang))
        return None
    if result.exact is not None:
        await state.update_data(**{PENDING_SUPPLIER_KEY: None})
        return _from_supplier(result.exact)

    await state.update_data(**{PENDING_SUPPLIER_KEY: raw_text})
    text_key = "supplier_not_found_suggest" if result.suggestions else "supplier_not_found_no_suggestions"
    await message.answer(
        t(text_key, lang, text=raw_text),
        reply_markup=supplier_suggestions_keyboard(
            prefix=prefix,
            suppliers=result.suggestions,
            raw_text=raw_text,
            lang=lang,
        ),
    )
    return None


async def resolve_supplier_callback(
    *,
    callback: CallbackQuery,
    state: FSMContext,
    catalog: SupplierCatalog | None,
) -> tuple[str, PickedSupplier | None]:
    """Handle a press on a supplier button: ("picked", supplier), ("retype", None) or ("invalid", None)."""
    action = (callback.data or "").split(CALLBACK_PART, 1)[-1]
    data = await state.get_data()
    raw_text = str(data.get(PENDING_SUPPLIER_KEY) or "")

    if action == "retype":
        await state.update_data(**{PENDING_SUPPLIER_KEY: None})
        return "retype", None

    if action.startswith("pick:") and catalog is not None:
        try:
            supplier_id = int(action.split(":", 1)[1])
        except ValueError:
            return "invalid", None
        await catalog.refresh()
        supplier = catalog.get(supplier_id)
        if supplier is None:
            return "invalid", None
        if raw_text:
            try:
                await catalog.remember_alias(supplier, raw_text)
            except Exception:
                pass
        await state.update_data(**{PENDING_SUPPLIER_KEY: None})
        return "picked", _from_supplier(supplier)

    return "invalid", None

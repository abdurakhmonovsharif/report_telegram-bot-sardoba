"""«Акт списания»: branch → warehouse → products → photo → date → reason → group."""

from __future__ import annotations

from datetime import date
from html import escape
from typing import Any

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.handlers.common import (
    clear_inline_keyboard,
    date_from_callback,
    get_user_language,
    read_user_date,
    remove_inline_keyboard,
    serialize_telegram_photo,
    show_date_calendar,
)
from app.bot.i18n import t
from app.bot.keyboards import (
    arrival_items_keyboard,
    arrival_photo_keyboard,
    branch_keyboard,
    date_keyboard,
    optional_comment_keyboard,
    start_entry_keyboard,
    warehouse_keyboard,
)
from app.bot.product_picker import (
    PickedProduct,
    picked_product_text,
    product_prompt_keyboard,
    resolve_product_callback,
    resolve_typed_product,
)
from app.bot.states import ActSpisaniyaStates
from app.core.units import parse_quantity, quantity_example, unit_label
from app.core.writeoff import OPERATION_TYPE, writeoff_warehouses
from app.db.database import Database
from app.services.product_catalog import ProductCatalog
from app.services.request_service import ReportDeliveryError, RequestService

PREFIX = OPERATION_TYPE
LINE_ITEM_FIELDS = ("product_id", "external_id", "raw_name", "in_catalog", "unit")
MAX_REASON_LENGTH = 500

router = Router(name="act_spisaniya")
router.message.filter(F.chat.type == ChatType.PRIVATE)
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)


# ---------- prompts ----------


def _warehouse_choices(branch_slug: str | None) -> list[dict[str, Any]]:
    return [
        {"id": index, "name": warehouse.name}
        for index, warehouse in enumerate(writeoff_warehouses(branch_slug))
    ]


async def _ask_warehouse(message: Message, state: FSMContext, lang: str) -> None:
    data = await state.get_data()
    await state.set_state(ActSpisaniyaStates.selecting_warehouse)
    await message.answer(
        t("select_warehouse", lang),
        reply_markup=warehouse_keyboard(
            _warehouse_choices(data.get("branch_slug")),
            f"{PREFIX}:warehouse",
            lang=lang,
            back_callback=f"{PREFIX}:back:branch",
        ),
    )


async def _ask_product(message: Message, state: FSMContext, catalog: ProductCatalog | None, lang: str) -> None:
    data = await state.get_data()
    await state.set_state(ActSpisaniyaStates.waiting_product_name)
    await message.answer(
        t("product_name_prompt", lang),
        reply_markup=await product_prompt_keyboard(
            lang=lang,
            catalog=catalog,
            warehouse_slug=data.get("warehouse_slug"),
            prefix=PREFIX,
        ),
    )


async def _ask_quantity(message: Message, state: FSMContext, lang: str) -> None:
    data = await state.get_data()
    unit = (data.get("current_product_meta") or {}).get("unit")
    await state.set_state(ActSpisaniyaStates.waiting_quantity)
    if unit:
        text = t(
            "act_spisaniya_quantity_prompt_unit",
            lang,
            unit=unit_label(unit, lang),
            example=quantity_example(unit),
        )
    else:
        text = t("quantity_prompt", lang)
    await message.answer(text)


async def _ask_items(message: Message, state: FSMContext, lang: str) -> None:
    data = await state.get_data()
    await state.set_state(ActSpisaniyaStates.confirming_items)
    await message.answer(
        t("arrival_items_prompt", lang, items=_format_items(data.get("line_items") or [], lang)),
        reply_markup=arrival_items_keyboard(lang, back_callback=f"{PREFIX}:back:quantity", prefix=PREFIX),
    )


async def _ask_photos(message: Message, state: FSMContext, lang: str) -> None:
    await state.set_state(ActSpisaniyaStates.collecting_photos)
    await message.answer(t("act_spisaniya_photo_prompt", lang), reply_markup=_photo_keyboard(lang))


async def _ask_date(message: Message, state: FSMContext, lang: str) -> None:
    await state.set_state(ActSpisaniyaStates.waiting_date)
    await message.answer(t("date_prompt", lang), reply_markup=date_keyboard(PREFIX, lang))


async def _ask_reason(message: Message, state: FSMContext, lang: str) -> None:
    await state.set_state(ActSpisaniyaStates.waiting_reason)
    await message.answer(t("act_spisaniya_reason_prompt", lang), reply_markup=_reason_keyboard(lang))


def _photo_keyboard(lang: str):
    return arrival_photo_keyboard(lang, back_callback=f"{PREFIX}:back:items", prefix=PREFIX)


def _reason_keyboard(lang: str):
    return optional_comment_keyboard(PREFIX, lang, back_callback=f"{PREFIX}:back:date")


def _format_items(items: list[dict[str, Any]], lang: str) -> str:
    lines = []
    for item in items:
        amount = f"{item['quantity']} {unit_label(item.get('unit'), lang)}".strip()
        lines.append(f"• {escape(str(item['product_name']))} — {escape(amount)}")
    return "\n".join(lines)


async def _use_buttons(callback: CallbackQuery, lang: str) -> None:
    await callback.answer(t("use_buttons", lang), show_alert=True)


# ---------- branch and warehouse ----------


@router.callback_query(ActSpisaniyaStates.selecting_branch, F.data.startswith(f"{PREFIX}:branch:"))
async def act_spisaniya_branch(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    try:
        branch_id = int(callback.data.rsplit(":", 1)[-1])
    except ValueError:
        await _use_buttons(callback, lang)
        return
    branch = await db.get_branch_by_id(branch_id)
    if branch is None or not branch.get("is_active"):
        await _use_buttons(callback, lang)
        return

    await state.update_data(branch_id=branch_id, branch=branch["bot_name"], branch_slug=branch.get("slug"))
    if callback.message:
        await clear_inline_keyboard(callback)
        await _ask_warehouse(callback.message, state, lang)
    await callback.answer()


@router.callback_query(ActSpisaniyaStates.selecting_warehouse, F.data == f"{PREFIX}:back:branch")
async def act_spisaniya_back_to_branch(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    branches = await db.list_bot_branches()
    await state.set_state(ActSpisaniyaStates.selecting_branch)
    if callback.message:
        await clear_inline_keyboard(callback)
        await callback.message.answer(
            t("select_branch", lang),
            reply_markup=branch_keyboard(branches, f"{PREFIX}:branch", lang=lang, back_callback="nav:main_menu"),
        )
    await callback.answer()


@router.callback_query(ActSpisaniyaStates.selecting_warehouse, F.data.startswith(f"{PREFIX}:warehouse:"))
async def act_spisaniya_warehouse(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    catalog: ProductCatalog | None = None,
) -> None:
    lang = await get_user_language(db, callback.from_user)
    data = await state.get_data()
    warehouses = writeoff_warehouses(data.get("branch_slug"))
    index = callback.data.rsplit(":", 1)[-1]
    if not index.isdecimal() or int(index) >= len(warehouses):
        await _use_buttons(callback, lang)
        return

    warehouse = warehouses[int(index)]
    await state.update_data(
        warehouse=warehouse.name,
        warehouse_slug=warehouse.catalog_slug,
        line_items=[],
        photos=[],
        current_product_name=None,
        current_product_meta=None,
        request_date=None,
    )
    if callback.message:
        await clear_inline_keyboard(callback)
        await _ask_product(callback.message, state, catalog, lang)
    await callback.answer()


@router.message(ActSpisaniyaStates.selecting_branch)
@router.message(ActSpisaniyaStates.selecting_warehouse)
async def act_spisaniya_buttons_only(message: Message, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await message.answer(t("use_buttons", lang))


# ---------- products ----------


async def _accept_product(message: Message, state: FSMContext, picked: PickedProduct, lang: str) -> None:
    fields = picked.as_fields()
    product_name = fields.pop("product_name")
    await state.update_data(current_product_name=product_name, current_product_meta=fields)
    await _ask_quantity(message, state, lang)


@router.message(ActSpisaniyaStates.waiting_product_name)
async def act_spisaniya_product_name(
    message: Message,
    state: FSMContext,
    db: Database,
    catalog: ProductCatalog | None = None,
) -> None:
    lang = await get_user_language(db, message.from_user)
    typed = (message.text or "").strip()
    if not typed:
        await _ask_product(message, state, catalog, lang)
        return

    data = await state.get_data()
    picked = await resolve_typed_product(
        message=message,
        state=state,
        catalog=catalog,
        warehouse_slug=data.get("warehouse_slug"),
        prefix=PREFIX,
        lang=lang,
    )
    if picked is None:
        return
    if picked.in_catalog and picked.name != typed:
        await message.answer(picked_product_text(picked.name, picked.unit, lang))
    await _accept_product(message, state, picked, lang)


@router.callback_query(ActSpisaniyaStates.waiting_product_name, F.data.startswith(f"{PREFIX}:prod:"))
async def act_spisaniya_product_pick(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    catalog: ProductCatalog | None = None,
) -> None:
    lang = await get_user_language(db, callback.from_user)
    outcome, picked = await resolve_product_callback(callback=callback, state=state, catalog=catalog, lang=lang)
    if outcome == "invalid":
        await _use_buttons(callback, lang)
        return
    if callback.message:
        await clear_inline_keyboard(callback)
        if picked is None:
            await _ask_product(callback.message, state, catalog, lang)
        else:
            await callback.message.answer(picked_product_text(picked.name, picked.unit, lang))
            await _accept_product(callback.message, state, picked, lang)
    await callback.answer()


@router.message(ActSpisaniyaStates.waiting_quantity)
async def act_spisaniya_quantity(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    data = await state.get_data()
    meta = data.get("current_product_meta") or {}
    unit = meta.get("unit")
    quantity, error = parse_quantity(message.text or "", unit)
    if quantity is not None and not any(char in "123456789" for char in quantity):
        quantity, error = None, "numeric"
    if quantity is None:
        if error == "whole":
            await message.answer(t("quantity_whole_only", lang, unit=unit_label(unit, lang)))
        else:
            await message.answer(t("quantity_numeric_invalid", lang))
        return

    item = {"product_name": data.get("current_product_name"), "quantity": quantity}
    item.update({key: meta[key] for key in LINE_ITEM_FIELDS if meta.get(key) not in (None, "")})
    await state.update_data(
        line_items=[*(data.get("line_items") or []), item],
        current_product_name=None,
        current_product_meta=None,
    )
    await _ask_items(message, state, lang)


@router.callback_query(ActSpisaniyaStates.confirming_items, F.data == f"{PREFIX}:add_more")
async def act_spisaniya_add_more(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    catalog: ProductCatalog | None = None,
) -> None:
    lang = await get_user_language(db, callback.from_user)
    if callback.message:
        await clear_inline_keyboard(callback)
        await _ask_product(callback.message, state, catalog, lang)
    await callback.answer()


@router.callback_query(ActSpisaniyaStates.confirming_items, F.data == f"{PREFIX}:back:quantity")
async def act_spisaniya_back_to_quantity(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    """Take the last product back out and ask its quantity again."""
    lang = await get_user_language(db, callback.from_user)
    data = await state.get_data()
    items = list(data.get("line_items") or [])
    if not items:
        await _use_buttons(callback, lang)
        return
    last = items.pop()
    await state.update_data(
        line_items=items,
        current_product_name=last["product_name"],
        current_product_meta={key: last[key] for key in LINE_ITEM_FIELDS if key in last},
    )
    if callback.message:
        await clear_inline_keyboard(callback)
        await _ask_quantity(callback.message, state, lang)
    await callback.answer()


@router.callback_query(ActSpisaniyaStates.confirming_items, F.data == f"{PREFIX}:items_done")
async def act_spisaniya_items_done(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    await state.update_data(photos=[])
    if callback.message:
        await clear_inline_keyboard(callback)
        await _ask_photos(callback.message, state, lang)
    await callback.answer()


@router.message(ActSpisaniyaStates.confirming_items)
async def act_spisaniya_items_text(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await _ask_items(message, state, lang)


# ---------- photos ----------


@router.message(ActSpisaniyaStates.collecting_photos, F.photo)
async def act_spisaniya_photo(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    data = await state.get_data()
    photos = [*(data.get("photos") or []), serialize_telegram_photo(message.photo[-1])]
    await state.update_data(photos=photos)
    await message.answer(t("arrival_photo_done", lang, count=len(photos)), reply_markup=_photo_keyboard(lang))


@router.message(ActSpisaniyaStates.collecting_photos)
async def act_spisaniya_photo_expected(message: Message, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await message.answer(t("photo_required_error", lang), reply_markup=_photo_keyboard(lang))


@router.callback_query(ActSpisaniyaStates.collecting_photos, F.data == f"{PREFIX}:photos_done")
async def act_spisaniya_photos_done(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    data = await state.get_data()
    if not data.get("photos"):
        await callback.answer(t("upload_photo_or_finish", lang), show_alert=True)
        return
    if callback.message:
        await clear_inline_keyboard(callback)
        await _ask_date(callback.message, state, lang)
    await callback.answer()


@router.callback_query(ActSpisaniyaStates.collecting_photos, F.data == f"{PREFIX}:back:items")
async def act_spisaniya_back_to_items(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    await state.update_data(photos=[])
    if callback.message:
        await clear_inline_keyboard(callback)
        await _ask_items(callback.message, state, lang)
    await callback.answer()


# ---------- date and reason ----------


@router.callback_query(ActSpisaniyaStates.waiting_date, F.data.startswith(f"{PREFIX}:cal:"))
async def act_spisaniya_calendar(callback: CallbackQuery, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    await show_date_calendar(callback, PREFIX, lang)


@router.callback_query(ActSpisaniyaStates.waiting_date, F.data.startswith(f"{PREFIX}:date:"))
async def act_spisaniya_date_button(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    chosen, _ = read_user_date(date_from_callback(callback.data), lang)
    if chosen is None:
        await _use_buttons(callback, lang)
        return
    await state.update_data(request_date=chosen.isoformat())
    if callback.message:
        await remove_inline_keyboard(callback)
        await callback.message.answer(f"📅 {chosen:%d.%m.%Y}")
        await _ask_reason(callback.message, state, lang)
    await callback.answer()


@router.message(ActSpisaniyaStates.waiting_date)
async def act_spisaniya_date(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    chosen, problem = read_user_date(message.text, lang)
    if chosen is None:
        await message.answer(problem, reply_markup=date_keyboard(PREFIX, lang))
        return
    await state.update_data(request_date=chosen.isoformat())
    await _ask_reason(message, state, lang)


@router.callback_query(ActSpisaniyaStates.waiting_reason, F.data == f"{PREFIX}:back:date")
async def act_spisaniya_back_to_date(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    if callback.message:
        await clear_inline_keyboard(callback)
        await _ask_date(callback.message, state, lang)
    await callback.answer()


@router.callback_query(ActSpisaniyaStates.waiting_reason, F.data == f"{PREFIX}:comment_skip")
async def act_spisaniya_reason_skip(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    request_service: RequestService,
) -> None:
    lang = await get_user_language(db, callback.from_user)
    await callback.answer()
    if callback.message:
        await clear_inline_keyboard(callback)
        await _submit(callback.message, callback.from_user, state, request_service, lang, reason=None)


@router.message(ActSpisaniyaStates.waiting_reason)
async def act_spisaniya_reason(
    message: Message,
    state: FSMContext,
    db: Database,
    request_service: RequestService,
) -> None:
    lang = await get_user_language(db, message.from_user)
    reason = (message.text or "").strip()
    if not reason or len(reason) > MAX_REASON_LENGTH:
        await message.answer(t("act_spisaniya_reason_prompt", lang), reply_markup=_reason_keyboard(lang))
        return
    await _submit(message, message.from_user, state, request_service, lang, reason=reason)


async def _submit(
    message: Message,
    from_user,
    state: FSMContext,
    request_service: RequestService,
    lang: str,
    *,
    reason: str | None,
) -> None:
    data = await state.get_data()
    items = data.get("line_items") or []
    if not items or not data.get("photos") or not data.get("request_date"):
        # A second tap while the first one is being saved: nothing left to send.
        return

    # Taken out first, so a double tap cannot save the same act twice.
    await state.clear()
    try:
        request_record = await request_service.finalize_request(
            telegram_user_id=from_user.id,
            telegram_user_name=from_user.full_name or str(from_user.id),
            operation_type=OPERATION_TYPE,
            branch=data["branch"],
            warehouse=data["warehouse"],
            branch_id=data.get("branch_id"),
            warehouse_id=None,
            request_date=date.fromisoformat(data["request_date"]),
            comment=reason,
            product_name=items[0]["product_name"],
            quantity=items[0]["quantity"],
            line_items=items,
            photos=data["photos"],
        )
    except ReportDeliveryError as exc:
        await message.answer(t("request_saved_but_not_sent", lang, request_id=exc.request_id))
        await message.answer(t("start_prompt", lang), reply_markup=start_entry_keyboard(lang))
        return
    except Exception:
        # Not saved: give the draft back so the person can press again.
        await state.update_data(**data)
        await state.set_state(ActSpisaniyaStates.waiting_reason)
        await message.answer(t("safe_error", lang), reply_markup=_reason_keyboard(lang))
        return

    await message.answer(t("request_success", lang, request_id=request_record["id"]))
    await message.answer(t("start_prompt", lang), reply_markup=start_entry_keyboard(lang))

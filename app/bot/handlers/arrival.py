from __future__ import annotations

import re
from typing import Any

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.handlers.common import (
    clear_inline_keyboard,
    remove_inline_keyboard,
    format_numeric_value,
    get_user_language,
    is_valid_numeric_value,
    date_from_callback,
    read_user_date,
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
    picked_product_text,
    product_prompt_keyboard,
    product_search_keyboard,
    resolve_product_callback,
    resolve_typed_product,
)
from app.bot.states import ArrivalStates
from app.bot.supplier_picker import (
    resolve_supplier_callback,
    resolve_typed_supplier,
    supplier_prompt,
)
from app.config import Settings
from app.core.units import parse_quantity, quantity_example, unit_label
from app.db.database import Database
from app.services.product_catalog import ProductCatalog
from app.services.request_service import ReportDeliveryError, RequestService
from app.services.supplier_catalog import SupplierCatalog

router = Router(name="arrival")
router.message.filter(F.chat.type == ChatType.PRIVATE)
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)


def _normalize_arrival_field(value: Any) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


CATALOG_FIELDS = ("product_id", "external_id", "raw_name", "in_catalog", "unit")


def _build_arrival_line_item(
    *,
    product_name: Any,
    quantity: Any,
    unit_price: Any,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    normalized_product = _normalize_arrival_field(product_name)
    normalized_quantity_raw = _normalize_arrival_field(quantity)
    normalized_unit_price_raw = _normalize_arrival_field(unit_price)

    if not normalized_product or not normalized_quantity_raw or not normalized_unit_price_raw:
        raise ValueError("Arrival line item requires product name, quantity, and unit price")

    normalized_quantity = format_numeric_value(normalized_quantity_raw)
    normalized_unit_price = format_numeric_value(normalized_unit_price_raw)

    item: dict[str, Any] = {
        "product_name": normalized_product,
        "quantity": normalized_quantity,
        "unit_price": normalized_unit_price,
    }
    for key in CATALOG_FIELDS:
        value = (meta or {}).get(key)
        if value not in (None, ""):
            item[key] = value
    return item


def _get_arrival_line_items(data: dict[str, Any]) -> list[dict[str, str]]:
    line_items: list[dict[str, str]] = []
    for raw_item in data.get("line_items", []):
        if not isinstance(raw_item, dict):
            continue
        try:
            line_items.append(
                _build_arrival_line_item(
                    product_name=raw_item.get("product_name"),
                    quantity=raw_item.get("quantity"),
                    unit_price=raw_item.get("unit_price"),
                    meta=raw_item,
                )
            )
        except ValueError:
            continue
    return line_items


def _format_arrival_line_item(item: dict[str, str], lang: str = "uz") -> str:
    unit = item.get("unit")
    if unit:
        return f"{item['product_name']}: {item['quantity']} {unit_label(unit, lang)} × {item['unit_price']}"
    return f"{item['product_name']}: {item['quantity']}*{item['unit_price']}"


def _format_arrival_items_for_user(items: list[dict[str, str]], lang: str = "uz") -> str:
    return "\n".join(
        f"{index}. {_format_arrival_line_item(item, lang)}"
        for index, item in enumerate(items, start=1)
    )


def _quantity_prompt(lang: str, unit: str | None) -> str:
    if unit:
        return t("quantity_prompt_unit", lang, unit=unit_label(unit, lang), example=quantity_example(unit))
    return t("quantity_prompt", lang)


def _unit_price_prompt(lang: str, unit: str | None) -> str:
    if unit:
        return t("unit_price_prompt_unit", lang, unit=unit_label(unit, lang))
    return t("unit_price_prompt", lang)


def _current_unit(data: dict[str, Any]) -> str | None:
    meta = data.get("current_product_meta") or {}
    return meta.get("unit") if isinstance(meta, dict) else None


# «12.5*14000», «12.5 x 14000», «12 kg × 14 000». A plain space is not a
# separator: spaces group thousands («140 000»).
_QUANTITY_PRICE_RE = re.compile(r"^\s*(?P<quantity>[^*×xXхХ]+?)\s*[*×xXхХ]\s*(?P<price>[^*×xXхХ]+?)\s*$")


def split_quantity_price(text: str) -> tuple[str, str | None]:
    """Split «qty*price» into (qty, price); plain «qty» gives (qty, None)."""
    match = _QUANTITY_PRICE_RE.fullmatch(text or "")
    if match is None:
        return (text or "").strip(), None
    return match.group("quantity"), match.group("price")


async def _product_prompt_keyboard(lang: str, catalog: ProductCatalog | None, warehouse_slug: str | None):
    return await product_prompt_keyboard(lang=lang, catalog=catalog, warehouse_slug=warehouse_slug, prefix="arrival")


async def _show_arrival_items_prompt(
    *,
    reply: Message,
    state: FSMContext,
    lang: str,
) -> None:
    data = await state.get_data()
    items = _get_arrival_line_items(data)
    if not items:
        await state.set_state(ArrivalStates.waiting_product_name)
        await reply.answer(t("product_name_prompt", lang), reply_markup=product_search_keyboard(lang))
        return

    await reply.answer(
        t("arrival_items_prompt", lang, items=_format_arrival_items_for_user(items, lang)),
        reply_markup=arrival_items_keyboard(lang, back_callback="arrival:back:price"),
    )


async def _submit_arrival(
    *,
    state: FSMContext,
    db: Database,
    request_service: RequestService,
    from_user,
    reply: Message,
) -> None:
    lang = await get_user_language(db, from_user)
    data = await state.get_data()
    line_items = _get_arrival_line_items(data)

    if not line_items:
        await state.set_state(ArrivalStates.waiting_product_name)
        await reply.answer(t("product_name_prompt", lang), reply_markup=product_search_keyboard(lang))
        return

    primary_item = line_items[0]

    try:
        request_record = await request_service.finalize_request(
            telegram_user_id=from_user.id,
            telegram_user_name=from_user.full_name or str(from_user.id),
            operation_type="arrival",
            branch=data["branch"],
            warehouse=data["warehouse"],
            branch_id=data.get("branch_id"),
            warehouse_id=data.get("warehouse_id"),
            supplier_name=data.get("supplier_name"),
            supplier_id=data.get("supplier_id"),
            supplier_code=data.get("supplier_code"),
            supplier_in_catalog=data.get("supplier_in_catalog"),
            request_date=data.get("request_date"),
            comment=data.get("comment"),
            info_text=data.get("info_text"),
            product_name=primary_item["product_name"],
            quantity=primary_item["quantity"],
            line_items=line_items,
            photos=data.get("photos", []),
        )
    except ReportDeliveryError as exc:
        await state.clear()
        await reply.answer(t("request_saved_but_not_sent", lang, request_id=exc.request_id))
        await reply.answer(t("start_prompt", lang), reply_markup=start_entry_keyboard(lang))
        return
    except Exception:
        await reply.answer(t("safe_error", lang))
        return

    await state.clear()
    await reply.answer(t("request_success", lang, request_id=request_record["id"]))
    await reply.answer(t("start_prompt", lang), reply_markup=start_entry_keyboard(lang))


@router.callback_query(ArrivalStates.selecting_branch, F.data.startswith("arrival:branch:"))
async def arrival_select_branch(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    lang = await get_user_language(db, callback.from_user)
    try:
        branch_id = int(callback.data.split(":", 2)[2])
    except ValueError:
        await callback.answer(t("use_buttons", lang), show_alert=True)
        return

    branch = await db.get_branch_by_id(branch_id)
    if branch is None or not branch["is_active"]:
        await callback.answer(t("use_buttons", lang), show_alert=True)
        return

    warehouses = await db.list_active_warehouses()
    if not warehouses:
        if callback.message:
            await callback.message.answer(t("no_active_warehouses", lang))
        await callback.answer()
        return

    await state.update_data(branch_id=branch_id, branch=branch["bot_name"])
    await state.set_state(ArrivalStates.selecting_warehouse)

    if callback.message:
        await clear_inline_keyboard(callback)
        await callback.message.answer(
            t("select_warehouse", lang),
            reply_markup=warehouse_keyboard(warehouses, "arrival:warehouse", lang=lang, back_callback="arrival:back:branch"),
        )
    await callback.answer()


@router.callback_query(ArrivalStates.selecting_warehouse, F.data.startswith("arrival:warehouse:"))
async def arrival_select_warehouse(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
    catalog: ProductCatalog | None = None,
) -> None:
    lang = await get_user_language(db, callback.from_user)
    try:
        warehouse_id = int(callback.data.split(":", 2)[2])
    except ValueError:
        await callback.answer(t("use_buttons", lang), show_alert=True)
        return

    warehouse = await db.get_warehouse_by_id(warehouse_id)
    if warehouse is None or not warehouse["is_active"]:
        await callback.answer(t("use_buttons", lang), show_alert=True)
        return

    await state.update_data(
        warehouse_id=warehouse_id,
        warehouse=warehouse["name"],
        warehouse_slug=warehouse.get("slug"),
        current_product_meta=None,
        photos=[],
        line_items=[],
        current_product_name=None,
        current_quantity=None,
        current_unit_price=None,
        info_text=None,
        comment=None,
        supplier_name=None,
        supplier_id=None,
        supplier_code=None,
        supplier_in_catalog=None,
        request_date=None,
    )
    await state.set_state(ArrivalStates.waiting_product_name)

    if callback.message:
        await clear_inline_keyboard(callback)
        await callback.message.answer(
            t("product_name_prompt", lang),
            reply_markup=await _product_prompt_keyboard(lang, catalog, warehouse.get("slug")),
        )
    await callback.answer()


async def _accept_arrival_product(*, reply: Message, state: FSMContext, lang: str, fields: dict[str, Any]) -> None:
    product_name = fields.pop("product_name")
    await state.update_data(current_product_name=product_name, current_product_meta=fields or None)
    await state.set_state(ArrivalStates.waiting_quantity)
    await reply.answer(_quantity_prompt(lang, fields.get("unit")))


@router.message(ArrivalStates.waiting_product_name, F.text)
async def arrival_product_name(
    message: Message,
    state: FSMContext,
    db: Database,
    catalog: ProductCatalog | None = None,
) -> None:
    lang = await get_user_language(db, message.from_user)
    product_name = message.text.strip()
    if not product_name:
        await message.answer(t("product_name_prompt", lang), reply_markup=product_search_keyboard(lang))
        return

    data = await state.get_data()
    picked = await resolve_typed_product(
        message=message,
        state=state,
        catalog=catalog,
        warehouse_slug=data.get("warehouse_slug"),
        prefix="arrival",
        lang=lang,
    )
    if picked is None:
        return
    if picked.in_catalog and picked.name != product_name:
        # Typed «pomidor», saved as «помидор»: show which iiko product was taken.
        await message.answer(picked_product_text(picked.name, picked.unit, lang))
    await _accept_arrival_product(reply=message, state=state, lang=lang, fields=picked.as_fields())


@router.callback_query(ArrivalStates.waiting_product_name, F.data.startswith("arrival:prod:"))
async def arrival_product_suggestion(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    catalog: ProductCatalog | None = None,
) -> None:
    lang = await get_user_language(db, callback.from_user)
    outcome, picked = await resolve_product_callback(callback=callback, state=state, catalog=catalog, lang=lang)
    if outcome == "invalid":
        await callback.answer(t("use_buttons", lang), show_alert=True)
        return

    if callback.message:
        await clear_inline_keyboard(callback)
        if outcome == "retype":
            await callback.message.answer(t("product_name_prompt", lang), reply_markup=product_search_keyboard(lang))
        elif picked is not None:
            await callback.message.answer(picked_product_text(picked.name, picked.unit, lang))
            await _accept_arrival_product(reply=callback.message, state=state, lang=lang, fields=picked.as_fields())
    await callback.answer()


@router.message(ArrivalStates.waiting_quantity, F.text)
async def arrival_quantity(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    unit = _current_unit(await state.get_data())
    raw_quantity = message.text.strip()
    if not raw_quantity:
        await message.answer(_quantity_prompt(lang, unit))
        return
    quantity_part, price_part = split_quantity_price(raw_quantity)
    quantity, error = parse_quantity(quantity_part, unit)
    if quantity is None:
        if error == "whole":
            await message.answer(t("quantity_whole_only", lang, unit=unit_label(unit, lang)))
        else:
            await message.answer(t("quantity_numeric_invalid", lang))
        return
    if price_part is not None:
        # «12.5*14000»: quantity and price in one message.
        if not is_valid_numeric_value(price_part):
            await message.answer(t("unit_price_numeric_invalid", lang))
            return
        await state.update_data(current_quantity=quantity)
        await _save_arrival_line_item(message=message, state=state, lang=lang, unit_price=price_part)
        return
    await state.update_data(current_quantity=quantity)
    await state.set_state(ArrivalStates.waiting_unit_price)
    await message.answer(_unit_price_prompt(lang, unit))


@router.message(ArrivalStates.waiting_unit_price, F.text)
async def arrival_unit_price(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    unit_price = message.text.strip()
    if not unit_price:
        await message.answer(_unit_price_prompt(lang, _current_unit(await state.get_data())))
        return
    if not is_valid_numeric_value(unit_price):
        await message.answer(t("unit_price_numeric_invalid", lang))
        return
    await _save_arrival_line_item(message=message, state=state, lang=lang, unit_price=unit_price)


async def _save_arrival_line_item(*, message: Message, state: FSMContext, lang: str, unit_price: str) -> None:
    data = await state.get_data()
    try:
        line_item = _build_arrival_line_item(
            product_name=data.get("current_product_name"),
            quantity=data.get("current_quantity"),
            unit_price=unit_price,
            meta=data.get("current_product_meta"),
        )
    except ValueError:
        await state.set_state(ArrivalStates.waiting_product_name)
        await message.answer(t("product_name_prompt", lang), reply_markup=product_search_keyboard(lang))
        return

    line_items = _get_arrival_line_items(data)
    line_items.append(line_item)

    await state.update_data(
        line_items=line_items,
        current_product_name=None,
        current_product_meta=None,
        current_quantity=None,
        current_unit_price=None,
    )
    await state.set_state(ArrivalStates.confirming_items)
    await _show_arrival_items_prompt(reply=message, state=state, lang=lang)


@router.callback_query(ArrivalStates.confirming_items, F.data == "arrival:add_more")
async def arrival_add_more_item(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    catalog: ProductCatalog | None = None,
) -> None:
    lang = await get_user_language(db, callback.from_user)
    await state.update_data(current_product_name=None, current_quantity=None, current_unit_price=None)
    await state.set_state(ArrivalStates.waiting_product_name)
    if callback.message:
        await clear_inline_keyboard(callback)
        data = await state.get_data()
        await callback.message.answer(
            t("product_name_prompt", lang),
            reply_markup=await _product_prompt_keyboard(lang, catalog, data.get("warehouse_slug")),
        )
    await callback.answer()


@router.callback_query(ArrivalStates.confirming_items, F.data == "arrival:items_done")
async def arrival_items_done(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    await state.update_data(photos=[])
    await state.set_state(ArrivalStates.collecting_photos)
    if callback.message:
        await remove_inline_keyboard(callback)
        await callback.message.answer(
            t("arrival_photo_prompt", lang),
            reply_markup=arrival_photo_keyboard(lang, back_callback="arrival:back:items"),
        )
    await callback.answer()


@router.callback_query(ArrivalStates.confirming_items, F.data == "arrival:back:price")
async def arrival_back_to_price(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    data = await state.get_data()
    items = _get_arrival_line_items(data)

    if not items:
        await state.set_state(ArrivalStates.waiting_product_name)
        if callback.message:
            await clear_inline_keyboard(callback)
            await callback.message.answer(t("product_name_prompt", lang), reply_markup=product_search_keyboard(lang))
        await callback.answer()
        return

    last_item = items.pop()
    await state.update_data(
        line_items=items,
        current_product_name=last_item["product_name"],
        current_product_meta={key: last_item[key] for key in CATALOG_FIELDS if key in last_item} or None,
        current_quantity=last_item["quantity"],
        current_unit_price=last_item["unit_price"],
    )
    await state.set_state(ArrivalStates.waiting_unit_price)

    if callback.message:
        await clear_inline_keyboard(callback)
        await callback.message.answer(_unit_price_prompt(lang, last_item.get("unit")))
    await callback.answer()


@router.message(ArrivalStates.collecting_photos, F.photo)
async def arrival_collect_photos(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    data = await state.get_data()
    photos = list(data.get("photos", []))
    photo = message.photo[-1]
    photos.append(serialize_telegram_photo(photo))
    await state.update_data(photos=photos)

    user = await db.get_user_by_telegram_id(message.from_user.id)
    if user:
        await db.log_audit(
            actor_type="telegram_user",
            actor_user_id=user["id"],
            action_type="request_photo_uploaded",
            entity_type="request_draft",
            message="Пользователь загрузил фото накладной в черновик операции.",
            meta={"photos_count": len(photos)},
        )

    await message.answer(
        t("arrival_photo_done", lang, count=len(photos)),
        reply_markup=arrival_photo_keyboard(lang, back_callback="arrival:back:items"),
    )


@router.callback_query(ArrivalStates.collecting_photos, F.data == "arrival:no_photo")
async def arrival_without_invoice_photo(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
) -> None:
    lang = await get_user_language(db, callback.from_user)
    if callback.message:
        await clear_inline_keyboard(callback)
        await callback.message.answer(
            t("photo_required_error", lang),
            reply_markup=arrival_photo_keyboard(lang, back_callback="arrival:back:items"),
        )
    await state.update_data(photos=[])
    await state.set_state(ArrivalStates.collecting_photos)
    await callback.answer(t("photo_required_error", lang), show_alert=True)


async def _ask_supplier(
    *, reply: Message, state: FSMContext, lang: str, supplier_catalog: SupplierCatalog | None
) -> None:
    data = await state.get_data()
    text, keyboard = await supplier_prompt(
        lang=lang,
        catalog=supplier_catalog,
        warehouse_slug=data.get("warehouse_slug"),
        prefix="arrival",
    )
    await reply.answer(text, reply_markup=keyboard)


async def _accept_arrival_supplier(*, reply: Message, state: FSMContext, lang: str, fields: dict[str, Any]) -> None:
    await state.update_data(**fields)
    await state.set_state(ArrivalStates.waiting_date)
    await reply.answer(t("date_prompt", lang), reply_markup=date_keyboard("arrival", lang))


@router.callback_query(ArrivalStates.collecting_photos, F.data == "arrival:photos_done")
async def arrival_photos_done(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    supplier_catalog: SupplierCatalog | None = None,
) -> None:
    lang = await get_user_language(db, callback.from_user)
    data = await state.get_data()
    photos = data.get("photos", [])

    if not photos:
        if callback.message:
            await callback.message.answer(
                t("upload_photo_or_finish", lang),
                reply_markup=arrival_photo_keyboard(lang, back_callback="arrival:back:items"),
            )
        await callback.answer()
        return

    await state.set_state(ArrivalStates.waiting_supplier)
    if callback.message:
        await clear_inline_keyboard(callback)
        await _ask_supplier(reply=callback.message, state=state, lang=lang, supplier_catalog=supplier_catalog)
    await callback.answer()


@router.message(ArrivalStates.manual_input, F.text)
async def arrival_manual_text(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await state.set_state(ArrivalStates.collecting_photos)
    await message.answer(
        t("arrival_photo_prompt", lang),
        reply_markup=arrival_photo_keyboard(lang, back_callback="arrival:back:items"),
    )


@router.message(ArrivalStates.waiting_supplier, F.text)
async def arrival_supplier(
    message: Message,
    state: FSMContext,
    db: Database,
    supplier_catalog: SupplierCatalog | None = None,
) -> None:
    lang = await get_user_language(db, message.from_user)
    supplier_name = message.text.strip()

    if not supplier_name:
        await _ask_supplier(reply=message, state=state, lang=lang, supplier_catalog=supplier_catalog)
        return

    picked = await resolve_typed_supplier(
        message=message, state=state, catalog=supplier_catalog, prefix="arrival", lang=lang
    )
    if picked is None:
        return
    if picked.in_catalog and picked.name != supplier_name:
        await message.answer(t("supplier_picked", lang, name=picked.name))
    await _accept_arrival_supplier(reply=message, state=state, lang=lang, fields=picked.as_fields())


@router.callback_query(ArrivalStates.waiting_supplier, F.data.startswith("arrival:sup:"))
async def arrival_supplier_button(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    supplier_catalog: SupplierCatalog | None = None,
) -> None:
    lang = await get_user_language(db, callback.from_user)
    outcome, picked = await resolve_supplier_callback(callback=callback, state=state, catalog=supplier_catalog)
    if outcome == "invalid":
        await callback.answer(t("use_buttons", lang), show_alert=True)
        return

    if callback.message:
        await clear_inline_keyboard(callback)
        if outcome == "retype":
            await _ask_supplier(reply=callback.message, state=state, lang=lang, supplier_catalog=supplier_catalog)
        elif picked is not None:
            await callback.message.answer(t("supplier_picked", lang, name=picked.name))
            await _accept_arrival_supplier(reply=callback.message, state=state, lang=lang, fields=picked.as_fields())
    await callback.answer()


@router.message(ArrivalStates.waiting_date, F.text)
async def arrival_date(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    parsed_date, problem = read_user_date(message.text, lang)
    if parsed_date is None:
        await message.answer(problem, reply_markup=date_keyboard("arrival", lang))
        return
    await _arrival_date_chosen(parsed_date, state, reply=message, lang=lang)


@router.callback_query(ArrivalStates.waiting_date, F.data.startswith("arrival:date:"))
async def arrival_date_button(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    parsed_date, problem = read_user_date(date_from_callback(callback.data), lang)
    if callback.message:
        await remove_inline_keyboard(callback)
        if parsed_date is None:
            await callback.message.answer(problem, reply_markup=date_keyboard("arrival", lang))
        else:
            await callback.message.answer(f"📅 {parsed_date:%d.%m.%Y}")
            await _arrival_date_chosen(parsed_date, state, reply=callback.message, lang=lang)
    await callback.answer()


@router.callback_query(ArrivalStates.waiting_date, F.data.startswith("arrival:cal:"))
async def arrival_date_calendar(callback: CallbackQuery, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    await show_date_calendar(callback, "arrival", lang)


async def _arrival_date_chosen(parsed_date, state: FSMContext, *, reply: Message, lang: str) -> None:
    await state.update_data(request_date=parsed_date)
    await state.set_state(ArrivalStates.waiting_comment)
    await reply.answer(
        t("arrival_comment_prompt", lang),
        reply_markup=optional_comment_keyboard("arrival", lang, back_callback="arrival:back:date"),
    )


@router.callback_query(ArrivalStates.waiting_comment, F.data == "arrival:comment_skip")
async def arrival_comment_skip(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    request_service: RequestService,
) -> None:
    await state.update_data(comment=None)
    if callback.message:
        await clear_inline_keyboard(callback)
        await _submit_arrival(
            state=state,
            db=db,
            request_service=request_service,
            from_user=callback.from_user,
            reply=callback.message,
        )
    await callback.answer()


@router.message(ArrivalStates.waiting_comment, F.text)
async def arrival_comment(
    message: Message,
    state: FSMContext,
    db: Database,
    request_service: RequestService,
) -> None:
    await state.update_data(comment=message.text.strip() or None)
    await _submit_arrival(
        state=state,
        db=db,
        request_service=request_service,
        from_user=message.from_user,
        reply=message,
    )


@router.message(ArrivalStates.selecting_branch)
@router.message(ArrivalStates.selecting_warehouse)
async def arrival_buttons_only(message: Message, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await message.answer(t("use_buttons", lang))


@router.message(ArrivalStates.waiting_product_name)
async def arrival_product_name_required(message: Message, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await message.answer(t("product_name_prompt", lang), reply_markup=product_search_keyboard(lang))


@router.message(ArrivalStates.waiting_quantity)
async def arrival_quantity_required(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await message.answer(_quantity_prompt(lang, _current_unit(await state.get_data())))


@router.message(ArrivalStates.waiting_unit_price)
async def arrival_unit_price_required(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await message.answer(_unit_price_prompt(lang, _current_unit(await state.get_data())))


@router.message(ArrivalStates.confirming_items)
async def arrival_confirming_items_buttons_only(message: Message, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await message.answer(t("use_buttons", lang))


@router.message(ArrivalStates.collecting_photos)
async def arrival_photo_only(message: Message, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await message.answer(t("upload_photo_or_finish", lang))


@router.message(ArrivalStates.manual_input)
async def arrival_manual_text_required(message: Message, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await state.set_state(ArrivalStates.collecting_photos)
    await message.answer(
        t("arrival_photo_prompt", lang),
        reply_markup=arrival_photo_keyboard(lang, back_callback="arrival:back:items"),
    )


@router.message(ArrivalStates.waiting_supplier)
async def arrival_supplier_text_required(
    message: Message,
    state: FSMContext,
    db: Database,
    supplier_catalog: SupplierCatalog | None = None,
) -> None:
    lang = await get_user_language(db, message.from_user)
    await _ask_supplier(reply=message, state=state, lang=lang, supplier_catalog=supplier_catalog)


@router.message(ArrivalStates.waiting_date)
async def arrival_date_text_required(message: Message, db: Database) -> None:
    lang = await get_user_language(db, message.from_user)
    await message.answer(t("date_prompt", lang), reply_markup=date_keyboard("arrival", lang))


@router.callback_query(ArrivalStates.selecting_warehouse, F.data == "arrival:back:branch")
async def arrival_back_to_branch(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    branches = await db.list_bot_branches()
    await state.update_data(branch_id=None, branch=None, warehouse_id=None, warehouse=None)
    await state.set_state(ArrivalStates.selecting_branch)
    if callback.message:
        await clear_inline_keyboard(callback)
        await callback.message.answer(
            t("select_branch", lang),
            reply_markup=branch_keyboard(branches, "arrival:branch", lang=lang, back_callback="nav:main_menu"),
        )
    await callback.answer()


@router.callback_query(ArrivalStates.collecting_photos, F.data == "arrival:back:items")
async def arrival_back_to_items(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    await state.update_data(photos=[])
    await state.set_state(ArrivalStates.confirming_items)
    if callback.message:
        await clear_inline_keyboard(callback)
        await _show_arrival_items_prompt(reply=callback.message, state=state, lang=lang)
    await callback.answer()


@router.callback_query(ArrivalStates.waiting_comment, F.data == "arrival:back:date")
async def arrival_back_to_date(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    lang = await get_user_language(db, callback.from_user)
    await state.set_state(ArrivalStates.waiting_date)
    if callback.message:
        await clear_inline_keyboard(callback)
        await callback.message.answer(t("date_prompt", lang), reply_markup=date_keyboard("arrival", lang))
    await callback.answer()

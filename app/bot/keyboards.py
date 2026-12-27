from __future__ import annotations

from datetime import date, timedelta

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot.i18n import t
from app.core.dates import MAX_AGE_DAYS, quick_dates, tashkent_today


def language_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="O'zbek (Default)", callback_data="lang:uz")
    builder.button(text="Русский", callback_data="lang:ru")
    builder.button(text="English", callback_data="lang:en")
    builder.adjust(1)
    return builder.as_markup()


def main_menu_keyboard(lang: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=t("arrival", lang), callback_data="menu:arrival")
    builder.button(text=t("act_razbora", lang), callback_data="menu:act_razbora")
    builder.button(text=t("act_spisaniya", lang), callback_data="menu:act_spisaniya")
    builder.button(text=t("change_language", lang), callback_data="menu:language")
    builder.adjust(1)
    return builder.as_markup()


def start_entry_keyboard(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t("start_button", lang))]],
        resize_keyboard=True,
        one_time_keyboard=True,
        is_persistent=False,
    )


def branch_keyboard(
    branches: list[dict],
    callback_prefix: str,
    *,
    lang: str = "uz",
    back_callback: str | None = None,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for branch in branches:
        builder.button(text=branch["bot_name"], callback_data=f"{callback_prefix}:{branch['id']}")
    if back_callback:
        builder.button(text=t("back", lang), callback_data=back_callback)
    builder.adjust(1)
    return builder.as_markup()


def warehouse_keyboard(
    warehouses: list[dict],
    callback_prefix: str,
    *,
    lang: str = "uz",
    back_callback: str | None = None,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for warehouse in warehouses:
        builder.button(text=warehouse["name"], callback_data=f"{callback_prefix}:{warehouse['id']}")
    if back_callback:
        builder.button(text=t("back", lang), callback_data=back_callback)
    builder.adjust(1)
    return builder.as_markup()


def arrival_photo_keyboard(
    lang: str, *, back_callback: str | None = None, prefix: str = "arrival"
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=t("finish_upload", lang), callback_data=f"{prefix}:photos_done", style="success")
    if back_callback:
        builder.button(text=t("back", lang), callback_data=back_callback)
    builder.adjust(1)
    return builder.as_markup()


def arrival_items_keyboard(
    lang: str, *, back_callback: str | None = None, prefix: str = "arrival"
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=t("arrival_add_more", lang), callback_data=f"{prefix}:add_more")
    builder.button(text=t("arrival_continue", lang), callback_data=f"{prefix}:items_done", style="success")
    if back_callback:
        builder.button(text=t("back", lang), callback_data=back_callback)
    builder.adjust(2, 1)
    return builder.as_markup()


def act_razbora_items_keyboard(
    lang: str,
    *,
    has_items: bool = False,
    back_callback: str | None = None,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    add_label = "act_razbora_add_more" if has_items else "act_razbora_add_nomenclature"
    builder.button(text=t(add_label, lang), callback_data="act_razbora:add_more")
    builder.button(text=t("act_razbora_finish", lang), callback_data="act_razbora:items_done", style="success")
    if back_callback:
        builder.button(text=t("back", lang), callback_data=back_callback)
    builder.adjust(2, 1)
    return builder.as_markup()


def optional_comment_keyboard(prefix: str, lang: str, *, back_callback: str | None = None) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=t("skip_optional", lang), callback_data=f"{prefix}:comment_skip")
    if back_callback:
        builder.button(text=t("back", lang), callback_data=back_callback)
    builder.adjust(1)
    return builder.as_markup()


def cancel_keyboard(lang: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=t("cancel", lang), callback_data="action:cancel", style="danger")
    return builder.as_markup()


def menu_keyboard(lang: str) -> InlineKeyboardMarkup:
    return main_menu_keyboard(lang)


def contact_request_keyboard(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t("share_phone", lang), request_contact=True)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def remove_reply_keyboard() -> ReplyKeyboardRemove:
    return ReplyKeyboardRemove()


DATE_BUTTON_LABELS = ("date_today", "date_yesterday", "date_day_before")


def date_keyboard(prefix: str, lang: str, *, today: date | None = None) -> InlineKeyboardMarkup:
    """Today / yesterday / day before, each with its dd.mm; callback is <prefix>:date:<ISO>."""
    buttons = []
    for label, day in zip(DATE_BUTTON_LABELS, quick_dates(today)):
        buttons.append(
            InlineKeyboardButton(
                text=f"{t(label, lang)} {day:%d.%m}",
                callback_data=f"{prefix}:date:{day.isoformat()}",
                style="success" if label == "date_today" else None,
            )
        )
    calendar_row = [
        InlineKeyboardButton(text=t("date_calendar", lang), callback_data=f"{prefix}:cal:{(today or tashkent_today()):%Y-%m}")
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons, calendar_row])


def _month_start(day: date) -> date:
    return day.replace(day=1)


def _shift_month(month: date, step: int) -> date:
    index = month.year * 12 + month.month - 1 + step
    return date(index // 12, index % 12 + 1, 1)


def calendar_keyboard(prefix: str, lang: str, month: date, *, today: date | None = None) -> InlineKeyboardMarkup:
    """A month grid. Only days the bot accepts (last MAX_AGE_DAYS days up to today) can be tapped."""
    import calendar as _calendar

    today = today or tashkent_today()
    earliest = today - timedelta(days=MAX_AGE_DAYS)
    month = _month_start(month)
    if month > _month_start(today):
        month = _month_start(today)
    if month < _month_start(earliest):
        month = _month_start(earliest)
    noop = f"{prefix}:cal:noop"
    months = t("date_months", lang).split(",")

    previous, following = _shift_month(month, -1), _shift_month(month, 1)
    blank = InlineKeyboardButton(text=" ", callback_data=noop)
    rows = [
        [
            InlineKeyboardButton(text="◀️", callback_data=f"{prefix}:cal:{previous:%Y-%m}")
            if previous >= _month_start(earliest)
            else blank,
            InlineKeyboardButton(text=f"{months[month.month - 1]} {month.year}", callback_data=noop),
            InlineKeyboardButton(text="▶️", callback_data=f"{prefix}:cal:{following:%Y-%m}")
            if following <= _month_start(today)
            else blank,
        ]
    ]
    rows.append([InlineKeyboardButton(text=name, callback_data=noop) for name in t("date_weekdays", lang).split(",")])
    for week in _calendar.Calendar(firstweekday=0).monthdatescalendar(month.year, month.month):
        row = []
        for day in week:
            if day.month != month.month:
                row.append(InlineKeyboardButton(text=" ", callback_data=noop))
            elif earliest <= day <= today:
                row.append(
                    InlineKeyboardButton(
                        text=f"•{day.day}•" if day == today else str(day.day),
                        callback_data=f"{prefix}:date:{day.isoformat()}",
                        style="success" if day == today else None,
                    )
                )
            else:
                row.append(InlineKeyboardButton(text="·", callback_data=noop))
        rows.append(row)

    rows.append([InlineKeyboardButton(text=t("back", lang), callback_data=f"{prefix}:cal:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from aiogram.types import CallbackQuery, User

from app.bot.i18n import SUPPORTED_LANGUAGES
from app.core.numeric import format_numeric_value, is_valid_numeric_value
from app.db.database import Database


async def ensure_user(db: Database, tg_user: User) -> dict:
    name = tg_user.full_name or tg_user.username or str(tg_user.id)
    return await db.upsert_user(
        tg_user.id,
        name,
        first_name=tg_user.first_name,
        last_name=tg_user.last_name,
        username=tg_user.username,
    )


async def get_user_language(db: Database, tg_user: User, fallback: str = "uz") -> str:
    user = await ensure_user(db, tg_user)
    lang = user.get("language")
    if isinstance(lang, str) and lang in SUPPORTED_LANGUAGES:
        return lang
    return fallback


def parse_iso_date(value: str) -> date | None:
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def read_user_date(text: str | None, lang: str, *, today: date | None = None) -> tuple[date | None, str | None]:
    """(date, None) when the typed date is usable, else (None, message explaining why)."""
    from app.bot.i18n import t
    from app.core.dates import FUTURE, TOO_OLD, parse_user_date, tashkent_today

    today = today or tashkent_today()
    result = parse_user_date(text, today)
    if result.value is not None:
        return result.value, None
    if result.error == FUTURE:
        reason = t("date_future", lang)
    elif result.error == TOO_OLD:
        reason = t("date_too_old", lang, today=f"{today:%d.%m.%Y}")
    else:
        reason = t("date_invalid", lang)
    return None, f"{reason}\n\n{t('date_prompt', lang)}"


def date_from_callback(data: str | None) -> str | None:
    """The ISO date at the end of a '<prefix>:date:<ISO>' button."""
    if not data or ":date:" not in data:
        return None
    return data.rsplit(":", 1)[-1]


async def show_date_calendar(callback: CallbackQuery, prefix: str, lang: str) -> None:
    """Handle '<prefix>:cal:<YYYY-MM|back|noop>': flip the date keyboard in place."""
    from app.bot.keyboards import calendar_keyboard, date_keyboard

    target = (callback.data or "").rsplit(":", 1)[-1]
    if target == "noop" or callback.message is None:
        await callback.answer()
        return
    if target == "back":
        markup = date_keyboard(prefix, lang)
    else:
        try:
            month = datetime.strptime(target, "%Y-%m").date()
        except ValueError:
            await callback.answer()
            return
        markup = calendar_keyboard(prefix, lang, month)
    try:
        await callback.message.edit_reply_markup(reply_markup=markup)
    except Exception:
        pass
    await callback.answer()


async def clear_inline_keyboard(callback: CallbackQuery) -> None:
    if callback.message is None:
        return

    try:
        await callback.message.delete()
    except Exception:
        return


async def remove_inline_keyboard(callback: CallbackQuery) -> None:
    """Keep the message (e.g. the items list) and only drop its buttons."""
    if callback.message is None:
        return

    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        return


def serialize_telegram_photo(photo: Any) -> dict[str, Any]:
    return {
        "telegram_file_id": photo.file_id,
        "telegram_file_unique_id": photo.file_unique_id,
        "width": photo.width,
        "height": photo.height,
        "file_size": photo.file_size,
    }

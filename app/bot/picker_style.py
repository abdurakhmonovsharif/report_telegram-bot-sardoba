"""Whether product and supplier pickers show icons.

Off by default: buttons and inline search results show only the plain name,
with no emoji before it and no thumbnail picture. ``PICKER_SHOW_ICONS=true``
brings the icons back (the icon code in app/core/product_icons.py is kept).
Set once at startup from the settings.
"""

from __future__ import annotations

SUPPLIER_EMOJI = "🚚"

_show_icons = False


def configure(show_icons: bool) -> None:
    global _show_icons
    _show_icons = bool(show_icons)


def show_icons() -> bool:
    return _show_icons


def with_icon(emoji: str, text: str) -> str:
    """``"<emoji> <text>"`` when icons are on, else the text alone."""
    return f"{emoji} {text}" if _show_icons and emoji else text

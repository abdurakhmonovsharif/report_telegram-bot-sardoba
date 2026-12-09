"""Units of measure from the iiko nomenclature (шт, кг, л, порц).

The unit decides how a quantity is typed: pieces and portions are whole
numbers, kilograms and litres may have a fraction (12.5 kg).
"""

from __future__ import annotations

import re

from app.core.numeric import format_numeric_value, is_valid_numeric_value

PIECE = "piece"
KG = "kg"
LITRE = "litre"
PORTION = "portion"

_UNIT_KINDS = {
    "шт": PIECE,
    "шт.": PIECE,
    "dona": PIECE,
    "pcs": PIECE,
    "кг": KG,
    "kg": KG,
    "л": LITRE,
    "l": LITRE,
    "литр": LITRE,
    "порц": PORTION,
    "порц.": PORTION,
    "порция": PORTION,
}

_LABELS = {
    PIECE: {"uz": "dona", "ru": "шт", "en": "pcs"},
    KG: {"uz": "kg", "ru": "кг", "en": "kg"},
    LITRE: {"uz": "litr", "ru": "л", "en": "l"},
    PORTION: {"uz": "porsiya", "ru": "порц", "en": "portion"},
}

_EXAMPLES = {PIECE: "10", PORTION: "10", KG: "12.5", LITRE: "1.5"}

WHOLE_NUMBER_KINDS = {PIECE, PORTION}

# Unit words people add after the number: "12 kg", "5шт", "3 dona", "1,5 литр".
_TRAILING_UNIT_RE = re.compile(
    r"\s*(?:kg|кг|килограмм?|kilo|dona|ta|шт\.?|штук[аи]?|pcs|l|л|литр[аов]*|litr|porsiya|порц\.?|порци[яий])\s*$",
    re.IGNORECASE,
)
_SINGLE_COMMA_DECIMAL_RE = re.compile(r"^\d+,\d+$")


def unit_kind(unit: str | None) -> str | None:
    if not unit:
        return None
    return _UNIT_KINDS.get(unit.strip().lower())


def unit_label(unit: str | None, lang: str) -> str:
    kind = unit_kind(unit)
    if kind is None:
        return (unit or "").strip()
    labels = _LABELS[kind]
    return labels.get(lang) or labels["uz"]


def quantity_example(unit: str | None) -> str:
    return _EXAMPLES.get(unit_kind(unit) or "", "7.5")


def parse_quantity(text: str, unit: str | None) -> tuple[str | None, str | None]:
    """Return (formatted quantity, None) or (None, error kind).

    Error kinds: "numeric" (not a number) and "whole" (a fraction for pieces).
    """
    value = _TRAILING_UNIT_RE.sub("", (text or "").strip())
    if _SINGLE_COMMA_DECIMAL_RE.fullmatch(value):
        value = value.replace(",", ".")
    if not value or not is_valid_numeric_value(value):
        return None, "numeric"
    formatted = format_numeric_value(value)
    if unit_kind(unit) in WHOLE_NUMBER_KINDS and "." in value:
        fraction = value.split(".", 1)[1]
        if fraction.strip("0"):
            return None, "whole"
        formatted = format_numeric_value(value.split(".", 1)[0])
    return formatted, None

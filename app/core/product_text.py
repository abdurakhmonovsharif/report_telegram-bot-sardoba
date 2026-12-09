"""Text helpers for matching product names typed by people against the catalog.

People type the same product in many ways: Cyrillic or Latin, with emoji, with
typos, with the volume written as "0.5l", "05", "(0.5)" or "500 мл". These
helpers turn a name into a comparable key and pull the volume out of it.
"""

from __future__ import annotations

import re
import unicodedata

_CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "қ": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ў": "o",
    "ф": "f", "х": "h", "ҳ": "h", "ц": "s", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "",
    "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}

# Latin spellings that sound the same as the Cyrillic ones above.
_LATIN_FOLDS = (
    ("w", "sh"),   # Wirboz -> shirboz (Ширбоз)
    ("q", "k"),    # Qaymoq -> kaymok (Каймок)
    ("x", "h"),    # Xorazm -> horazm (Хоразм)
    ("c", "k"),    # cola -> kola (Кола)
    ("ph", "f"),
)

_APOSTROPHES = "'`ʻʼ‘’\""

# "0.5", "0,5", "1.5"
_DECIMAL_RE = re.compile(r"(?<![\d.])(\d+)[.,](\d+)(?![\d.])")
# "500 мл", "250ml"
_ML_RE = re.compile(r"(?<![\d.])(\d{2,4})\s*(?:ml|мл)\b")
# "1 l", "1л", "1 литр"
_LITRE_RE = re.compile(r"(?<![\d.])(\d{1,2})\s*(?:l|л|lt|лт|lit|литр|litr)\b")
# "05", "07", "025" written without the dot, alone or in brackets
_SHORT_RE = re.compile(r"(?<![\d.])0(\d{1,2})(?![\d.])")

_KNOWN_VOLUMES = {0.2, 0.25, 0.33, 0.45, 0.5, 0.7, 0.75, 1.0, 1.5, 2.0, 5.0}


def _strip_marks(text: str) -> str:
    """Drop emoji, combining accents (у́ -> у) and other symbols."""
    decomposed = unicodedata.normalize("NFKD", text)
    kept = []
    for char in decomposed:
        category = unicodedata.category(char)
        if category.startswith("M"):
            continue
        if category.startswith(("L", "N")) or char in " .,%/()+-×" + _APOSTROPHES:
            kept.append(char)
        else:
            kept.append(" ")
    return unicodedata.normalize("NFC", "".join(kept))


def clean_display_name(text: str) -> str:
    """A name fit to show and store: no emoji, single spaces."""
    decomposed = unicodedata.normalize("NFKC", text or "")
    kept = [
        char if not unicodedata.category(char).startswith("S") else " "
        for char in decomposed
        if unicodedata.category(char) not in {"Cf", "Mn"} or char == "́"
    ]
    return re.sub(r"\s+", " ", "".join(kept).replace("́", "")).strip()


def transliterate(text: str) -> str:
    return "".join(_CYR_TO_LAT.get(char, char) for char in text)


def extract_volume(text: str) -> float | None:
    """Return the volume in litres written in a name, or None.

    "Cola 1.5 l" -> 1.5, "чорток(05)" -> 0.5, "Sprite 250 ml" -> 0.25,
    "Tanbur 5-0.7" -> 0.7. Plain counts such as "12 шт" are not volumes.
    """
    lowered = (text or "").lower().replace("(", " ( ").replace(")", " ) ")

    match = _ML_RE.search(lowered)
    if match:
        return round(int(match.group(1)) / 1000, 3)

    decimals = [float(f"{whole}.{fraction}") for whole, fraction in _DECIMAL_RE.findall(lowered)]
    decimals = [value for value in decimals if value in _KNOWN_VOLUMES or value < 3]
    if decimals:
        return decimals[-1]

    match = _LITRE_RE.search(lowered)
    if match:
        return float(match.group(1))

    for short in _SHORT_RE.findall(lowered):
        value = float(f"0.{short}")
        if value in _KNOWN_VOLUMES:
            return value
    return None


def normalize_product_name(text: str) -> str:
    """Comparable key for a product name.

    Lower case, no emoji or accents, Cyrillic turned into Latin and similar
    sounding Latin letters folded together, numbers kept.
    """
    value = _strip_marks((text or "").lower()).replace("ё", "е")
    for char in _APOSTROPHES:
        value = value.replace(char, "")
    value = transliterate(value)
    for source, target in _LATIN_FOLDS:
        value = value.replace(source, target)
    value = value.replace(",", ".")
    value = re.sub(r"[()/+\-×%]", " ", value)
    value = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", value)
    # Double letters are the most common typo ("Черрри", "Руккула", "Филле").
    value = re.sub(r"([a-z])\1+", r"\1", value)
    return re.sub(r"\s+", " ", value).strip()


def strip_volume(normalized: str) -> str:
    """The normalized name without volume tokens, for fuzzy comparison."""
    value = re.sub(r"\b\d+(?:\.\d+)?\s*(?:ml|l|lt|lit|litr)\b", " ", normalized)
    value = re.sub(r"\b0?\.\d+\b|\b\d+\.\d+\b|\b0\d{1,2}\b", " ", value)
    return re.sub(r"\s+", " ", value).strip()

"""Hand-drawn flat pictures for the product types of ``app.core.product_icons``.

Every picture is plain SVG markup written here (no outside art, no brand logos):
a 256×256 canvas with a rounded soft-coloured background and a simple drawing
of the product. ``svg(name)`` returns the full document; ``ART`` maps each
picture type to its background colour and drawing.
"""

from __future__ import annotations

SIZE = 256
SHADOW = '<ellipse cx="128" cy="226" rx="72" ry="9" fill="#1f2937" opacity=".10"/>'

# Soft backgrounds per family of products.
BG_BAR = "#ede9fe"
BG_DRINK = "#e0f2fe"
BG_VEG = "#dcfce7"
BG_FRUIT = "#fef3c7"
BG_MEAT = "#ffe4e6"
BG_DAIRY = "#e0f2fe"
BG_GRAIN = "#fef9c3"
BG_SWEET = "#fce7f3"
BG_SPICE = "#ffedd5"
BG_HOUSE = "#f1f5f9"


def _shine(x: float, y: float, h: float, w: float = 9) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{w / 2}" fill="#fff" opacity=".35"/>'


def _bottle(glass: str, label: str, cap: str, *, liquid: str | None = None, mark: str = "") -> str:
    """A round bottle with a long neck (vodka, beer, oil, sauce)."""
    body = "M114 44 H142 V92 C142 108 170 112 170 136 V210 Q170 224 156 224 H100 Q86 224 86 210 V136 C86 112 114 108 114 92 Z"
    parts = [f'<path d="{body}" fill="{glass}"/>']
    if liquid:
        parts.append(f'<path d="M86 150 H170 V210 Q170 224 156 224 H100 Q86 224 86 210 Z" fill="{liquid}" opacity=".85"/>')
    parts += [
        f'<rect x="110" y="30" width="36" height="22" rx="5" fill="{cap}"/>',
        f'<rect x="86" y="146" width="84" height="50" fill="{label}"/>',
        mark,
        _shine(96, 128, 82),
    ]
    return "".join(parts)


def _wine_bottle(glass: str, label: str, foil: str) -> str:
    body = "M116 30 H140 V96 C140 112 164 116 164 138 V212 Q164 224 152 224 H104 Q92 224 92 212 V138 C92 116 116 112 116 96 Z"
    return (
        f'<path d="{body}" fill="{glass}"/>'
        f'<rect x="114" y="26" width="28" height="40" rx="5" fill="{foil}"/>'
        f'<rect x="92" y="150" width="72" height="48" rx="3" fill="{label}"/>'
        f'<rect x="104" y="166" width="48" height="5" rx="2.5" fill="#1f2937" opacity=".35"/>'
        f'<rect x="110" y="178" width="36" height="4" rx="2" fill="#1f2937" opacity=".25"/>'
        + _shine(100, 132, 74, 8)
    )


def _wine_glass(wine: str) -> str:
    return (
        '<path d="M84 40 H172 C176 98 160 132 128 136 C96 132 80 98 84 40 Z" fill="#f8fafc" stroke="#cbd5e1" stroke-width="4"/>'
        f'<path d="M87 76 H169 C166 112 152 128 128 130 C104 128 90 112 87 76 Z" fill="{wine}"/>'
        '<rect x="123" y="134" width="10" height="68" fill="#cbd5e1"/>'
        '<ellipse cx="128" cy="210" rx="42" ry="10" fill="#cbd5e1"/>'
        + _shine(98, 50, 40, 7)
    )


def _can(body: str, band: str, *, tall: bool = False, mark: str = "") -> str:
    top, width = (40, 64) if tall else (70, 84)
    x = 128 - width / 2
    return (
        f'<rect x="{x}" y="{top}" width="{width}" height="{222 - top}" rx="14" fill="{body}"/>'
        f'<rect x="{x + 4}" y="{top - 8}" width="{width - 8}" height="16" rx="7" fill="#cbd5e1"/>'
        f'<rect x="{x + 4}" y="208" width="{width - 8}" height="14" rx="6" fill="#94a3b8"/>'
        f'<rect x="{x}" y="{top + 44}" width="{width}" height="{(222 - top) // 3}" fill="{band}"/>'
        + mark
        + _shine(x + 10, top + 14, 150 - top / 2, 8)
    )


def _jar(glass: str, lid: str, fill: str, mark: str = "") -> str:
    return (
        f'<rect x="80" y="84" width="96" height="138" rx="20" fill="{glass}"/>'
        f'<rect x="84" y="108" width="88" height="110" rx="16" fill="{fill}"/>'
        f'<rect x="76" y="62" width="104" height="30" rx="8" fill="{lid}"/>'
        + mark
        + _shine(92, 116, 80)
    )


def _sack(cloth: str, band: str, mark: str = "") -> str:
    return (
        f'<path d="M84 64 Q128 50 172 64 L182 206 Q128 232 74 206 Z" fill="{cloth}"/>'
        f'<path d="M90 64 Q128 40 166 64 Q128 76 90 64 Z" fill="{band}"/>'
        f'<path d="M104 54 Q128 30 152 54" stroke="{band}" stroke-width="8" fill="none" stroke-linecap="round"/>'
        + mark
    )


def _leaf(x: float, y: float, rotate: float, color: str = "#22c55e", scale: float = 1.0) -> str:
    return (
        f'<path transform="translate({x} {y}) rotate({rotate}) scale({scale})" '
        f'd="M0 0 C10 -18 34 -22 46 -10 C34 6 12 10 0 0 Z" fill="{color}"/>'
    )


def _bowl(food: str, bowl: str = "#f8fafc", rim: str = "#94a3b8", top: str = "") -> str:
    return (
        f'<path d="M58 132 C70 132 186 132 198 132 C196 102 60 102 58 132 Z" fill="{food}"/>'
        + top
        + f'<path d="M50 128 H206 C204 182 172 206 128 206 C84 206 52 182 50 128 Z" fill="{bowl}"/>'
        f'<path d="M50 128 H206" stroke="{rim}" stroke-width="6" stroke-linecap="round"/>'
        f'<path d="M66 150 C78 180 98 192 128 194" stroke="{rim}" stroke-width="4" fill="none" opacity=".4"/>'
    )


_DOTS = "".join(
    f'<circle cx="{x}" cy="{y}" r="3" fill="#fef3c7"/>'
    for x, y in ((96, 120), (118, 104), (142, 116), (160, 98), (110, 128), (134, 126), (168, 120), (86, 110))
)

ART: dict[str, tuple[str, str]] = {
    # ── bar: spirits ─────────────────────────────────────────────────────────
    "vodka": (BG_BAR, _bottle(
        "#e0f2fe", "#1d4ed8", "#b91c1c",
        mark='<rect x="100" y="162" width="56" height="6" rx="3" fill="#fff"/><rect x="108" y="176" width="40" height="5" rx="2.5" fill="#bfdbfe"/>',
    )),
    "whisky": (BG_BAR,
        '<rect x="80" y="96" width="96" height="128" rx="14" fill="#b45309"/>'
        '<rect x="80" y="96" width="96" height="30" rx="14" fill="#d97706"/>'
        '<rect x="112" y="56" width="32" height="44" rx="4" fill="#d97706"/>'
        '<rect x="108" y="40" width="40" height="22" rx="5" fill="#1f2937"/>'
        '<path d="M80 150 L176 150 L176 196 L80 196 Z" fill="#111827"/>'
        '<rect x="96" y="164" width="64" height="6" rx="3" fill="#fbbf24"/>'
        '<rect x="104" y="178" width="48" height="5" rx="2.5" fill="#fde68a" opacity=".7"/>'
        + _shine(90, 108, 100)),
    "cognac": (BG_BAR,
        '<path d="M116 40 H140 V92 C176 104 188 134 186 166 C184 204 160 224 128 224 C96 224 72 204 70 166 C68 134 80 104 116 92 Z" fill="#92400e"/>'
        '<path d="M74 160 C80 196 100 216 128 216 C156 216 176 196 182 160 Z" fill="#b45309"/>'
        '<rect x="112" y="28" width="32" height="24" rx="6" fill="#facc15"/>'
        '<ellipse cx="128" cy="164" rx="34" ry="24" fill="#fef3c7"/>'
        '<rect x="108" y="158" width="40" height="5" rx="2.5" fill="#92400e"/><rect x="114" y="168" width="28" height="4" rx="2" fill="#92400e" opacity=".6"/>'
        + _shine(92, 118, 60)),
    "liqueur": (BG_BAR,
        '<path d="M118 48 H138 V96 L170 120 V212 Q170 224 158 224 H98 Q86 224 86 212 V120 L118 96 Z" fill="#7c2d12"/>'
        '<rect x="114" y="34" width="28" height="20" rx="5" fill="#fbbf24"/>'
        '<path d="M86 140 H170 V196 H86 Z" fill="#fde68a"/>'
        '<circle cx="128" cy="168" r="16" fill="#16a34a"/><circle cx="122" cy="164" r="5" fill="#bbf7d0"/>'
        + _shine(96, 126, 82)),
    "champagne": (BG_BAR,
        _wine_bottle("#14532d", "#fef3c7", "#eab308")
        + '<circle cx="158" cy="44" r="5" fill="#fde68a"/><circle cx="172" cy="30" r="4" fill="#fde68a"/><circle cx="168" cy="56" r="3" fill="#fde68a"/>'),
    "wine_red": (BG_BAR, _wine_glass("#9f1239")),
    "wine_white": (BG_BAR, _wine_glass("#fde68a")),
    "beer_bottle": (BG_BAR, _bottle(
        "#92400e", "#fef3c7", "#ca8a04", liquid="#78350f",
        mark='<ellipse cx="128" cy="171" rx="24" ry="14" fill="#dc2626"/><rect x="114" y="168" width="28" height="5" rx="2.5" fill="#fff"/>',
    )),
    "beer_draft": (BG_BAR,
        '<rect x="74" y="72" width="92" height="148" rx="14" fill="#f59e0b"/>'
        '<path d="M166 102 H184 Q200 102 200 118 V164 Q200 180 184 180 H166" stroke="#fde68a" stroke-width="14" fill="none"/>'
        '<path d="M70 82 Q70 50 96 56 Q108 38 128 48 Q148 38 160 56 Q176 54 172 84 Q120 92 70 82 Z" fill="#fff"/>'
        '<circle cx="104" cy="140" r="4" fill="#fef3c7"/><circle cx="132" cy="170" r="3" fill="#fef3c7"/><circle cx="118" cy="190" r="4" fill="#fef3c7"/>'
        '<rect x="74" y="72" width="92" height="148" rx="14" fill="none" stroke="#fde68a" stroke-width="6" opacity=".6"/>'
        + _shine(86, 96, 108)),
    # ── bar: soft drinks ─────────────────────────────────────────────────────
    "soda": (BG_DRINK,
        '<path d="M110 40 H146 V60 C146 74 168 80 168 100 V128 Q160 136 168 144 V210 Q168 224 154 224 H102 Q88 224 88 210 V144 Q96 136 88 128 V100 C88 80 110 74 110 60 Z" fill="#3f1d0b"/>'
        '<rect x="106" y="28" width="44" height="18" rx="5" fill="#dc2626"/>'
        '<rect x="88" y="148" width="80" height="44" fill="#dc2626"/>'
        '<path d="M96 176 C116 160 140 180 160 164" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round"/>'
        + _shine(98, 92, 110)),
    "can": (BG_DRINK, _can("#ef4444", "#fff", mark='<path d="M96 132 C116 118 140 138 160 124" stroke="#ef4444" stroke-width="7" fill="none" stroke-linecap="round"/>')),
    "energy": (BG_DRINK, _can(
        "#1e3a8a", "#38bdf8", tall=True,
        mark='<path d="M134 92 L112 140 H128 L120 178 L146 124 H130 Z" fill="#facc15"/>',
    )),
    "water": (BG_DRINK,
        '<path d="M112 46 H144 V62 C144 72 166 78 166 96 V210 Q166 224 152 224 H104 Q90 224 90 210 V96 C90 78 112 72 112 62 Z" fill="#bae6fd"/>'
        '<rect x="108" y="30" width="40" height="20" rx="5" fill="#0284c7"/>'
        '<path d="M90 118 H166 M90 186 H166" stroke="#7dd3fc" stroke-width="5"/>'
        '<rect x="90" y="134" width="76" height="40" fill="#0ea5e9"/>'
        '<path d="M128 140 C120 152 118 158 128 166 C138 158 136 152 128 140 Z" fill="#fff"/>'
        + _shine(100, 92, 116)),
    "juice": (BG_DRINK,
        '<path d="M84 84 L104 52 H152 L172 84 Z" fill="#fde68a"/>'
        '<rect x="84" y="84" width="88" height="140" rx="6" fill="#f97316"/>'
        '<rect x="136" y="30" width="10" height="30" rx="3" fill="#22c55e"/>'
        '<circle cx="128" cy="156" r="30" fill="#fed7aa"/><circle cx="128" cy="156" r="24" fill="#fb923c"/>'
        '<path d="M128 132 V180 M104 156 H152 M111 139 L145 173 M145 139 L111 173" stroke="#fed7aa" stroke-width="3"/>'
        + _leaf(146, 122, -30)),
    "hookah": (BG_BAR,
        '<path d="M128 206 C92 206 80 186 84 164 C88 144 108 134 128 134 C148 134 168 144 172 164 C176 186 164 206 128 206 Z" fill="#7c3aed"/>'
        '<rect x="122" y="70" width="12" height="70" fill="#94a3b8"/>'
        '<rect x="106" y="104" width="44" height="8" rx="4" fill="#64748b"/>'
        '<path d="M104 46 H152 L142 72 H114 Z" fill="#b45309"/>'
        '<rect x="98" y="40" width="60" height="10" rx="5" fill="#64748b"/>'
        '<path d="M150 108 C190 110 200 150 186 190" stroke="#0f766e" stroke-width="8" fill="none" stroke-linecap="round"/>'
        '<ellipse cx="128" cy="214" rx="46" ry="10" fill="#5b21b6"/>'
        + _shine(100, 152, 36, 8)),
    "ice": (BG_DRINK,
        '<rect x="62" y="110" width="74" height="74" rx="14" fill="#bae6fd" transform="rotate(-10 99 147)"/>'
        '<rect x="120" y="96" width="74" height="74" rx="14" fill="#7dd3fc" transform="rotate(12 157 133)"/>'
        '<rect x="92" y="146" width="74" height="74" rx="14" fill="#e0f2fe" transform="rotate(4 129 183)"/>'
        '<path d="M104 164 l20 -10 M134 116 l22 -6" stroke="#fff" stroke-width="7" stroke-linecap="round"/>'),
    "cigarettes": (BG_BAR,
        '<rect x="96" y="44" width="14" height="60" rx="3" fill="#fff"/><rect x="96" y="44" width="14" height="16" rx="3" fill="#f59e0b"/>'
        '<rect x="116" y="34" width="14" height="70" rx="3" fill="#fff"/><rect x="116" y="34" width="14" height="16" rx="3" fill="#f59e0b"/>'
        '<rect x="136" y="48" width="14" height="56" rx="3" fill="#fff"/><rect x="136" y="48" width="14" height="16" rx="3" fill="#f59e0b"/>'
        '<rect x="80" y="84" width="96" height="140" rx="8" fill="#1e3a8a"/>'
        '<rect x="80" y="84" width="96" height="36" rx="8" fill="#e2e8f0"/>'
        '<rect x="80" y="150" width="96" height="40" fill="#e2e8f0"/>'
        '<rect x="96" y="162" width="64" height="6" rx="3" fill="#1e3a8a"/>'
        '<rect x="104" y="174" width="48" height="5" rx="2.5" fill="#1e3a8a" opacity=".5"/>'),
    # ── supplies ─────────────────────────────────────────────────────────────
    "cleaning": (BG_HOUSE,
        '<rect x="86" y="104" width="84" height="120" rx="16" fill="#14b8a6"/>'
        '<path d="M108 104 V80 H148 V104 Z" fill="#0f766e"/>'
        '<path d="M100 56 H160 L168 80 H96 Z" fill="#f8fafc"/>'
        '<path d="M160 60 H186 V72 H164" fill="#f8fafc"/>'
        '<path d="M150 80 L140 104" stroke="#0f766e" stroke-width="8"/>'
        '<rect x="96" y="140" width="64" height="48" rx="6" fill="#ccfbf1"/>'
        '<circle cx="118" cy="160" r="8" fill="#5eead4"/><circle cx="138" cy="168" r="6" fill="#5eead4"/>'
        '<circle cx="198" cy="58" r="5" fill="#99f6e4"/><circle cx="210" cy="74" r="4" fill="#99f6e4"/><circle cx="204" cy="44" r="3" fill="#99f6e4"/>'),
    "container": (BG_HOUSE,
        '<path d="M60 112 H196 L184 210 Q182 222 170 222 H86 Q74 222 72 210 Z" fill="#1f2937"/>'
        '<path d="M52 98 H204 V118 H52 Z" fill="#e2e8f0" opacity=".9"/>'
        '<path d="M64 60 H192 L204 98 H52 Z" fill="#f1f5f9" stroke="#cbd5e1" stroke-width="4"/>'
        '<path d="M78 140 H178" stroke="#374151" stroke-width="5" stroke-linecap="round"/>'
        + _shine(84, 128, 70, 7)),
    "napkins": (BG_HOUSE,
        '<rect x="62" y="114" width="132" height="104" rx="12" fill="#38bdf8"/>'
        '<rect x="96" y="114" width="64" height="16" rx="6" fill="#0284c7"/>'
        '<path d="M98 120 C90 80 112 60 128 48 C140 72 170 78 158 120 Z" fill="#fff"/>'
        '<path d="M62 170 C100 150 156 190 194 166" stroke="#bae6fd" stroke-width="7" fill="none"/>'),
    "foil": (BG_HOUSE,
        '<rect x="44" y="96" width="140" height="70" rx="8" fill="#cbd5e1"/>'
        '<ellipse cx="184" cy="131" rx="18" ry="35" fill="#e2e8f0"/>'
        '<ellipse cx="184" cy="131" rx="8" ry="16" fill="#94a3b8"/>'
        '<path d="M60 166 L70 214 L150 204 L136 166 Z" fill="#e2e8f0"/>'
        '<path d="M72 182 L132 176 M76 198 L140 190" stroke="#94a3b8" stroke-width="3"/>'
        '<rect x="56" y="106" width="110" height="10" rx="5" fill="#fff" opacity=".5"/>'),
    "bag": (BG_HOUSE,
        '<path d="M70 96 H186 L176 222 H80 Z" fill="#d6a76c"/>'
        '<path d="M70 96 H186 L180 112 H76 Z" fill="#b7894f"/>'
        '<path d="M104 104 V80 Q128 44 152 80 V104" stroke="#8b5e34" stroke-width="8" fill="none" stroke-linecap="round"/>'
        '<rect x="104" y="146" width="48" height="36" rx="6" fill="#f5deb3"/>'),
    # ── vegetables ───────────────────────────────────────────────────────────
    "tomato": (BG_VEG,
        '<path d="M128 84 C190 80 206 130 196 166 C186 204 154 220 128 220 C102 220 70 204 60 166 C50 130 66 80 128 84 Z" fill="#ef4444"/>'
        '<path d="M128 72 L140 92 L164 88 L146 104 L156 122 L128 108 L100 122 L110 104 L92 88 L116 92 Z" fill="#16a34a"/>'
        '<rect x="124" y="56" width="8" height="24" rx="4" fill="#15803d"/>'
        '<ellipse cx="94" cy="134" rx="10" ry="22" fill="#fff" opacity=".35" transform="rotate(20 94 134)"/>'),
    "cucumber": (BG_VEG,
        '<rect x="56" y="104" width="160" height="60" rx="30" fill="#16a34a" transform="rotate(-28 136 134)"/>'
        '<rect x="52" y="148" width="150" height="56" rx="28" fill="#22c55e" transform="rotate(-18 127 176)"/>'
        '<g fill="#bbf7d0"><circle cx="90" cy="188" r="3"/><circle cx="118" cy="176" r="3"/><circle cx="148" cy="166" r="3"/><circle cx="176" cy="156" r="3"/><circle cx="104" cy="196" r="3"/><circle cx="160" cy="174" r="3"/></g>'
        '<circle cx="200" cy="146" r="7" fill="#a3e635"/>'),
    "potato": (BG_VEG,
        '<path d="M60 138 C56 98 100 82 140 88 C186 94 210 120 202 158 C194 198 150 212 112 206 C78 200 62 176 60 138 Z" fill="#c08a4a"/>'
        '<path d="M70 140 C70 112 104 98 140 102" stroke="#e0b47e" stroke-width="8" fill="none" stroke-linecap="round" opacity=".7"/>'
        '<g fill="#8a5a2b"><circle cx="104" cy="150" r="5"/><circle cx="150" cy="132" r="4"/><circle cx="168" cy="170" r="5"/><circle cx="126" cy="182" r="4"/></g>'),
    "onion": (BG_VEG,
        '<path d="M128 70 C150 100 200 120 196 166 C192 204 160 218 128 218 C96 218 64 204 60 166 C56 120 106 100 128 70 Z" fill="#c2410c"/>'
        '<path d="M128 78 C120 120 114 170 128 216 M128 78 C140 124 146 170 128 216 M128 78 C98 120 84 170 104 214 M128 78 C158 120 172 170 152 214" stroke="#fdba74" stroke-width="3" fill="none" opacity=".8"/>'
        '<path d="M128 72 C124 56 118 46 108 38 M128 72 C132 54 140 44 150 38" stroke="#65a30d" stroke-width="6" fill="none" stroke-linecap="round"/>'),
    "garlic": (BG_VEG,
        '<path d="M128 74 C162 92 204 120 198 166 C194 200 164 218 128 218 C92 218 62 200 58 166 C52 120 94 92 128 74 Z" fill="#f8fafc"/>'
        '<path d="M128 80 C112 120 108 180 128 216 M128 80 C144 120 148 180 128 216 M120 86 C88 118 82 176 98 212 M136 86 C168 118 174 176 158 212" stroke="#d6d3d1" stroke-width="4" fill="none"/>'
        '<path d="M120 76 Q128 40 136 76 Z" fill="#e7e5e4"/>'
        '<path d="M100 216 L94 228 M128 218 V230 M156 216 L162 228" stroke="#a8a29e" stroke-width="3"/>'),
    "carrot": (BG_VEG,
        '<path d="M88 88 C110 72 150 88 158 108 L94 222 C86 230 78 224 78 216 Z" fill="#f97316" transform="rotate(-20 118 150)"/>'
        '<path d="M100 120 l18 6 M98 150 l14 4 M94 180 l10 3" stroke="#c2410c" stroke-width="4" stroke-linecap="round" transform="rotate(-20 118 150)"/>'
        + _leaf(132, 78, -70) + _leaf(140, 80, -40, "#16a34a") + _leaf(146, 86, -10)),
    "pepper": (BG_VEG,
        '<path d="M128 84 C170 70 206 100 196 150 C188 192 168 220 142 214 C134 212 128 206 128 206 C128 206 122 212 114 214 C88 220 68 192 60 150 C50 100 86 70 128 84 Z" fill="#dc2626"/>'
        '<path d="M128 90 C120 140 122 180 128 206" stroke="#991b1b" stroke-width="4" fill="none" opacity=".5"/>'
        '<path d="M108 84 C112 70 144 70 148 84 Z" fill="#16a34a"/>'
        '<path d="M128 74 C128 58 136 48 148 44" stroke="#15803d" stroke-width="8" fill="none" stroke-linecap="round"/>'
        '<ellipse cx="88" cy="136" rx="8" ry="22" fill="#fff" opacity=".3"/>'),
    "eggplant": (BG_VEG,
        '<path d="M140 76 C176 84 196 120 188 162 C178 208 128 230 88 206 C56 186 62 146 96 126 C116 114 112 80 140 76 Z" fill="#6d28d9"/>'
        '<path d="M124 82 C136 60 168 62 176 82 C164 92 140 94 124 82 Z" fill="#16a34a"/>'
        '<path d="M150 68 C154 56 162 48 172 44" stroke="#15803d" stroke-width="8" fill="none" stroke-linecap="round"/>'
        '<ellipse cx="104" cy="170" rx="8" ry="20" fill="#fff" opacity=".3" transform="rotate(40 104 170)"/>'),
    "mushroom": (BG_VEG,
        '<path d="M106 136 H150 L156 206 Q156 220 140 220 H116 Q100 220 100 206 Z" fill="#f5f5f4"/>'
        '<path d="M48 140 C48 80 92 52 128 52 C164 52 208 80 208 140 Z" fill="#a16207"/>'
        '<path d="M48 140 H208" stroke="#78350f" stroke-width="6" stroke-linecap="round"/>'
        '<circle cx="100" cy="96" r="10" fill="#fef3c7" opacity=".7"/><circle cx="150" cy="82" r="8" fill="#fef3c7" opacity=".7"/><circle cx="170" cy="116" r="7" fill="#fef3c7" opacity=".7"/>'),
    "olives": (BG_VEG,
        '<path d="M120 60 C150 70 176 70 200 60" stroke="#65a30d" stroke-width="6" fill="none" stroke-linecap="round"/>'
        + _leaf(150, 68, 20, "#84cc16", 1.1)
        + '<ellipse cx="100" cy="150" rx="40" ry="52" fill="#4d7c0f" transform="rotate(-14 100 150)"/>'
        '<ellipse cx="164" cy="160" rx="38" ry="50" fill="#1f2937" transform="rotate(12 164 160)"/>'
        '<ellipse cx="100" cy="150" rx="12" ry="16" fill="#dc2626"/>'
        '<ellipse cx="86" cy="126" rx="7" ry="14" fill="#fff" opacity=".35"/><ellipse cx="152" cy="136" rx="7" ry="14" fill="#fff" opacity=".25"/>'),
    "corn": (BG_VEG,
        '<path d="M128 40 C164 60 168 150 150 200 Q128 222 106 200 C88 150 92 60 128 40 Z" fill="#facc15"/>'
        '<g stroke="#eab308" stroke-width="3"><path d="M100 90 H156 M96 116 H160 M96 142 H160 M100 168 H156 M108 192 H148"/><path d="M118 52 V206 M138 52 V206"/></g>'
        '<path d="M106 200 C70 180 66 120 82 84 C94 120 104 160 128 214 Z" fill="#65a30d"/>'
        '<path d="M150 200 C186 180 190 120 174 84 C162 120 152 160 128 214 Z" fill="#84cc16"/>'),
    "greens": (BG_VEG,
        '<path d="M128 220 C124 180 120 140 104 104" stroke="#15803d" stroke-width="6" fill="none"/>'
        '<path d="M128 220 C132 170 140 130 160 96" stroke="#15803d" stroke-width="6" fill="none"/>'
        '<path d="M128 220 V90" stroke="#15803d" stroke-width="6"/>'
        '<path d="M104 104 C70 100 58 70 72 50 C92 56 108 76 104 104 Z" fill="#22c55e"/>'
        '<path d="M160 96 C190 98 204 70 192 48 C170 52 156 70 160 96 Z" fill="#16a34a"/>'
        '<path d="M128 92 C108 72 110 44 128 30 C146 44 148 72 128 92 Z" fill="#4ade80"/>'
        '<path d="M110 150 C84 150 68 132 70 112 C94 112 110 128 110 150 Z" fill="#4ade80"/>'
        '<path d="M146 146 C172 148 188 130 186 110 C162 110 146 124 146 146 Z" fill="#22c55e"/>'
        '<rect x="108" y="196" width="40" height="14" rx="5" fill="#dc2626"/>'),
    "cabbage": (BG_VEG,
        '<circle cx="128" cy="144" r="78" fill="#86efac"/>'
        '<path d="M60 128 C70 76 186 76 196 128 C170 112 86 112 60 128 Z" fill="#4ade80"/>'
        '<circle cx="128" cy="150" r="46" fill="#bbf7d0"/>'
        '<path d="M128 104 V196 M104 120 C116 140 116 170 106 190 M152 120 C140 140 140 170 150 190" stroke="#22c55e" stroke-width="4" fill="none"/>'
        '<path d="M50 160 C60 210 120 230 128 222 C90 210 70 190 50 160 Z" fill="#22c55e"/>'),
    # ── fruit ────────────────────────────────────────────────────────────────
    "apple": (BG_FRUIT,
        '<path d="M128 86 C170 62 210 92 204 144 C198 192 166 222 142 214 C134 212 122 212 114 214 C90 222 58 192 52 144 C46 92 86 62 128 86 Z" fill="#ef4444"/>'
        '<path d="M128 88 C126 70 130 56 140 44" stroke="#78350f" stroke-width="7" fill="none" stroke-linecap="round"/>'
        + _leaf(136, 60, -30, "#22c55e", 1.0)
        + '<ellipse cx="88" cy="130" rx="10" ry="24" fill="#fff" opacity=".35" transform="rotate(15 88 130)"/>'),
    "lemon": (BG_FRUIT,
        '<path d="M50 140 C60 92 100 72 140 76 C180 80 208 110 206 140 C204 180 168 208 124 206 C86 204 46 184 50 140 Z" fill="#facc15" transform="rotate(-18 128 140)"/>'
        '<circle cx="186" cy="94" r="7" fill="#eab308"/>'
        '<circle cx="168" cy="186" r="34" fill="#fef08a"/><circle cx="168" cy="186" r="27" fill="#fde047"/>'
        '<path d="M168 160 V212 M142 186 H194 M150 168 L186 204 M186 168 L150 204" stroke="#fef9c3" stroke-width="3"/>'
        + _leaf(96, 82, -150, "#22c55e")),
    "orange": (BG_FRUIT,
        '<circle cx="112" cy="134" r="68" fill="#f97316"/>'
        '<circle cx="112" cy="70" r="5" fill="#9a3412"/>'
        + _leaf(114, 70, -40)
        + '<circle cx="176" cy="180" r="40" fill="#fed7aa"/><circle cx="176" cy="180" r="33" fill="#fb923c"/>'
        '<path d="M176 147 V213 M143 180 H209 M153 157 L199 203 M199 157 L153 203" stroke="#fed7aa" stroke-width="3"/>'
        '<ellipse cx="80" cy="118" rx="9" ry="20" fill="#fff" opacity=".3"/>'),
    "banana": (BG_FRUIT,
        '<path d="M64 92 C72 170 130 210 200 180 C206 176 204 168 198 168 C140 180 96 150 82 86 Z" fill="#facc15"/>'
        '<path d="M76 104 C92 168 140 196 196 172" stroke="#eab308" stroke-width="4" fill="none"/>'
        '<path d="M60 92 L66 76 L86 80 L82 90 Z" fill="#78350f"/>'
        '<path d="M80 72 C92 150 150 186 206 150 C212 146 210 138 202 140 C152 156 110 130 96 70 Z" fill="#fde047"/>'
        '<path d="M78 72 L82 58 L100 62 L96 72 Z" fill="#78350f"/>'),
    "berries": (BG_FRUIT,
        '<path d="M128 90 C176 84 204 108 196 140 C186 182 150 216 128 220 C106 216 70 182 60 140 C52 108 80 84 128 90 Z" fill="#e11d48"/>'
        '<path d="M100 86 L112 66 L128 80 L144 66 L156 86 Q128 100 100 86 Z" fill="#16a34a"/>'
        '<g fill="#fde68a"><circle cx="96" cy="124" r="4"/><circle cx="124" cy="116" r="4"/><circle cx="152" cy="122" r="4"/><circle cx="176" cy="132" r="4"/><circle cx="108" cy="150" r="4"/><circle cx="138" cy="146" r="4"/><circle cx="164" cy="158" r="4"/><circle cx="118" cy="178" r="4"/><circle cx="146" cy="180" r="4"/><circle cx="130" cy="204" r="4"/><circle cx="84" cy="146" r="4"/></g>'),
    "melon": (BG_FRUIT,
        '<path d="M40 112 H216 C216 172 176 214 128 214 C80 214 40 172 40 112 Z" fill="#16a34a"/>'
        '<path d="M50 112 H206 C204 164 170 202 128 202 C86 202 52 164 50 112 Z" fill="#f8fafc"/>'
        '<path d="M58 112 H198 C196 158 166 192 128 192 C90 192 60 158 58 112 Z" fill="#ef4444"/>'
        '<g fill="#1f2937"><ellipse cx="100" cy="136" rx="4" ry="7"/><ellipse cx="128" cy="150" rx="4" ry="7"/><ellipse cx="156" cy="136" rx="4" ry="7"/><ellipse cx="114" cy="170" rx="4" ry="7"/><ellipse cx="142" cy="170" rx="4" ry="7"/></g>'),
    "nuts": (BG_FRUIT,
        '<path d="M100 72 C140 72 160 110 150 150 C140 190 112 210 96 210 C66 206 54 170 60 130 C66 96 80 72 100 72 Z" fill="#b45309"/>'
        '<path d="M102 82 C96 120 96 170 98 204" stroke="#78350f" stroke-width="4" fill="none"/>'
        '<path d="M150 112 C178 108 204 128 202 160 C200 194 176 214 152 210 C130 206 118 186 122 158 C126 130 132 114 150 112 Z" fill="#d6a76c"/>'
        '<path d="M140 136 C156 132 176 150 170 170 M136 166 C150 176 164 186 176 190" stroke="#a16207" stroke-width="4" fill="none" stroke-linecap="round"/>'),
    # ── dairy & eggs ─────────────────────────────────────────────────────────
    "milk": (BG_DAIRY,
        '<path d="M88 88 L104 52 H152 L168 88 Z" fill="#bfdbfe"/>'
        '<rect x="116" y="38" width="24" height="18" rx="4" fill="#2563eb"/>'
        '<rect x="88" y="88" width="80" height="136" rx="8" fill="#f8fafc"/>'
        '<rect x="88" y="132" width="80" height="58" fill="#3b82f6"/>'
        '<path d="M88 150 C108 140 128 160 168 146" stroke="#fff" stroke-width="5" fill="none"/>'
        '<path d="M110 170 C110 160 120 152 128 152 C136 152 146 160 146 170 Z" fill="#fff"/>'),
    "cheese": (BG_DAIRY,
        '<path d="M48 160 L196 92 L210 160 Z" fill="#fcd34d"/>'
        '<path d="M48 160 H210 V206 Q210 216 200 216 H58 Q48 216 48 206 Z" fill="#fbbf24"/>'
        '<path d="M48 160 L196 92" stroke="#f59e0b" stroke-width="4"/>'
        '<g fill="#f59e0b"><circle cx="90" cy="186" r="11"/><circle cx="150" cy="180" r="8"/><circle cx="182" cy="200" r="6"/><circle cx="160" cy="138" r="7"/><circle cx="120" cy="206" r="5"/></g>'),
    "butter": (BG_DAIRY,
        '<ellipse cx="128" cy="196" rx="94" ry="22" fill="#e2e8f0"/>'
        '<path d="M64 134 L170 110 L204 138 L98 162 Z" fill="#fef08a"/>'
        '<path d="M64 134 L98 162 V196 L64 168 Z" fill="#fde047"/>'
        '<path d="M98 162 L204 138 V172 L98 196 Z" fill="#facc15"/>'
        '<path d="M64 134 L170 110" stroke="#fef9c3" stroke-width="4"/>'),
    "egg": (BG_DAIRY,
        '<path d="M100 70 C130 70 146 120 146 150 C146 186 126 206 100 206 C74 206 54 186 54 150 C54 120 70 70 100 70 Z" fill="#fde68a"/>'
        '<path d="M160 96 C188 96 204 140 204 166 C204 198 186 216 160 216 C134 216 116 198 116 166 C116 140 132 96 160 96 Z" fill="#fef3c7"/>'
        '<ellipse cx="82" cy="120" rx="8" ry="16" fill="#fff" opacity=".6"/><ellipse cx="144" cy="138" rx="7" ry="14" fill="#fff" opacity=".7"/>'),
    # ── grains & bread ───────────────────────────────────────────────────────
    "flour": (BG_GRAIN, _sack(
        "#f5f5f4", "#d6d3d1",
        mark='<path d="M118 126 V196" stroke="#ca8a04" stroke-width="4"/>'
        + "".join(f'<ellipse cx="{118 + dx}" cy="{y}" rx="7" ry="12" fill="#eab308" transform="rotate({r} {118 + dx} {y})"/>'
                  for dx, y, r in ((-10, 140, -30), (10, 140, 30), (-10, 164, -30), (10, 164, 30), (0, 120, 0)))
        + '<path d="M150 214 C164 206 190 206 204 214 Z" fill="#fff"/>',
    )),
    "rice": (BG_GRAIN, _bowl(
        "#fff",
        top="".join(f'<ellipse cx="{x}" cy="{y}" rx="7" ry="4" fill="#f5f5f4" transform="rotate({r} {x} {y})"/>'
                    for x, y, r in ((90, 114, 20), (110, 104, -20), (132, 100, 10), (154, 106, -30), (172, 116, 20), (122, 116, 40), (146, 118, -10), (100, 124, -10)))
        + '<path d="M150 70 L208 116" stroke="#a16207" stroke-width="7" stroke-linecap="round"/><path d="M164 62 L216 104" stroke="#a16207" stroke-width="7" stroke-linecap="round"/>',
        bowl="#60a5fa", rim="#1d4ed8",
    )),
    "pasta": (BG_GRAIN, _bowl(
        "#fbbf24",
        top='<path d="M70 124 C90 96 110 140 130 110 C150 84 170 130 190 116 M80 118 C100 92 120 128 140 100 C160 82 176 112 192 104" stroke="#fcd34d" stroke-width="7" fill="none" stroke-linecap="round"/>'
            '<circle cx="128" cy="106" r="12" fill="#dc2626"/><circle cx="104" cy="112" r="6" fill="#16a34a"/>',
        bowl="#f8fafc", rim="#cbd5e1",
    )),
    "bread": (BG_GRAIN,
        '<path d="M44 150 C40 108 80 86 128 86 C176 86 216 108 212 150 C210 184 190 206 128 206 C66 206 46 184 44 150 Z" fill="#d97706"/>'
        '<path d="M54 150 C52 116 86 98 128 98 C170 98 204 116 202 150" stroke="#f59e0b" stroke-width="8" fill="none" opacity=".6"/>'
        '<path d="M88 118 L104 168 M124 110 L134 170 M160 116 L164 168" stroke="#fde68a" stroke-width="8" stroke-linecap="round"/>'),
    # ── spices & sauces ──────────────────────────────────────────────────────
    "spices": (BG_SPICE, _jar(
        "#fed7aa", "#9a3412", "#dc2626",
        mark='<circle cx="98" cy="74" r="4" fill="#fed7aa"/><circle cx="118" cy="74" r="4" fill="#fed7aa"/><circle cx="138" cy="74" r="4" fill="#fed7aa"/><circle cx="158" cy="74" r="4" fill="#fed7aa"/>'
             '<rect x="96" y="140" width="64" height="40" rx="6" fill="#fff7ed"/><rect x="108" y="156" width="40" height="6" rx="3" fill="#9a3412"/>',
    )),
    "sauce": (BG_SPICE,
        '<path d="M100 92 H156 C166 92 172 100 172 112 V210 Q172 224 158 224 H98 Q84 224 84 210 V112 C84 100 90 92 100 92 Z" fill="#dc2626"/>'
        '<path d="M112 92 V66 H144 V92 Z" fill="#f8fafc"/>'
        '<path d="M120 66 L128 38 L136 66 Z" fill="#f8fafc"/>'
        '<rect x="84" y="136" width="88" height="52" fill="#fef3c7"/>'
        '<path d="M106 162 C112 148 128 148 128 162 C128 176 144 176 150 162" stroke="#dc2626" stroke-width="5" fill="none"/>'
        + _shine(94, 102, 100)),
    "oil": (BG_SPICE, _bottle(
        "#fef9c3", "#fff", "#15803d", liquid="#eab308",
        mark='<circle cx="128" cy="171" r="15" fill="#84cc16"/><path d="M128 158 C122 166 122 176 128 184 C134 176 134 166 128 158 Z" fill="#fef9c3"/>',
    )),
    "coffee": (BG_SPICE,
        '<path d="M60 104 H176 V160 C176 192 152 212 118 212 C84 212 60 192 60 160 Z" fill="#f8fafc"/>'
        '<path d="M176 120 H190 Q210 120 210 140 Q210 162 188 164 H174" stroke="#f8fafc" stroke-width="12" fill="none"/>'
        '<ellipse cx="118" cy="104" rx="58" ry="12" fill="#78350f"/>'
        '<ellipse cx="118" cy="218" rx="78" ry="10" fill="#e2e8f0"/>'
        '<path d="M98 86 C90 72 106 64 98 48 M124 86 C116 72 132 64 124 48" stroke="#a8a29e" stroke-width="5" fill="none" stroke-linecap="round"/>'
        '<ellipse cx="196" cy="70" rx="12" ry="16" fill="#78350f" transform="rotate(30 196 70)"/><path d="M190 60 C196 70 196 76 202 82" stroke="#451a03" stroke-width="3" fill="none"/>'),
    "tea": (BG_SPICE,
        '<path d="M66 110 H170 V158 C170 190 146 210 118 210 C90 210 66 190 66 158 Z" fill="#16a34a"/>'
        '<path d="M170 124 H184 Q202 124 202 142 Q202 162 182 162 H168" stroke="#16a34a" stroke-width="12" fill="none"/>'
        '<ellipse cx="118" cy="110" rx="52" ry="11" fill="#a16207"/>'
        '<ellipse cx="118" cy="216" rx="72" ry="9" fill="#bbf7d0"/>'
        '<path d="M150 110 L170 54" stroke="#e7e5e4" stroke-width="3"/><rect x="160" y="34" width="24" height="26" rx="3" fill="#fef3c7" stroke="#d6d3d1" stroke-width="2"/>'
        + _leaf(84, 148, -20, "#bbf7d0", 0.9)),
    # ── sweets ───────────────────────────────────────────────────────────────
    "sweets": (BG_SWEET,
        '<path d="M70 128 L36 100 L44 156 Z" fill="#f472b6"/><path d="M186 128 L220 100 L212 156 Z" fill="#f472b6"/>'
        '<ellipse cx="128" cy="128" rx="62" ry="44" fill="#db2777"/>'
        '<path d="M86 110 C100 140 112 150 120 166 M118 90 C130 120 146 140 156 164 M150 92 C160 110 170 124 182 134" stroke="#fbcfe8" stroke-width="7" fill="none" stroke-linecap="round"/>'
        '<path d="M60 200 C80 186 108 186 120 200 M136 200 C148 186 176 186 196 200" stroke="#f9a8d4" stroke-width="10" fill="none" stroke-linecap="round"/>'),
    "ice_cream": (BG_SWEET,
        '<path d="M86 120 L128 230 L170 120 Z" fill="#f59e0b"/>'
        '<path d="M96 132 L150 200 M118 126 L160 172 M160 132 L106 200 M138 126 L96 172" stroke="#b45309" stroke-width="3"/>'
        '<circle cx="104" cy="110" r="30" fill="#f9a8d4"/><circle cx="152" cy="110" r="30" fill="#fef3c7"/><circle cx="128" cy="76" r="32" fill="#a16207"/>'
        '<circle cx="128" cy="44" r="9" fill="#dc2626"/>'),
    "sugar": (BG_SWEET,
        '<g stroke="#e2e8f0" stroke-width="3">'
        '<path d="M54 150 L100 128 L146 150 L100 172 Z" fill="#fff"/><path d="M54 150 V196 L100 218 V172 Z" fill="#f1f5f9"/><path d="M146 150 V196 L100 218 V172 Z" fill="#e2e8f0"/>'
        '<path d="M110 110 L156 88 L202 110 L156 132 Z" fill="#fff"/><path d="M110 110 V156 L156 178 V132 Z" fill="#f1f5f9"/><path d="M202 110 V156 L156 178 V132 Z" fill="#e2e8f0"/>'
        '<path d="M120 182 L156 166 L192 182 L156 198 Z" fill="#fff"/><path d="M120 182 V214 L156 230 V198 Z" fill="#f1f5f9"/><path d="M192 182 V214 L156 230 V198 Z" fill="#e2e8f0"/>'
        '</g>'),
    "honey": (BG_SWEET, _jar(
        "#fde68a", "#a16207", "#f59e0b",
        mark='<path d="M76 92 C96 104 104 92 112 110 C118 124 124 104 132 100 C150 92 160 104 180 92" fill="#f59e0b"/>'
             '<path d="M110 150 l18 -10 l18 10 v20 l-18 10 l-18 -10 Z" fill="#fef3c7"/>',
    )),
    "chocolate": (BG_SWEET,
        '<rect x="64" y="62" width="120" height="160" rx="10" fill="#78350f" transform="rotate(-12 124 142)"/>'
        '<g fill="#92400e" transform="rotate(-12 124 142)"><rect x="74" y="72" width="46" height="36" rx="4"/><rect x="128" y="72" width="46" height="36" rx="4"/><rect x="74" y="116" width="46" height="36" rx="4"/><rect x="128" y="116" width="46" height="36" rx="4"/></g>'
        '<path d="M64 166 L198 138 L206 196 L80 226 Z" fill="#dc2626"/>'
        '<path d="M64 166 L198 138" stroke="#fde68a" stroke-width="6"/>'
        '<rect x="110" y="172" width="56" height="8" rx="4" fill="#fde68a" transform="rotate(-12 138 176)"/>'),
    # ── meat & fish ──────────────────────────────────────────────────────────
    "beef": (BG_MEAT,
        '<path d="M58 118 C64 78 118 60 160 70 C204 80 216 122 200 156 C186 186 150 210 108 206 C70 202 52 160 58 118 Z" fill="#dc2626"/>'
        '<path d="M66 120 C72 88 118 72 156 80 C192 88 204 120 192 148" stroke="#fecaca" stroke-width="9" fill="none"/>'
        '<path d="M90 150 C110 130 140 160 170 140 M100 180 C120 164 146 184 166 170" stroke="#fca5a5" stroke-width="5" fill="none" stroke-linecap="round"/>'
        '<circle cx="168" cy="110" r="14" fill="#fff1f2"/><circle cx="168" cy="110" r="6" fill="#fecaca"/>'),
    "chicken": (BG_MEAT,
        '<path d="M150 70 C194 70 212 112 196 146 C182 176 150 182 126 168 L94 192 C96 206 84 220 70 214 C58 222 44 210 50 196 C38 188 44 170 58 172 L84 144 C70 118 90 70 150 70 Z" fill="#d97706"/>'
        '<path d="M150 82 C184 84 198 114 186 138" stroke="#fbbf24" stroke-width="8" fill="none" stroke-linecap="round" opacity=".7"/>'
        '<path d="M84 144 L58 172 C44 170 38 188 50 196 C44 210 58 222 70 214 C84 220 96 206 94 192 L126 168" fill="#fef3c7"/>'),
    "sausage": (BG_MEAT,
        '<path d="M60 92 C100 70 170 86 196 130" stroke="#b91c1c" stroke-width="40" fill="none" stroke-linecap="round"/>'
        '<path d="M62 170 C110 150 170 170 196 204" stroke="#dc2626" stroke-width="38" fill="none" stroke-linecap="round"/>'
        '<path d="M70 84 C104 66 160 78 186 114 M74 162 C112 146 162 160 186 188" stroke="#fca5a5" stroke-width="6" fill="none" stroke-linecap="round"/>'
        '<path d="M130 70 L120 104 M132 150 L124 186" stroke="#7f1d1d" stroke-width="4"/>'),
    "ribs": (BG_MEAT,
        '<path d="M44 108 C90 86 166 86 212 108 L204 186 C160 204 96 204 52 186 Z" fill="#b45309"/>'
        '<path d="M56 116 C96 100 160 100 200 116 L194 176 C156 190 100 190 62 176 Z" fill="#d97706"/>'
        '<g fill="#fef3c7"><rect x="80" y="70" width="14" height="140" rx="7"/><rect x="114" y="64" width="14" height="148" rx="7"/><rect x="148" y="66" width="14" height="146" rx="7"/><rect x="180" y="74" width="14" height="136" rx="7"/></g>'),
    "fish": (BG_MEAT,
        '<path d="M44 128 C76 78 150 76 186 128 C150 180 76 178 44 128 Z" fill="#60a5fa"/>'
        '<path d="M182 128 L222 96 L214 128 L222 160 Z" fill="#3b82f6"/>'
        '<path d="M104 96 C118 80 142 82 150 94" fill="#3b82f6"/>'
        '<path d="M60 128 C90 116 140 116 176 128" stroke="#bfdbfe" stroke-width="5" fill="none"/>'
        '<path d="M92 104 C100 120 100 136 92 152" stroke="#1d4ed8" stroke-width="4" fill="none"/>'
        '<circle cx="72" cy="120" r="7" fill="#fff"/><circle cx="72" cy="120" r="3.5" fill="#1f2937"/>'),
    # ── dishes & other ───────────────────────────────────────────────────────
    "plate": (BG_SPICE,
        '<ellipse cx="128" cy="160" rx="100" ry="50" fill="#f8fafc" stroke="#38bdf8" stroke-width="6"/>'
        '<ellipse cx="128" cy="156" rx="76" ry="34" fill="#fde68a"/>'
        '<path d="M78 150 C100 120 156 120 178 150 C150 140 106 140 78 150 Z" fill="#fcd34d"/>'
        '<g fill="#f97316"><rect x="96" y="140" width="22" height="7" rx="3" transform="rotate(-20 107 143)"/><rect x="132" y="150" width="22" height="7" rx="3" transform="rotate(15 143 153)"/><rect x="112" y="164" width="22" height="7" rx="3" transform="rotate(-5 123 167)"/></g>'
        '<path d="M106 126 C114 112 142 112 150 126 C142 132 114 132 106 126 Z" fill="#b45309"/>'
        '<path d="M110 92 C104 80 116 74 110 62 M140 92 C134 80 146 74 140 62" stroke="#cbd5e1" stroke-width="5" fill="none" stroke-linecap="round"/>'),
    "receipt": (BG_HOUSE,
        '<path d="M72 40 H184 V222 L170 210 L156 222 L142 210 L128 222 L114 210 L100 222 L86 210 L72 222 Z" fill="#fff" stroke="#cbd5e1" stroke-width="3"/>'
        '<rect x="90" y="64" width="76" height="8" rx="4" fill="#64748b"/>'
        '<g fill="#cbd5e1"><rect x="90" y="92" width="48" height="6" rx="3"/><rect x="90" y="110" width="58" height="6" rx="3"/><rect x="90" y="128" width="40" height="6" rx="3"/></g>'
        '<g fill="#94a3b8"><rect x="150" y="92" width="16" height="6" rx="3"/><rect x="156" y="110" width="10" height="6" rx="3"/><rect x="146" y="128" width="20" height="6" rx="3"/></g>'
        '<path d="M90 156 H166" stroke="#cbd5e1" stroke-width="3" stroke-dasharray="6 5"/>'
        '<circle cx="128" cy="186" r="16" fill="#22c55e"/><path d="M120 186 l6 6 l11 -12" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round"/>'),
    "box": (BG_HOUSE,
        '<path d="M128 56 L208 92 L128 128 L48 92 Z" fill="#e8b87a"/>'
        '<path d="M48 92 L128 128 V220 L48 184 Z" fill="#d6a76c"/>'
        '<path d="M208 92 L128 128 V220 L208 184 Z" fill="#c0904f"/>'
        '<path d="M88 74 L168 110 V138 L152 132 V116 L72 80 Z" fill="#f5deb3"/>'
        '<path d="M64 150 L96 164" stroke="#8b5e34" stroke-width="4" stroke-linecap="round"/>'),
}


def svg(name: str) -> str:
    """The full SVG document of a picture type (unknown types get the default box)."""
    background, drawing = ART.get(name, ART["box"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SIZE} {SIZE}" width="{SIZE}" height="{SIZE}">'
        f'<rect width="{SIZE}" height="{SIZE}" rx="56" fill="{background}"/>'
        f"{SHADOW}{drawing}</svg>\n"
    )

"""Write the product pictures as SVG and render them to 256px PNGs.

    python -m app.tools.render_product_icons [--preview product-icons-preview.html]

SVG sources go to ``app/static/product-icons/svg/``, PNGs to
``app/static/product-icons/png/`` (served by the API at
``/static/product-icons/<type>.png``). The PNGs are committed, so the bot
itself needs nothing extra.

Rendering is a developer step and uses the first tool found:
``cairosvg`` (``pip install cairosvg``, plus the cairo library),
``rsvg-convert`` (``brew install librsvg``), or headless Google Chrome /
Chromium. None of them is a dependency of the bot.
"""

from __future__ import annotations

import argparse
import html
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from app.core.product_icons import PICTURE_TYPES
from app.tools.product_icon_art import ART, SIZE, svg

ICONS_DIR = Path(__file__).resolve().parents[1] / "static" / "product-icons"
SVG_DIR = ICONS_DIR / "svg"
PNG_DIR = ICONS_DIR / "png"

CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "chromium",
    "chromium-browser",
)


def write_svgs() -> list[Path]:
    SVG_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in PICTURE_TYPES:
        path = SVG_DIR / f"{name}.svg"
        path.write_text(svg(name), encoding="utf-8")
        paths.append(path)
    return paths


def _chrome() -> str | None:
    for candidate in CHROME_CANDIDATES:
        if os.path.isabs(candidate) and os.path.exists(candidate):
            return candidate
        found = shutil.which(candidate)
        if found:
            return found
    return None


def render_png(source: Path, target: Path) -> str:
    """Render one SVG to a SIZE×SIZE PNG; returns the tool used."""
    try:
        import cairosvg  # type: ignore[import-not-found]

        cairosvg.svg2png(url=str(source), write_to=str(target), output_width=SIZE, output_height=SIZE)
        return "cairosvg"
    except (ImportError, OSError):
        pass
    if shutil.which("rsvg-convert"):
        subprocess.run(
            ["rsvg-convert", "-w", str(SIZE), "-h", str(SIZE), "-o", str(target), str(source)],
            check=True,
        )
        return "rsvg-convert"
    chrome = _chrome()
    if chrome:
        with tempfile.TemporaryDirectory() as profile:
            page = Path(profile) / "icon.html"
            page.write_text(
                "<!DOCTYPE html><html><head><style>html,body{margin:0;background:transparent}"
                "img{display:block}</style></head><body>"
                f'<img src="{source.as_uri()}" width="{SIZE}" height="{SIZE}"></body></html>',
                encoding="utf-8",
            )
            subprocess.run(
                [
                    chrome, "--headless", "--disable-gpu", "--hide-scrollbars",
                    f"--user-data-dir={profile}", "--allow-file-access-from-files",
                    "--default-background-color=00000000", "--force-device-scale-factor=1",
                    f"--window-size={SIZE},{SIZE}", f"--screenshot={target}", page.as_uri(),
                ],
                check=True, capture_output=True, timeout=60,
            )
        return "chrome"
    raise SystemExit("No SVG renderer found: install cairosvg or librsvg, or Google Chrome.")


def write_preview(path: Path, counts: Counter[str] | None = None) -> None:
    cards = []
    for name in PICTURE_TYPES:
        count = f"<small>{counts[name]} mahsulot</small>" if counts is not None else ""
        cards.append(
            f'<figure><div class="pic">{svg(name)}</div><figcaption>{html.escape(name)}{count}</figcaption></figure>'
        )
    path.write_text(
        "<!DOCTYPE html><html lang=\"uz\"><head><meta charset=\"utf-8\"><title>Sardoba — mahsulot rasmlari</title>"
        "<style>body{font-family:-apple-system,system-ui,sans-serif;background:#f8fafc;color:#0f172a;margin:32px}"
        "h1{font-size:22px;margin:0 0 4px}p{color:#475569;margin:0 0 24px}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:18px}"
        "figure{margin:0;background:#fff;border-radius:18px;padding:12px;box-shadow:0 1px 3px #0001;text-align:center}"
        ".pic svg{width:100%;height:auto;display:block}"
        "figcaption{font-size:14px;margin-top:8px;font-weight:600}small{display:block;font-weight:400;color:#64748b}"
        "</style></head><body>"
        f"<h1>Mahsulot rasmlari — {len(PICTURE_TYPES)} tur</h1>"
        "<p>Inline qidiruvdagi har bir mahsulot turi uchun chizilgan rasm (256×256).</p>"
        f'<div class="grid">{"".join(cards)}</div></body></html>\n',
        encoding="utf-8",
    )


def product_counts() -> Counter[str] | None:
    """How many products of the database fall on each picture (None without a database)."""
    try:
        import asyncio

        import asyncpg

        from app.config import get_settings
        from app.core.product_icons import product_icon

        async def load() -> list[tuple[str, str | None]]:
            connection = await asyncpg.connect(get_settings().database_url)
            try:
                rows = await connection.fetch("SELECT name, unit FROM products WHERE is_active")
            finally:
                await connection.close()
            return [(row["name"], row["unit"]) for row in rows]

        return Counter(product_icon(name, unit).image for name, unit in asyncio.run(load()))
    except Exception:  # noqa: BLE001 - the counts are a nice-to-have
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--preview", type=Path, help="also write an HTML page showing every picture")
    parser.add_argument("--svg-only", action="store_true", help="write the SVG sources, skip the PNGs")
    args = parser.parse_args(argv)

    missing = sorted(set(PICTURE_TYPES) - set(ART))
    if missing:
        print(f"Not drawn (default box used): {', '.join(missing)}", file=sys.stderr)
    sources = write_svgs()
    if not args.svg_only:
        PNG_DIR.mkdir(parents=True, exist_ok=True)
        tools = Counter(render_png(source, PNG_DIR / f"{source.stem}.png") for source in sources)
        print(f"Rendered {len(sources)} PNGs with {', '.join(tools)} into {PNG_DIR}")
    if args.preview:
        write_preview(args.preview, product_counts())
        print(f"Preview: {args.preview}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

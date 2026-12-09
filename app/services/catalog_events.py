"""Tells the bot's in-memory catalogs that the admin panel changed the data.

The admin API and the bot run in one process (app.main runs both), so a
counter per catalog is enough: the API bumps it after every change and a
catalog reloads on its next lookup when the counter moved. The short cache
TTL in the catalogs is the fallback for changes made some other way
(a CLI import, a second process).
"""

from __future__ import annotations

PRODUCTS = "products"
SUPPLIERS = "suppliers"

_versions: dict[str, int] = {PRODUCTS: 0, SUPPLIERS: 0}


def bump(kind: str) -> int:
    _versions[kind] = _versions.get(kind, 0) + 1
    return _versions[kind]


def version(kind: str) -> int:
    return _versions.get(kind, 0)

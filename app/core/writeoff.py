"""Warehouses a product can be written off from («Акт списания»), per branch.

These are storage places inside a branch, wider than the four warehouses in the
``warehouses`` table, so a report keeps the name as text. ``catalog_slug`` says
whose frequent products and search order to show; None searches everything.
"""

from __future__ import annotations

from dataclasses import dataclass

OPERATION_TYPE = "act_spisaniya"


@dataclass(frozen=True, slots=True)
class WriteoffWarehouse:
    name: str
    catalog_slug: str | None = None


BAR = WriteoffWarehouse("Bar", "bar")
KITCHEN = WriteoffWarehouse("Kuxnya", "kitchen")
SUPPLIES = WriteoffWarehouse("Sredstva", "supplies")

_COMMON = (BAR, KITCHEN, SUPPLIES)

WRITEOFF_WAREHOUSES: dict[str, tuple[WriteoffWarehouse, ...]] = {
    "severniy": _COMMON,
    "gijdivon": _COMMON,
    "mk5": _COMMON,
    "geofizika": (
        WriteoffWarehouse("Podval"),
        BAR,
        SUPPLIES,
        WriteoffWarehouse("Non"),
        WriteoffWarehouse("Nonvoyxona"),
        WriteoffWarehouse("Perviy"),
        WriteoffWarehouse("Samsa"),
        WriteoffWarehouse("Xolodniy"),
        WriteoffWarehouse("Mangal"),
        WriteoffWarehouse("Vagurixona"),
    ),
}


def writeoff_warehouses(branch_slug: str | None) -> tuple[WriteoffWarehouse, ...]:
    """The branch's list; a branch added later gets the common three."""
    return WRITEOFF_WAREHOUSES.get(branch_slug or "", _COMMON)

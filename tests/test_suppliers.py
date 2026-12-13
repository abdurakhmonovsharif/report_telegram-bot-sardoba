"""Supplier step of the arrival flow: the supplier catalog, the picker and the report mark."""

from __future__ import annotations

import unittest
from datetime import date
from types import SimpleNamespace

from app.bot.handlers.arrival import (
    _submit_arrival,
    arrival_photos_done,
    arrival_supplier,
    arrival_supplier_button,
)
from app.bot.i18n import t
from app.bot.states import ArrivalStates
from app.services import catalog_events
from app.services.report_sender import NOT_IN_CATALOG_MARK, ReportSender
from app.services.supplier_catalog import Supplier, SupplierCatalog, normalize_supplier_name
from tests.test_arrival import (
    FakeCallback,
    FakeDB,
    FakeMessage,
    FakeRequestService,
    FakeState,
    make_user,
)

SUPPLIERS = [
    {"id": 1, "name": "Dry fruit", "code": "291", "aliases": []},
    {"id": 2, "name": "Esse change", "code": "216", "aliases": ["эссе"]},
    {"id": 3, "name": "Kapital", "code": "264", "aliases": []},
    {"id": 4, "name": "ООО \"Магик фрут\"", "code": "145", "aliases": []},
    {"id": 5, "name": "Ака Икром", "code": "136", "aliases": []},
]


class FakeSupplierStore:
    def __init__(self, rows=None, frequent_rows=None) -> None:
        self.rows = list(SUPPLIERS if rows is None else rows)
        self.frequent_rows = frequent_rows or []
        self.loads = 0
        self.aliases: list[tuple] = []
        self.frequent_calls: list[tuple] = []

    async def list_active_suppliers(self):
        self.loads += 1
        return [dict(row) for row in self.rows]

    async def list_frequent_suppliers(self, warehouse_slug, days=180):
        self.frequent_calls.append((warehouse_slug, days))
        return list(self.frequent_rows)

    async def add_supplier_alias(self, *, supplier_id, alias, source):
        self.aliases.append((supplier_id, alias, source))


def make_catalog(rows=None, *, frequent_rows=None):
    store = FakeSupplierStore(rows, frequent_rows)
    return SupplierCatalog(store=store), store


def button_rows(markup):
    return [[button for button in row] for row in markup.inline_keyboard]


def callback_values(markup):
    return [button.callback_data for row in markup.inline_keyboard for button in row if button.callback_data]


class SupplierCatalogTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_match_by_name_alias_and_code(self) -> None:
        catalog, _ = make_catalog()
        await catalog.refresh()
        self.assertEqual(catalog.match("  dry FRUIT ").exact.id, 1)
        self.assertEqual(catalog.match("Эссе").exact.id, 2)
        self.assertEqual(catalog.match("264").exact.id, 3)
        self.assertEqual(catalog.match("ооо магик фрут").exact.id, 4)
        self.assertEqual(normalize_supplier_name('«Магик» "фрут"'), normalize_supplier_name("Магик фрут"))

    async def test_typo_gives_suggestions(self) -> None:
        catalog, _ = make_catalog()
        await catalog.refresh()
        result = catalog.match("Kapitl")
        self.assertIsNone(result.exact)
        self.assertTrue(result.catalog_active)
        self.assertEqual(result.suggestions[0].id, 3)
        self.assertEqual(catalog.match("zzzzqqq").suggestions, [])

    async def test_empty_catalog_is_inactive(self) -> None:
        catalog, _ = make_catalog(rows=[])
        await catalog.refresh()
        self.assertFalse(catalog.has_suppliers())
        self.assertFalse(catalog.match("Kapital").catalog_active)

    async def test_refresh_reloads_after_admin_change(self) -> None:
        catalog, store = make_catalog()
        await catalog.refresh()
        await catalog.refresh()
        self.assertEqual(store.loads, 1)
        store.rows.append({"id": 6, "name": "Новый", "code": "1", "aliases": []})
        catalog_events.bump(catalog_events.SUPPLIERS)
        await catalog.refresh()
        self.assertEqual(store.loads, 2)
        self.assertEqual(catalog.match("новый").exact.id, 6)

    async def test_search_by_prefix_and_code(self) -> None:
        catalog, _ = make_catalog()
        await catalog.refresh()
        self.assertEqual([s.id for s in catalog.search("ка")][:1], [3])
        self.assertEqual([s.id for s in catalog.search("29")], [1])
        self.assertEqual(len(catalog.search("")), 5)

    async def test_frequent_by_id_and_name(self) -> None:
        catalog, store = make_catalog(
            frequent_rows=[
                {"supplier_id": None, "supplier_name": "kapital", "uses": 2},
                {"supplier_id": 1, "supplier_name": "Dry fruit", "uses": 5},
                {"supplier_id": None, "supplier_name": "Unknown man", "uses": 9},
                {"supplier_id": 3, "supplier_name": "Kapital", "uses": 4},
            ]
        )
        frequent = await catalog.frequent("kitchen")
        self.assertEqual([s.id for s in frequent], [3, 1])
        await catalog.frequent("kitchen")
        self.assertEqual(store.frequent_calls, [("kitchen", 180)])
        self.assertEqual(await catalog.frequent(None), [])
        everything = await catalog.all_by_use("kitchen")
        self.assertEqual([s.id for s in everything][:2], [3, 1])
        self.assertEqual(len(everything), 5)

    async def test_remember_alias(self) -> None:
        catalog, store = make_catalog()
        await catalog.refresh()
        supplier = catalog.get(3)
        self.assertEqual(catalog.match("Капитал").exact.id, 3)  # Cyrillic spelling matches the Latin name
        await catalog.remember_alias(supplier, "Капитал бозор")
        self.assertEqual(store.aliases, [(3, "Капитал бозор", "bot_pick")])
        self.assertEqual(catalog.match("капитал бозор").exact.id, 3)
        await catalog.remember_alias(supplier, "Капитал")  # same as the name: nothing stored
        self.assertEqual(len(store.aliases), 1)


def supplier_state(**extra) -> FakeState:
    state = FakeState({"warehouse_slug": "kitchen", "photos": ["p1"], **extra})
    state.current_state = ArrivalStates.waiting_supplier
    return state


class ArrivalSupplierStepTests(unittest.IsolatedAsyncioTestCase):
    async def test_photos_done_shows_frequent_suppliers_and_search(self) -> None:
        catalog, _ = make_catalog(frequent_rows=[{"supplier_id": 2, "supplier_name": "Esse change", "uses": 3}])
        user = make_user()
        message = FakeMessage(from_user=user)
        callback = FakeCallback(data="arrival:photos_done", from_user=user, message=message)
        state = FakeState({"photos": ["p1"], "warehouse_slug": "kitchen"})

        await arrival_photos_done(callback, state, FakeDB(language="ru"), supplier_catalog=catalog)

        self.assertEqual(state.current_state, ArrivalStates.waiting_supplier)
        answer = message.answers[-1]
        self.assertEqual(answer["text"], t("supplier_prompt_catalog", "ru"))
        rows = button_rows(answer["reply_markup"])
        self.assertEqual(rows[0][0].callback_data, "arrival:sup:pick:2")
        self.assertIsNotNone(rows[-1][0].switch_inline_query_current_chat)

    async def test_empty_catalog_asks_to_contact_admin_and_takes_no_name(self) -> None:
        catalog, _ = make_catalog(rows=[])
        user = make_user()
        message = FakeMessage(from_user=user)
        callback = FakeCallback(data="arrival:photos_done", from_user=user, message=message)
        await arrival_photos_done(callback, FakeState({"photos": ["p1"]}), FakeDB(), supplier_catalog=catalog)
        self.assertEqual(message.answers[-1]["text"], t("supplier_catalog_unavailable", "uz"))
        self.assertIsNone(message.answers[-1]["reply_markup"])

        state = supplier_state()
        typed = FakeMessage("Бобо ака", from_user=user)
        await arrival_supplier(typed, state, FakeDB(), supplier_catalog=catalog)
        self.assertEqual(state.current_state, ArrivalStates.waiting_supplier)
        self.assertNotIn("supplier_name", state.data)
        self.assertEqual(typed.answers[-1]["text"], t("supplier_catalog_unavailable", "uz"))

    async def test_no_catalog_at_all_takes_no_name(self) -> None:
        state = supplier_state()
        typed = FakeMessage("Бобо", from_user=make_user())
        await arrival_supplier(typed, state, FakeDB())
        self.assertEqual(state.current_state, ArrivalStates.waiting_supplier)
        self.assertNotIn("supplier_name", state.data)
        self.assertEqual(typed.answers[-1]["text"], t("supplier_catalog_unavailable", "uz"))

    async def test_list_that_fails_to_load_still_offers_the_search(self) -> None:
        catalog, store = make_catalog()

        async def broken():
            raise RuntimeError("db down")

        store.list_active_suppliers = broken
        user = make_user()
        message = FakeMessage(from_user=user)
        callback = FakeCallback(data="arrival:photos_done", from_user=user, message=message)
        await arrival_photos_done(callback, FakeState({"photos": ["p1"]}), FakeDB(), supplier_catalog=catalog)
        self.assertEqual(message.answers[-1]["text"], t("supplier_prompt_catalog", "uz"))
        rows = button_rows(message.answers[-1]["reply_markup"])
        self.assertIsNotNone(rows[-1][0].switch_inline_query_current_chat)

    async def test_exact_name_goes_to_date(self) -> None:
        catalog, _ = make_catalog()
        state = supplier_state()
        message = FakeMessage("264", from_user=make_user())
        await arrival_supplier(message, state, FakeDB(language="ru"), supplier_catalog=catalog)
        self.assertEqual(state.current_state, ArrivalStates.waiting_date)
        self.assertEqual(
            {key: state.data[key] for key in ("supplier_name", "supplier_id", "supplier_code", "supplier_in_catalog")},
            {"supplier_name": "Kapital", "supplier_id": 3, "supplier_code": "264", "supplier_in_catalog": True},
        )
        texts = [answer["text"] for answer in message.answers]
        self.assertEqual(texts, [t("supplier_picked", "ru", name="Kapital"), t("date_prompt", "ru")])

    async def test_typo_suggests_then_pick_remembers_alias(self) -> None:
        catalog, store = make_catalog()
        state = supplier_state()
        user = make_user()
        message = FakeMessage("Kapitl", from_user=user)
        await arrival_supplier(message, state, FakeDB(language="ru"), supplier_catalog=catalog)

        self.assertEqual(state.current_state, ArrivalStates.waiting_supplier)
        self.assertEqual(message.answers[-1]["text"], t("supplier_not_found_suggest", "ru", text="Kapitl"))
        values = callback_values(message.answers[-1]["reply_markup"])
        self.assertEqual(values[0], "arrival:sup:pick:3")
        self.assertIn("arrival:sup:retype", values)
        self.assertNotIn("arrival:sup:unknown", values)

        reply = FakeMessage(from_user=user)
        callback = FakeCallback(data="arrival:sup:pick:3", from_user=user, message=reply)
        await arrival_supplier_button(callback, state, FakeDB(language="ru"), supplier_catalog=catalog)
        self.assertEqual(state.current_state, ArrivalStates.waiting_date)
        self.assertEqual(state.data["supplier_id"], 3)
        self.assertTrue(state.data["supplier_in_catalog"])
        self.assertEqual(store.aliases, [(3, "Kapitl", "bot_pick")])
        self.assertEqual(reply.answers[-1]["text"], t("date_prompt", "ru"))

    async def test_unknown_supplier_cannot_be_kept(self) -> None:
        catalog, _ = make_catalog()
        state = supplier_state()
        user = make_user()
        message = FakeMessage("Бобо ака", from_user=user)
        await arrival_supplier(message, state, FakeDB(), supplier_catalog=catalog)
        self.assertEqual(state.current_state, ArrivalStates.waiting_supplier)
        self.assertNotIn("arrival:sup:unknown", callback_values(message.answers[-1]["reply_markup"]))

        # A «➕ Нет в списке» button left in the chat history from before must not save anything.
        callback = FakeCallback(data="arrival:sup:unknown", from_user=user, message=FakeMessage(from_user=user))
        await arrival_supplier_button(callback, state, FakeDB(), supplier_catalog=catalog)
        self.assertEqual(state.current_state, ArrivalStates.waiting_supplier)
        self.assertTrue(callback.answers[-1]["show_alert"])
        self.assertNotIn("supplier_name", state.data)

    async def test_retype_asks_again(self) -> None:
        catalog, _ = make_catalog()
        state = supplier_state(pending_supplier_raw="Kapitl")
        user = make_user()
        reply = FakeMessage(from_user=user)
        callback = FakeCallback(data="arrival:sup:retype", from_user=user, message=reply)
        await arrival_supplier_button(callback, state, FakeDB(language="ru"), supplier_catalog=catalog)
        self.assertEqual(state.current_state, ArrivalStates.waiting_supplier)
        self.assertEqual(reply.answers[-1]["text"], t("supplier_prompt_catalog", "ru"))

    async def test_submit_passes_supplier_fields(self) -> None:
        service = FakeRequestService()
        state = FakeState(
            {
                "branch": "Mk5",
                "warehouse": "Кухня",
                "warehouse_slug": "kitchen",
                "date": "2026-12-09",
                "photos": ["p1"],
                "line_items": [{"product_name": "Помидор", "quantity": "5", "unit_price": "1000"}],
                "supplier_name": "Kapital",
                "supplier_id": 3,
                "supplier_code": "264",
                "supplier_in_catalog": True,
            }
        )
        await _submit_arrival(
            state=state, db=FakeDB(), request_service=service, from_user=make_user(), reply=FakeMessage(from_user=make_user())
        )
        self.assertEqual(len(service.calls), 1)
        call = service.calls[0]
        self.assertEqual(
            (call["supplier_name"], call["supplier_id"], call["supplier_code"], call["supplier_in_catalog"]),
            ("Kapital", 3, "264", True),
        )


class SupplierInlineSearchTests(unittest.IsolatedAsyncioTestCase):
    async def _inline(self, catalog, text=""):
        from app.bot.handlers.product_search import product_inline_search

        state = supplier_state()

        async def get_state():
            return state.current_state.state

        state.get_state = get_state
        answered: list = []

        async def answer(results, **kwargs):
            answered.extend(results)

        query = SimpleNamespace(query=text, offset="", from_user=make_user(), answer=answer)
        await product_inline_search(query, FakeDB(), state=state, supplier_catalog=catalog)
        return answered

    async def test_supplier_search_results(self) -> None:
        catalog, _ = make_catalog(frequent_rows=[{"supplier_id": 5, "supplier_name": "Ака Икром", "uses": 1}])
        results = await self._inline(catalog)
        self.assertEqual(results[0].id, "sup5")
        self.assertEqual(len(results), 5)

        results = await self._inline(catalog, "kapit")
        self.assertEqual(results[0].id, "sup3")
        self.assertEqual(results[0].input_message_content.message_text, "Kapital")
        self.assertEqual(results[0].description, "Код: 264")
        self.assertEqual(results[0].title, "Kapital")
        self.assertIsNone(results[0].thumbnail_url)

    async def test_supplier_icons_come_back_with_setting(self) -> None:
        from app.bot import picker_style
        from app.bot.supplier_picker import supplier_search_keyboard

        catalog, _ = make_catalog()
        supplier = (await self._inline(catalog, "kapit"))[0]
        self.assertFalse(supplier.title.startswith("🚚"))

        picker_style.configure(True)
        self.addCleanup(picker_style.configure, False)
        results = await self._inline(catalog, "kapit")
        self.assertEqual(results[0].title, "🚚 Kapital")
        self.assertEqual(results[0].input_message_content.message_text, "Kapital")
        markup = supplier_search_keyboard("ru", prefix="arrival", frequent=[catalog.get(3)])
        self.assertEqual(markup.inline_keyboard[0][0].text, "🚚 Kapital")

        picker_style.configure(False)
        markup = supplier_search_keyboard("ru", prefix="arrival", frequent=[catalog.get(3)])
        self.assertEqual(markup.inline_keyboard[0][0].text, "Kapital")


class ReportMarkTests(unittest.TestCase):
    def _caption(self, in_catalog):
        sender = ReportSender(bot=SimpleNamespace(), settings=SimpleNamespace(), db=SimpleNamespace())
        return sender._build_caption(
            {
                "operation_type": "arrival",
                "branch": "Mk5",
                "warehouse": "Кухня",
                "date": date(2026, 12, 9),
                "line_items": [],
                "supplier_name": "Бобо ака",
                "supplier_in_catalog": in_catalog,
            },
            {"name": "Test", "phone_number": "+998000000000"},
            photos_count=1,
        )

    def test_unknown_supplier_is_marked(self) -> None:
        self.assertIn("Бобо ака" + NOT_IN_CATALOG_MARK, self._caption(False))
        self.assertNotIn(NOT_IN_CATALOG_MARK, self._caption(True))
        self.assertNotIn(NOT_IN_CATALOG_MARK, self._caption(None))


if __name__ == "__main__":
    unittest.main()

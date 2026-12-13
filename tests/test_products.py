from __future__ import annotations

import unittest

from app.bot.handlers.act_razbora import (
    act_razbora_nomenclature_name,
    act_razbora_nomenclature_suggestion,
    act_razbora_product_name,
)
from app.bot.handlers.arrival import arrival_product_name, arrival_product_suggestion
from app.bot.i18n import t
from app.bot.product_picker import PENDING_RAW_KEY
from app.bot.states import ActRazboraStates, ArrivalStates
from app.core.product_text import extract_volume, normalize_product_name
from app.services.product_catalog import Product, ProductCatalog
from app.services.report_sender import NOT_IN_CATALOG_MARK, ReportSender
from tests.test_arrival import FakeCallback, FakeDB, FakeMessage, FakeState, make_user


def make_catalog(**kwargs) -> ProductCatalog:
    return ProductCatalog(
        products=[
            Product(id=1, name="Айсберг", warehouse_slug="kitchen", external_id="iiko-1", aliases=("Айсберк",)),
            Product(id=2, name="Помидор", warehouse_slug="kitchen", aliases=("Памидор",)),
            Product(id=3, name="Помидор черри", warehouse_slug="kitchen"),
            Product(id=4, name="Лолло росса", warehouse_slug="kitchen", aliases=("Лолороссо",)),
            Product(id=10, name="Водка New Uzbekistan 0.5 л", warehouse_slug="bar", volume=0.5),
            Product(id=11, name="Водка New Uzbekistan 0.7 л", warehouse_slug="bar", volume=0.7),
            Product(id=12, name="Fanta 1.5 л", warehouse_slug="bar", volume=1.5),
            Product(id=13, name="Fanta 0.5 л", warehouse_slug="bar", volume=0.5),
            Product(id=20, name="Ширбоз", warehouse_slug="meat", aliases=("Wirboz",)),
            Product(id=21, name="Куфталик", warehouse_slug="meat"),
        ],
        **kwargs,
    )


class ProductTextTests(unittest.TestCase):
    def test_volume_is_read_in_the_ways_people_write_it(self) -> None:
        self.assertEqual(extract_volume("Cola 1.5 l"), 1.5)
        self.assertEqual(extract_volume("чорток(05)"), 0.5)
        self.assertEqual(extract_volume("new uzb 07"), 0.7)
        self.assertEqual(extract_volume("Sprite 250 ml"), 0.25)
        self.assertEqual(extract_volume("Fanta 1L"), 1.0)
        self.assertEqual(extract_volume("tanbur 5-0.7"), 0.7)
        self.assertIsNone(extract_volume("Gold 12 elite"))
        self.assertIsNone(extract_volume("Ананас 12 шт"))

    def test_normalization_ignores_script_case_emoji_and_double_letters(self) -> None:
        self.assertEqual(normalize_product_name("Помидор🍅"), normalize_product_name("pomidor"))
        self.assertEqual(normalize_product_name("Wirboz"), normalize_product_name("Ширбоз"))
        self.assertEqual(normalize_product_name("Руккула"), normalize_product_name("Рукула"))
        self.assertEqual(normalize_product_name("Ку́к пийозча"), normalize_product_name("Кук пийозча"))


class ProductMatcherTests(unittest.TestCase):
    def test_exact_name_and_alias_match(self) -> None:
        catalog = make_catalog()
        self.assertEqual(catalog.match("айсберг", "kitchen").exact.id, 1)
        self.assertEqual(catalog.match("Айсберк", "kitchen").exact.id, 1)
        self.assertEqual(catalog.match("Wirboz", "meat").exact.id, 20)

    def test_typo_gets_suggestions(self) -> None:
        result = make_catalog().match("Помидо", "kitchen")
        self.assertIsNone(result.exact)
        self.assertEqual(result.suggestions[0].name, "Помидор")

    def test_volume_is_never_swapped(self) -> None:
        catalog = make_catalog()
        self.assertEqual(catalog.match("new uzb 0.5", "bar").suggestions[0].id, 10)
        self.assertNotIn(11, [p.id for p in catalog.match("New Uzbekistan 0,5", "bar").suggestions])
        self.assertEqual(catalog.match("Fanta 1.5 l", "bar").exact.id, 12)

    def test_other_warehouse_products_can_still_be_typed(self) -> None:
        # No lock: a kitchen arrival may take a bar product.
        catalog = make_catalog()
        self.assertEqual(catalog.match("Fanta 1.5 l", "kitchen").exact.id, 12)
        self.assertEqual({p.id for p in catalog.match("Fanta", "kitchen").suggestions}, {12, 13})
        self.assertEqual(catalog.match("помидор", "bar").exact.id, 2)

    def test_check_is_on_for_every_warehouse_once_there_are_products(self) -> None:
        self.assertTrue(make_catalog().match("Белизна", "supplies").catalog_active)
        self.assertFalse(ProductCatalog(products=[]).match("Белизна", "supplies").catalog_active)

    def test_typed_search_covers_all_warehouses_own_first(self) -> None:
        catalog = make_catalog()
        self.assertEqual([p.id for p in catalog.search("пом", "bar")][:2], [2, 3])
        both = ProductCatalog(products=[
            Product(id=1, name="Лимон", warehouse_slug=None),
            Product(id=2, name="Лимонад Fanta", warehouse_slug="bar"),
        ])
        self.assertEqual([p.id for p in both.search("лимон", "bar")], [2, 1])
        self.assertEqual([p.id for p in both.search("лимон", "kitchen")], [1, 2])

    def test_home_warehouse_is_guessed_from_the_name(self) -> None:
        catalog = ProductCatalog(products=[
            Product(id=1, name="Coca Cola (0,5)", warehouse_slug=None),
            Product(id=2, name="помидор", warehouse_slug=None),
            Product(id=3, name="Гардан ширбоз", warehouse_slug=None),
            Product(id=4, name="Контейнер (пена)", warehouse_slug=None),
            Product(id=5, name="Доставка", warehouse_slug=None),
            Product(id=6, name="Fanta (0,5)", warehouse_slug="kitchen"),
        ])
        homes = {p.id: catalog.home(p) for p in catalog.browse(None)}
        self.assertEqual(homes, {1: "bar", 2: "kitchen", 3: "meat", 4: "supplies", 5: None, 6: "kitchen"})

    def test_browse_lists_the_warehouse_then_homeless(self) -> None:
        catalog = ProductCatalog(products=[
            Product(id=1, name="Pepsi (0,5)", warehouse_slug=None),
            Product(id=2, name="Absolut (0,5)", warehouse_slug=None),
            Product(id=3, name="помидор", warehouse_slug=None),
            Product(id=4, name="Доставка", warehouse_slug=None),
        ])
        self.assertEqual([p.id for p in catalog.browse("bar")], [2, 1, 4])
        self.assertEqual([p.id for p in catalog.browse("kitchen")], [3, 4])
        self.assertEqual([p.id for p in catalog.search("", "bar")], [2, 1, 4])

    def test_live_search_starts_with_prefix_matches(self) -> None:
        names = [p.name for p in make_catalog().search("пом", "kitchen")]
        self.assertEqual(names[:2], ["Помидор", "Помидор черри"])


class ArrivalProductStepTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_product_goes_straight_to_quantity_with_catalog_name(self) -> None:
        state = FakeState({"warehouse_slug": "kitchen"})
        message = FakeMessage(text="Айсберк", from_user=make_user())

        await arrival_product_name(message, state, FakeDB(), catalog=make_catalog())

        self.assertIs(state.current_state, ArrivalStates.waiting_quantity)
        self.assertEqual(state.data["current_product_name"], "Айсберг")
        self.assertEqual(state.data["current_product_meta"]["product_id"], 1)
        self.assertEqual(state.data["current_product_meta"]["external_id"], "iiko-1")

    async def test_typo_asks_did_you_mean_and_pick_continues(self) -> None:
        user = make_user()
        catalog = make_catalog()
        state = FakeState({"warehouse_slug": "kitchen"})
        message = FakeMessage(text="Помидо", from_user=user)

        await arrival_product_name(message, state, FakeDB(), catalog=catalog)

        self.assertIsNone(state.current_state)
        self.assertEqual(message.answers[0]["text"], t("product_not_found_suggest", "uz", text="Помидо"))
        buttons = [row[0] for row in message.answers[0]["reply_markup"].inline_keyboard]
        self.assertEqual(buttons[0].text, "Помидор")
        self.assertEqual(buttons[0].callback_data, "arrival:prod:pick:2")
        self.assertEqual(state.data[PENDING_RAW_KEY], "Помидо")

        callback = FakeCallback(data="arrival:prod:pick:2", from_user=user, message=FakeMessage(from_user=user))
        await arrival_product_suggestion(callback, state, FakeDB(), catalog=catalog)

        self.assertIs(state.current_state, ArrivalStates.waiting_quantity)
        self.assertEqual(state.data["current_product_name"], "Помидор")
        self.assertEqual(state.data["current_product_meta"]["raw_name"], "Помидо")
        # The typo is remembered and matches exactly next time.
        self.assertEqual(catalog.match("Помидо", "kitchen").exact.id, 2)

    async def test_unknown_name_offers_no_not_in_list_button(self) -> None:
        state = FakeState({"warehouse_slug": "kitchen"})
        message = FakeMessage(text="Taxi puli", from_user=make_user())

        await arrival_product_name(message, state, FakeDB(language="ru"), catalog=make_catalog())

        self.assertNotIn("current_product_name", state.data)
        markup = message.answers[-1]["reply_markup"]
        callbacks = [button.callback_data for row in markup.inline_keyboard for button in row if button.callback_data]
        self.assertEqual(callbacks, ["arrival:prod:retype"])
        self.assertNotIn("➕", " ".join(button.text for row in markup.inline_keyboard for button in row))

    async def test_old_not_in_list_button_is_refused(self) -> None:
        # A «➕ Нет в списке» button left in the chat history from before must not save anything.
        user = make_user()
        state = FakeState({"warehouse_slug": "kitchen", PENDING_RAW_KEY: "Taxi puli"})
        callback = FakeCallback(data="arrival:prod:unknown", from_user=user, message=FakeMessage(from_user=user))

        await arrival_product_suggestion(callback, state, FakeDB(), catalog=make_catalog())

        self.assertTrue(callback.answers[0]["show_alert"])
        self.assertNotIn("current_product_name", state.data)

    def test_old_records_outside_the_list_are_still_marked(self) -> None:
        items = ReportSender._extract_line_items(
            {"line_items": [{"product_name": "Taxi puli", "quantity": "1", "unit_price": "30000", "in_catalog": False}]}
        )
        self.assertIn(NOT_IN_CATALOG_MARK, ReportSender._format_line_item(items[0]))

    async def test_retype_asks_for_the_name_again(self) -> None:
        user = make_user()
        state = FakeState({"warehouse_slug": "kitchen", PENDING_RAW_KEY: "xyz"})
        reply = FakeMessage(from_user=user)
        callback = FakeCallback(data="arrival:prod:retype", from_user=user, message=reply)

        await arrival_product_suggestion(callback, state, FakeDB(), catalog=make_catalog())

        self.assertEqual(reply.answers[0]["text"], t("product_name_prompt", "uz"))
        self.assertIsNone(state.data[PENDING_RAW_KEY])

    async def test_without_a_product_list_nothing_is_accepted(self) -> None:
        for catalog in (None, ProductCatalog(products=[])):
            state = FakeState({"warehouse_slug": "kitchen"})
            message = FakeMessage(text="ширбоз", from_user=make_user())
            await arrival_product_name(message, state, FakeDB(language="ru"), catalog=catalog)
            self.assertNotIn("current_product_name", state.data)
            self.assertIsNone(state.current_state)
            self.assertEqual(message.answers[-1]["text"], t("product_catalog_unavailable", "ru"))


class ActRazboraProductStepTests(unittest.IsolatedAsyncioTestCase):
    async def test_main_product_without_a_product_list_is_refused(self) -> None:
        state = FakeState({})
        message = FakeMessage(text="Qo'y go'shti", from_user=make_user())
        await act_razbora_product_name(message, state, FakeDB(), catalog=ProductCatalog(products=[]))
        self.assertNotIn("product_name", state.data)
        self.assertEqual(message.answers[-1]["text"], t("product_catalog_unavailable", "uz"))

    async def test_old_not_in_list_button_is_refused_for_nomenclature(self) -> None:
        user = make_user()
        state = FakeState({"quantity": "50", "line_items": [], PENDING_RAW_KEY: "Taxi puli"})
        callback = FakeCallback(data="act_razbora:nom:prod:unknown", from_user=user, message=FakeMessage(from_user=user))

        await act_razbora_nomenclature_suggestion(callback, state, FakeDB(), catalog=make_catalog())

        self.assertTrue(callback.answers[0]["show_alert"])
        self.assertNotIn("current_nomenclature_name", state.data)

    async def test_nomenclature_typo_suggests_meat_products(self) -> None:
        user = make_user()
        catalog = make_catalog()
        state = FakeState({"quantity": "50", "line_items": []})
        message = FakeMessage(text="Куфтелик", from_user=user)

        await act_razbora_nomenclature_name(message, state, FakeDB(), catalog=catalog)

        first = message.answers[0]["reply_markup"].inline_keyboard[0][0]
        self.assertEqual(first.text, "Куфталик")
        self.assertEqual(first.callback_data, "act_razbora:nom:prod:pick:21")

        callback = FakeCallback(data=first.callback_data, from_user=user, message=FakeMessage(from_user=user))
        await act_razbora_nomenclature_suggestion(callback, state, FakeDB(), catalog=catalog)

        self.assertIs(state.current_state, ActRazboraStates.waiting_nomenclature_quantity)
        self.assertEqual(state.data["current_nomenclature_name"], "Куфталик")


class IikoCatalogTests(unittest.TestCase):
    def test_products_without_warehouse_apply_everywhere(self) -> None:
        catalog = ProductCatalog(
            products=[Product(id=1, name="помидор", warehouse_slug=None), Product(id=2, name="Fanta (0,5)", warehouse_slug=None)]
        )
        self.assertTrue(catalog.has_products("kitchen"))
        result = catalog.match("помидо", "kitchen")
        self.assertTrue(result.catalog_active)
        self.assertEqual([p.name for p in result.suggestions][:1], ["помидор"])

    def test_iiko_two_row_header_is_read(self) -> None:
        import csv
        import tempfile
        from pathlib import Path

        from app.tools.import_products import read_rows

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nom.csv"
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Товар", "", "", "Ед. изм.", "Остаток фактический"])
                writer.writerow(["Код", "Наименование", "", "", ""])
                writer.writerow(["01927", "Bagizagan Isabella", "", "шт", ""])
                writer.writerow(["", "", "", "", ""])
            rows = read_rows(path)
        self.assertEqual(rows, [{"code": "01927", "name": "Bagizagan Isabella", "unit": "шт"}])


class UnitTests(unittest.IsolatedAsyncioTestCase):
    def test_parse_quantity_by_unit(self) -> None:
        from app.core.units import parse_quantity, unit_label

        self.assertEqual(parse_quantity("12,5 kg", "кг"), ("12.5", None))
        self.assertEqual(parse_quantity("10 ta", "шт"), ("10", None))
        self.assertEqual(parse_quantity("1 000", "шт"), ("1 000", None))
        self.assertEqual(parse_quantity("1.5", "шт"), (None, "whole"))
        self.assertEqual(parse_quantity("abc", "кг"), (None, "numeric"))
        self.assertEqual(parse_quantity("7.5", None), ("7.5", None))
        self.assertEqual(unit_label("шт", "uz"), "dona")
        self.assertEqual(unit_label("кг", "ru"), "кг")

    async def test_arrival_asks_quantity_in_product_unit(self) -> None:
        from app.bot.handlers.arrival import arrival_quantity

        catalog = ProductCatalog(
            products=[
                Product(id=1, name="Fanta (0,5)", warehouse_slug=None, unit="шт"),
                Product(id=2, name="помидор", warehouse_slug=None, unit="кг"),
            ]
        )
        user = make_user()
        state = FakeState({"warehouse_slug": "bar"})
        message = FakeMessage(text="fanta 0.5", from_user=user)
        await arrival_product_name(message, state, FakeDB(), catalog=catalog)

        self.assertEqual(state.data["current_product_meta"]["unit"], "шт")
        self.assertIn("dona", message.answers[-1]["text"])

        fraction = FakeMessage(text="2.5", from_user=user)
        await arrival_quantity(fraction, state, FakeDB())
        self.assertIs(state.current_state, ArrivalStates.waiting_quantity)
        self.assertEqual(fraction.answers[0]["text"], t("quantity_whole_only", "uz", unit="dona"))

        whole = FakeMessage(text="24 ta", from_user=user)
        await arrival_quantity(whole, state, FakeDB())
        self.assertIs(state.current_state, ArrivalStates.waiting_unit_price)
        self.assertEqual(state.data["current_quantity"], "24")
        self.assertEqual(whole.answers[0]["text"], t("unit_price_prompt_unit", "uz", unit="dona"))


class FakeFrequentStore:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows
        self.calls: list[tuple] = []

    async def list_active_products(self) -> list[dict]:
        return []

    async def add_product_alias(self, **kwargs) -> None:
        return None

    async def list_frequent_line_items(self, warehouse_slug: str, days: int = 120, limit: int = 300) -> list[dict]:
        self.calls.append((warehouse_slug, days))
        return self.rows


def make_frequent_catalog(rows: list[dict]) -> tuple[ProductCatalog, FakeFrequentStore]:
    store = FakeFrequentStore(rows)
    catalog = make_catalog()
    catalog._store = store
    return catalog, store


KITCHEN_USES = [
    {"product_name": "Помидор", "product_id": "2", "uses": 3},
    {"product_name": "памидор", "product_id": None, "uses": 4},  # old item without an id: matched by alias
    {"product_name": "Айсберг", "product_id": "1", "uses": 5},
    {"product_name": "Что-то старое", "product_id": None, "uses": 50},  # not in the catalog
    {"product_name": "Fanta 0.5 л", "product_id": "13", "uses": 90},  # another warehouse
]


class FrequentProductTests(unittest.IsolatedAsyncioTestCase):
    async def test_frequent_sums_uses_per_product_and_caches(self) -> None:
        catalog, store = make_frequent_catalog(KITCHEN_USES)

        frequent = await catalog.frequent("kitchen")
        self.assertEqual([product.id for product in frequent], [2, 1])

        await catalog.frequent("kitchen", limit=1)
        self.assertEqual(len(store.calls), 1)
        self.assertEqual(store.calls[0], ("kitchen", 120))

    async def test_frequent_is_empty_without_store_or_data(self) -> None:
        self.assertEqual(await make_catalog().frequent("kitchen"), [])
        catalog, _ = make_frequent_catalog([])
        self.assertEqual(await catalog.frequent("kitchen"), [])
        self.assertEqual(await catalog.frequent(None), [])

    async def test_empty_inline_query_shows_frequent_first(self) -> None:
        from types import SimpleNamespace

        from app.bot.handlers.product_search import product_inline_search

        catalog, _ = make_frequent_catalog(KITCHEN_USES)
        state = FakeState({"warehouse_slug": "kitchen"})
        state.current_state = ArrivalStates.waiting_product_name.state

        async def get_state():
            return state.current_state

        state.get_state = get_state
        answered: list = []

        async def answer(results, **kwargs):
            answered.extend(results)

        query = SimpleNamespace(query="", from_user=make_user(), answer=answer)
        await product_inline_search(query, FakeDB(), catalog=catalog, state=state)
        self.assertEqual([result.id for result in answered], ["2", "1", "4", "3"])

    async def _inline(self, catalog, warehouse, text="", offset="", settings=None):
        from types import SimpleNamespace

        from app.bot.handlers.product_search import product_inline_search

        state = FakeState({"warehouse_slug": warehouse})
        state.current_state = ArrivalStates.waiting_product_name.state

        async def get_state():
            return state.current_state

        state.get_state = get_state
        calls: list = []

        async def answer(results, **kwargs):
            calls.append((results, kwargs))

        query = SimpleNamespace(query=text, offset=offset, from_user=make_user(), answer=answer)
        await product_inline_search(query, FakeDB(), catalog=catalog, state=state, settings=settings)
        return calls[0]

    async def test_inline_list_is_paged_by_50(self) -> None:
        catalog = ProductCatalog(products=[
            Product(id=i, name=f"Pepsi {i:03d}", warehouse_slug="bar") for i in range(1, 121)
        ] + [Product(id=500, name="помидор", warehouse_slug="kitchen")])
        results, kwargs = await self._inline(catalog, "bar")
        self.assertEqual(len(results), 50)
        self.assertEqual(kwargs["next_offset"], "50")
        results, kwargs = await self._inline(catalog, "bar", offset="100")
        self.assertEqual([r.id for r in results][-1], "120")
        self.assertEqual(kwargs["next_offset"], "")
        self.assertNotIn("500", [r.id for r in results])

    async def test_inline_typed_search_finds_other_warehouse_with_home_label(self) -> None:
        results, _ = await self._inline(make_catalog(), "bar", text="помидор")
        self.assertEqual(results[0].id, "2")
        self.assertIn("Кухня", results[0].description)

    async def test_inline_results_are_plain_names_by_default(self) -> None:
        results, _ = await self._inline(make_catalog(), "kitchen", text="помидор")
        self.assertEqual(results[0].title, "Помидор")
        self.assertIsNone(results[0].thumbnail_url)
        self.assertEqual(results[0].input_message_content.message_text, "Помидор")
        self.assertTrue(results[0].description)

    async def test_inline_thumbnail_uses_drawn_picture_with_public_url(self) -> None:
        from types import SimpleNamespace

        from app.bot import picker_style

        picker_style.configure(True)
        self.addCleanup(picker_style.configure, False)
        settings = SimpleNamespace(public_base_url="https://bot.example.com/")
        results, _ = await self._inline(make_catalog(), "kitchen", text="помидор", settings=settings)
        self.assertEqual(results[0].thumbnail_url, "https://bot.example.com/static/product-icons/tomato.png")
        results, _ = await self._inline(make_catalog(), "kitchen", text="помидор")
        self.assertIn("twemoji", results[0].thumbnail_url)
        self.assertEqual(results[0].title, "🥬 Помидор")

    async def test_arrival_prompt_offers_frequent_buttons_and_pick_works_without_typed_text(self) -> None:
        from app.bot.handlers.arrival import arrival_add_more_item

        catalog, _ = make_frequent_catalog(KITCHEN_USES)
        user = make_user()
        state = FakeState({"warehouse_slug": "kitchen", "line_items": []})
        message = FakeMessage(from_user=user)
        await arrival_add_more_item(
            FakeCallback(data="arrival:add_more", from_user=user, message=message), state, FakeDB(), catalog=catalog
        )

        rows = message.answers[-1]["reply_markup"].inline_keyboard
        self.assertEqual(rows[0][0].callback_data, "arrival:prod:pick:2")
        self.assertIn("Помидор", rows[0][0].text)
        self.assertEqual(rows[1][0].callback_data, "arrival:prod:pick:1")
        self.assertIsNotNone(rows[-1][0].switch_inline_query_current_chat)

        reply = FakeMessage(from_user=user)
        await arrival_product_suggestion(
            FakeCallback(data="arrival:prod:pick:2", from_user=user, message=reply), state, FakeDB(), catalog=catalog
        )
        self.assertIs(state.current_state, ArrivalStates.waiting_quantity)
        self.assertEqual(state.data["current_product_name"], "Помидор")
        self.assertNotIn("raw_name", state.data["current_product_meta"] or {})

    async def test_act_razbora_nomenclature_prompt_offers_meat_products(self) -> None:
        from app.bot.handlers.act_razbora import act_razbora_add_nomenclature

        catalog, store = make_frequent_catalog([{"product_name": "Куфталик", "product_id": "21", "uses": 2}])
        user = make_user()
        state = FakeState({"product_name": "Туша", "quantity": "100", "line_items": []})
        message = FakeMessage(from_user=user)
        await act_razbora_add_nomenclature(
            FakeCallback(data="act_razbora:add_more", from_user=user, message=message), state, FakeDB(), catalog=catalog
        )
        self.assertEqual(store.calls[0][0], "meat")
        rows = message.answers[-1]["reply_markup"].inline_keyboard
        self.assertEqual(rows[0][0].callback_data, "act_razbora:nom:prod:pick:21")

        await act_razbora_nomenclature_suggestion(
            FakeCallback(data="act_razbora:nom:prod:pick:21", from_user=user, message=FakeMessage(from_user=user)),
            state,
            FakeDB(),
            catalog=catalog,
        )
        self.assertIs(state.current_state, ActRazboraStates.waiting_nomenclature_quantity)
        self.assertEqual(state.data["current_nomenclature_name"], "Куфталик")


class QuantityPriceTests(unittest.IsolatedAsyncioTestCase):
    def test_split_quantity_price(self) -> None:
        from app.bot.handlers.arrival import split_quantity_price

        self.assertEqual(split_quantity_price("12.5*14000"), ("12.5", "14000"))
        self.assertEqual(split_quantity_price("12.5 x 14 000"), ("12.5", "14 000"))
        self.assertEqual(split_quantity_price("3 dona × 5000"), ("3 dona", "5000"))
        self.assertEqual(split_quantity_price("140 000"), ("140 000", None))

    async def _quantity(self, text: str, unit: str = "кг") -> tuple[FakeState, FakeMessage]:
        from app.bot.handlers.arrival import arrival_quantity

        state = FakeState(
            {
                "line_items": [],
                "current_product_name": "Помидор",
                "current_product_meta": {"product_id": 2, "in_catalog": True, "unit": unit},
            }
        )
        message = FakeMessage(text=text, from_user=make_user())
        await arrival_quantity(message, state, FakeDB())
        return state, message

    async def test_quantity_and_price_in_one_line_saves_the_item(self) -> None:
        state, message = await self._quantity("12.5 kg * 14000")
        self.assertIs(state.current_state, ArrivalStates.confirming_items)
        item = state.data["line_items"][0]
        self.assertEqual(item["product_name"], "Помидор")
        self.assertEqual(item["quantity"], "12.5")
        self.assertEqual(item["unit_price"], "14 000")
        self.assertEqual(item["product_id"], 2)
        self.assertIsNone(state.data["current_quantity"])
        self.assertEqual(len(message.answers), 1)

    async def test_bad_price_or_fraction_is_refused(self) -> None:
        state, message = await self._quantity("12.5*abc")
        self.assertEqual(message.answers[0]["text"], t("unit_price_numeric_invalid", "uz"))
        self.assertEqual(state.data["line_items"], [])

        state, message = await self._quantity("2.5 x 5000", unit="шт")
        self.assertEqual(message.answers[0]["text"], t("quantity_whole_only", "uz", unit="dona"))

    async def test_space_is_not_a_separator(self) -> None:
        state, _ = await self._quantity("140 000")
        self.assertIs(state.current_state, ArrivalStates.waiting_unit_price)
        self.assertEqual(state.data["current_quantity"], "140 000")

    def test_quantity_prompt_shows_the_one_line_hint(self) -> None:
        self.assertIn("12.5*14000", t("quantity_prompt_unit", "uz", unit="kg", example="12.5"))


class SimplerScreensTests(unittest.IsolatedAsyncioTestCase):
    async def test_arrival_items_done_keeps_the_items_list(self) -> None:
        from app.bot.handlers.arrival import arrival_items_done

        user = make_user()
        message = FakeMessage(from_user=user)
        await arrival_items_done(
            FakeCallback(data="arrival:items_done", from_user=user, message=message), FakeState(), FakeDB()
        )
        self.assertFalse(message.deleted)
        self.assertTrue(message.markup_removed)
        self.assertEqual(message.answers[0]["text"], t("arrival_photo_prompt", "uz"))

    async def test_act_razbora_items_done_keeps_the_items_list(self) -> None:
        from app.bot.handlers.act_razbora import act_razbora_finalize

        user = make_user()
        message = FakeMessage(from_user=user)
        state = FakeState({"product_name": "Туша", "quantity": "100", "line_items": []})
        await act_razbora_finalize(
            FakeCallback(data="act_razbora:items_done", from_user=user, message=message), state, FakeDB(), None
        )
        self.assertFalse(message.deleted)
        self.assertTrue(message.markup_removed)
        self.assertEqual(message.answers[0]["text"], t("date_prompt", "uz"))

    def test_start_keyboard_hides_after_use(self) -> None:
        from app.bot.keyboards import start_entry_keyboard

        keyboard = start_entry_keyboard("uz")
        self.assertTrue(keyboard.one_time_keyboard)
        self.assertFalse(keyboard.is_persistent)


class ProductIconTests(unittest.TestCase):
    def test_icons_follow_product_names(self) -> None:
        from app.core.product_icons import product_icon

        cases = {
            "Tuborg (баночное)": "🍺",
            "Chivas 12 (0.75)": "🥃",
            "Saperavi": "🍷",
            "Coca Cola (0,5)": "🥤",
            "Kent 4": "🚬",
            "помидор": "🥬",
            "анжир": "🍎",
            "Гардан ширбоз": "🥩",
            "судак": "🐟",
            "сыр пармезан": "🧀",
            "соль кристал": "🧂",
            "Черный контейнер (салат)": "📦",
            "Ош-персонал": "🍱",
        }
        for name, emoji in cases.items():
            with self.subTest(name=name):
                self.assertEqual(product_icon(name).emoji, emoji)

    def test_thumbnail_url_drops_variation_selector(self) -> None:
        from app.core.product_icons import ProductIcon

        self.assertTrue(ProductIcon("x", "🍽️").thumbnail_url.endswith("/1f37d.png"))

    def test_pictures_follow_product_names(self) -> None:
        from app.core.product_icons import product_icon

        cases = {
            "помидор": "tomato",
            "Chivas 12 (0.75)": "whisky",
            "Hennessy V.S (0.5)": "cognac",
            "Coca Cola (0.25) бан.": "can",
            "Bonaqua (1 L)": "water",
            "Red bull (0,25)": "energy",
            "Сазан (Тудакуль)": "fish",
            "бройлер для персонала": "chicken",
            "Кумир (кг)": "box",
        }
        for name, image in cases.items():
            with self.subTest(name=name):
                self.assertEqual(product_icon(name).image, image)

    def test_home_warehouse_mapping(self) -> None:
        from app.core.product_icons import product_home_warehouse

        self.assertEqual(product_home_warehouse("Kent 4"), "bar")
        self.assertEqual(product_home_warehouse("лёд"), "bar")
        self.assertEqual(product_home_warehouse("сыр пармезан"), "kitchen")
        self.assertEqual(product_home_warehouse("Шашлык ширбоз"), "meat")
        self.assertEqual(product_home_warehouse("Фольга"), "supplies")
        self.assertIsNone(product_home_warehouse("Доставка"))
        self.assertEqual(product_home_warehouse("Kent 4", warehouse_slug="kitchen"), "kitchen")

    def test_picture_url_needs_a_public_base(self) -> None:
        from app.core.product_icons import product_icon

        icon = product_icon("помидор")
        self.assertEqual(icon.picture_url("https://x.uz"), "https://x.uz/static/product-icons/tomato.png")
        self.assertEqual(icon.picture_url(None), icon.thumbnail_url)
        self.assertEqual(icon.picture_url(""), icon.thumbnail_url)

    def test_every_picture_type_is_drawn_and_rendered(self) -> None:
        from pathlib import Path

        from app.core.product_icons import PICTURE_TYPES
        from app.tools.product_icon_art import ART

        root = Path(__file__).resolve().parents[1] / "app" / "static" / "product-icons"
        for name in PICTURE_TYPES:
            with self.subTest(name=name):
                self.assertIn(name, ART)
                self.assertTrue((root / "svg" / f"{name}.svg").exists())
                self.assertTrue((root / "png" / f"{name}.png").exists())

    def test_api_serves_the_pictures(self) -> None:
        from app.api.app import create_api_app
        from app.config import Settings

        settings = Settings(_env_file=None, BOT_TOKEN="1:test", DATABASE_URL="postgresql://localhost/sardoba_test")
        routes = {getattr(route, "path", None) for route in create_api_app(settings).routes}
        self.assertIn("/static/product-icons", routes)


if __name__ == "__main__":
    unittest.main()

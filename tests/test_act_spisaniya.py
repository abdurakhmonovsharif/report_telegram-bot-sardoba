from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from app.api.routes.operations import _format_line_items_summary
from app.bot.handlers import act_spisaniya as flow
from app.bot.handlers.start import _normalize_operation_group_target
from app.bot.i18n import t
from app.bot.keyboards import main_menu_keyboard
from app.bot.states import ActSpisaniyaStates
from app.core.dates import tashkent_today
from app.core.writeoff import WRITEOFF_WAREHOUSES, writeoff_warehouses
from app.db.database import _normalize_request_line_items, _request_code
from app.services.product_catalog import Product, ProductCatalog
from app.services.report_sender import MAX_MESSAGE_LENGTH, ReportSender
from app.services.request_service import ReportDeliveryError

ROOT = Path(__file__).resolve().parents[1]
USER = SimpleNamespace(id=101, full_name="Test User", first_name="Test", last_name="User", username="test")


class FakeState:
    def __init__(self, data: dict | None = None) -> None:
        self.data = dict(data or {})
        self.current_state = None

    async def get_data(self) -> dict:
        return dict(self.data)

    async def update_data(self, **kwargs) -> None:
        self.data.update(kwargs)

    async def set_state(self, state) -> None:
        self.current_state = state

    async def clear(self) -> None:
        self.data = {}
        self.current_state = None


class FakeMessage:
    def __init__(self, text: str | None = None, photo=None) -> None:
        self.text = text
        self.photo = photo
        self.from_user = USER
        self.answers: list[dict] = []

    async def answer(self, text: str, reply_markup=None) -> None:
        self.answers.append({"text": text, "reply_markup": reply_markup})

    async def delete(self) -> None:
        pass

    async def edit_reply_markup(self, reply_markup=None) -> None:
        pass

    def button_texts(self) -> list[str]:
        markup = self.answers[-1]["reply_markup"]
        return [button.text for row in markup.inline_keyboard for button in row]


class FakeCallback:
    def __init__(self, data: str) -> None:
        self.data = data
        self.from_user = USER
        self.message = FakeMessage()
        self.answers: list[dict] = []

    async def answer(self, text: str | None = None, show_alert: bool = False) -> None:
        self.answers.append({"text": text, "show_alert": show_alert})


class FakeDB:
    def __init__(self, branch_slug: str = "geofizika", is_active: bool = True) -> None:
        self.branch = {"id": 1, "slug": branch_slug, "bot_name": "Geofizika", "is_active": is_active}

    async def upsert_user(self, telegram_id: int, name: str, **kwargs) -> dict:
        return {"id": 1, "telegram_id": telegram_id, "name": name, "language": "ru"}

    async def get_branch_by_id(self, branch_id: int) -> dict | None:
        return self.branch if branch_id == 1 else None

    async def list_bot_branches(self) -> list[dict]:
        return [self.branch]


class FakeRequestService:
    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[dict] = []
        self.error = error

    async def finalize_request(self, **kwargs) -> dict:
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return {"id": 77}


class FakeBot:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send_message(self, *, chat_id: int, text: str) -> None:
        self.sent.append({"kind": "message", "chat_id": chat_id, "text": text})

    async def send_photo(self, *, chat_id: int, photo: str, caption: str | None) -> None:
        self.sent.append({"kind": "photo", "chat_id": chat_id, "text": caption})

    async def send_media_group(self, *, chat_id: int, media: list) -> None:
        self.sent.append({"kind": "album", "chat_id": chat_id, "text": media[0].caption})


class FakeReportDB:
    async def get_operation_group_binding(self, operation_type: str) -> dict | None:
        return {"act_razbora": {"group_chat_id": -1}, "act_spisaniya": {"group_chat_id": -2}}.get(operation_type)


def catalog() -> ProductCatalog:
    return ProductCatalog(products=[Product(id=1, name="Помидор", warehouse_slug="kitchen", unit="kg")])


def ready_draft() -> dict:
    return {
        "branch": "Geofizika",
        "branch_id": 1,
        "branch_slug": "geofizika",
        "warehouse": "Mangal",
        "line_items": [{"product_name": "Помидор", "quantity": "2.5", "unit": "kg"}],
        "photos": [{"telegram_file_id": "p1"}],
        "request_date": "2026-12-20",
    }


class WriteoffWarehouseTests(unittest.TestCase):
    def test_branch_lists_follow_the_request(self) -> None:
        for slug in ("severniy", "gijdivon", "mk5"):
            self.assertEqual([w.name for w in writeoff_warehouses(slug)], ["Bar", "Kuxnya", "Sredstva"])
        self.assertEqual(
            [w.name for w in writeoff_warehouses("geofizika")],
            ["Podval", "Bar", "Sredstva", "Non", "Nonvoyxona", "Perviy", "Samsa", "Xolodniy", "Mangal", "Vagurixona"],
        )

    def test_every_listed_branch_exists_in_the_seed(self) -> None:
        seed = (ROOT / "app/db/migrations/001_core_platform.sql").read_text()
        for slug in WRITEOFF_WAREHOUSES:
            self.assertIn(f"'{slug}'", seed)


class WiringTests(unittest.TestCase):
    def test_menu_has_the_operation(self) -> None:
        callbacks = [b.callback_data for row in main_menu_keyboard("ru").inline_keyboard for b in row]
        self.assertIn("menu:act_spisaniya", callbacks)

    def test_setgroup_aliases(self) -> None:
        for alias in ("aktspisaniya", "akt-spisaniya", "act_spisaniya", "списание"):
            self.assertEqual(_normalize_operation_group_target(alias), "act_spisaniya")
        self.assertEqual(_normalize_operation_group_target("aktrazbora"), "act_razbora")

    def test_request_code_prefixes(self) -> None:
        created = datetime(2026, 12, 27, tzinfo=timezone.utc)
        for operation, code in (("arrival", "PRI"), ("act_razbora", "AKT"), ("act_spisaniya", "SPS")):
            self.assertEqual(
                _request_code(operation_type=operation, request_id=5, created_at=created), f"{code}-20261227-000005"
            )

    def test_unit_is_kept_when_saving(self) -> None:
        self.assertEqual(_normalize_request_line_items(ready_draft()["line_items"])[0]["unit"], "kg")

    def test_startup_schema_does_not_drop_the_new_type(self) -> None:
        # schema.sql runs on every start, before the migrations.
        for name in ("schema.sql", "migrations/012_act_spisaniya_operation.sql"):
            sql = (ROOT / "app/db" / name).read_text()
            self.assertIn("'arrival', 'act_razbora', 'act_spisaniya'", sql, name)
            self.assertIn("('act_razbora', 'act_spisaniya')", sql, name)


class FlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_flow_reaches_request_service(self) -> None:
        state, db, service, products = FakeState(), FakeDB(), FakeRequestService(), catalog()

        callback = FakeCallback("act_spisaniya:branch:1")
        await flow.act_spisaniya_branch(callback, state, db)
        self.assertIs(state.current_state, ActSpisaniyaStates.selecting_warehouse)
        self.assertEqual(callback.message.button_texts()[:2], ["Podval", "Bar"])

        await flow.act_spisaniya_warehouse(FakeCallback("act_spisaniya:warehouse:8"), state, db, products)
        self.assertIs(state.current_state, ActSpisaniyaStates.waiting_product_name)
        self.assertEqual(state.data["warehouse"], "Mangal")

        await flow.act_spisaniya_product_name(FakeMessage("Помидор"), state, db, products)
        self.assertIs(state.current_state, ActSpisaniyaStates.waiting_quantity)

        await flow.act_spisaniya_quantity(FakeMessage("2,5"), state, db)
        self.assertIs(state.current_state, ActSpisaniyaStates.confirming_items)

        await flow.act_spisaniya_items_done(FakeCallback("act_spisaniya:items_done"), state, db)
        photo = SimpleNamespace(file_id="p1", file_unique_id="u1", width=1, height=1, file_size=1)
        await flow.act_spisaniya_photo(FakeMessage(photo=[photo]), state, db)
        await flow.act_spisaniya_photos_done(FakeCallback("act_spisaniya:photos_done"), state, db)
        self.assertIs(state.current_state, ActSpisaniyaStates.waiting_date)

        today = tashkent_today()
        await flow.act_spisaniya_date_button(FakeCallback(f"act_spisaniya:date:{today}"), state, db)
        self.assertIs(state.current_state, ActSpisaniyaStates.waiting_reason)

        await flow.act_spisaniya_reason(FakeMessage("испортился"), state, db, service)
        self.assertEqual(len(service.calls), 1)
        call = service.calls[0]
        self.assertEqual(call["operation_type"], "act_spisaniya")
        self.assertEqual((call["branch"], call["warehouse"], call["warehouse_id"]), ("Geofizika", "Mangal", None))
        self.assertEqual(call["request_date"], today)
        self.assertEqual(call["comment"], "испортился")
        self.assertEqual(call["line_items"][0]["quantity"], "2.5")
        self.assertEqual(call["line_items"][0]["unit"], "kg")
        self.assertEqual(state.data, {})

    async def test_inactive_branch_and_unknown_warehouse_are_refused(self) -> None:
        state = FakeState({"branch_slug": "mk5"})
        await flow.act_spisaniya_branch(FakeCallback("act_spisaniya:branch:1"), state, FakeDB(is_active=False))
        await flow.act_spisaniya_warehouse(FakeCallback("act_spisaniya:warehouse:3"), state, FakeDB())
        self.assertIsNone(state.current_state)
        self.assertNotIn("warehouse", state.data)

    async def test_zero_and_text_quantity_are_refused(self) -> None:
        for text in ("0", "0,00", "много", "-2"):
            state = FakeState({"current_product_name": "Помидор", "current_product_meta": {"unit": "kg"}})
            await flow.act_spisaniya_quantity(FakeMessage(text), state, FakeDB())
            self.assertNotIn("line_items", state.data, text)
            self.assertIsNone(state.current_state)

    async def test_photo_is_required(self) -> None:
        state = FakeState({"photos": []})
        callback = FakeCallback("act_spisaniya:photos_done")
        await flow.act_spisaniya_photos_done(callback, state, FakeDB())
        self.assertTrue(callback.answers[0]["show_alert"])
        self.assertIsNone(state.current_state)

    async def test_back_to_quantity_reopens_the_last_product(self) -> None:
        state = FakeState(ready_draft())
        await flow.act_spisaniya_back_to_quantity(FakeCallback("act_spisaniya:back:quantity"), state, FakeDB())
        self.assertEqual(state.data["line_items"], [])
        self.assertEqual(state.data["current_product_name"], "Помидор")
        await flow.act_spisaniya_quantity(FakeMessage("3"), state, FakeDB())
        self.assertEqual(len(state.data["line_items"]), 1)
        self.assertEqual(state.data["line_items"][0]["quantity"], "3")

    async def test_future_date_is_refused_typed_and_by_button(self) -> None:
        tomorrow = tashkent_today() + timedelta(days=1)
        state = FakeState()
        await flow.act_spisaniya_date(FakeMessage(f"{tomorrow:%d.%m.%Y}"), state, FakeDB())
        self.assertNotIn("request_date", state.data)
        await flow.act_spisaniya_date_button(FakeCallback(f"act_spisaniya:date:{tomorrow}"), state, FakeDB())
        self.assertNotIn("request_date", state.data)

    async def test_too_long_reason_is_asked_again(self) -> None:
        state, service = FakeState(ready_draft()), FakeRequestService()
        await flow.act_spisaniya_reason(FakeMessage("я" * 501), state, FakeDB(), service)
        self.assertEqual(service.calls, [])

    async def test_double_tap_saves_once(self) -> None:
        state, service = FakeState(ready_draft()), FakeRequestService()
        for _ in range(2):
            await flow.act_spisaniya_reason_skip(
                FakeCallback("act_spisaniya:comment_skip"), state, FakeDB(), service
            )
        self.assertEqual(len(service.calls), 1)
        self.assertIsNone(service.calls[0]["comment"])

    async def test_saved_but_not_delivered_is_not_offered_again(self) -> None:
        state, message = FakeState(ready_draft()), FakeMessage("брак")
        await flow.act_spisaniya_reason(message, state, FakeDB(), FakeRequestService(ReportDeliveryError(91)))
        self.assertEqual(message.answers[0]["text"], t("request_saved_but_not_sent", "ru", request_id=91))
        self.assertEqual(state.data, {})

    async def test_failed_save_gives_the_draft_back(self) -> None:
        state = FakeState(ready_draft())
        await flow.act_spisaniya_reason(FakeMessage("брак"), state, FakeDB(), FakeRequestService(RuntimeError("db")))
        self.assertEqual(state.data, ready_draft())
        self.assertIs(state.current_state, ActSpisaniyaStates.waiting_reason)


class ReportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.bot = FakeBot()
        self.sender = ReportSender(
            bot=self.bot, db=FakeReportDB(), settings=SimpleNamespace(default_report_chat_id=-9)
        )
        self.request = {
            "id": 1,
            "operation_type": "act_spisaniya",
            "branch": "Geofizika",
            "warehouse": "Mangal",
            "request_date": date(2026, 12, 20),
            "comment": "брак <партия>",
            "line_items": [{"product_name": "Помидор", "quantity": "2.5", "unit": "kg"}],
        }
        self.user = {"name": "Test User", "phone_number": "000"}

    def test_caption_follows_the_template(self) -> None:
        caption = self.sender._build_caption(request_record=self.request, user_record=self.user, photos_count=1)
        order = ["📦 <b>Акт списания</b>", "📆", "📍", "♻️", "⚠️", "• Помидор — 2.5 кг", "брак &lt;партия&gt;", "Test User"]
        positions = [caption.find(part) for part in order]
        self.assertNotIn(-1, positions, caption)
        self.assertEqual(positions, sorted(positions))
        self.assertIn("20", caption)

    async def test_goes_to_its_own_group_with_photo(self) -> None:
        await self.sender._send_report_payload(target_group_id=-2, file_ids=["p"], caption="короткий")
        self.assertEqual(self.bot.sent, [{"kind": "photo", "chat_id": -2, "text": "короткий"}])

    async def test_group_binding_is_the_writeoff_one(self) -> None:
        await self.sender.send_request_report(request_record=self.request, photos=["p"], user_record=self.user)
        self.assertEqual([(item["kind"], item["chat_id"]) for item in self.bot.sent], [("photo", -2)])

    async def test_long_report_is_photos_then_text(self) -> None:
        caption = "\n".join(f"• <b>товар {i}</b> — 1 кг" for i in range(300))
        await self.sender._send_report_payload(target_group_id=-2, file_ids=["a", "b"], caption=caption)
        self.assertEqual(self.bot.sent[0], {"kind": "album", "chat_id": -2, "text": None})
        texts = [item["text"] for item in self.bot.sent[1:]]
        self.assertGreater(len(texts), 1)
        self.assertTrue(all(len(text) <= MAX_MESSAGE_LENGTH for text in texts))
        self.assertEqual("\n".join(texts), caption)


class LineItemsSummaryTests(unittest.TestCase):
    def test_unit_is_shown_only_without_a_price(self) -> None:
        items = [
            {"product_name": "Помидор", "quantity": "2.5", "unit": "kg"},
            {"product_name": "Лук", "quantity": "3"},
            {"product_name": "Мясо", "quantity": "4", "unit": "kg", "unit_price": "100"},
        ]
        self.assertEqual(
            _format_line_items_summary({"line_items": items}, separator="; "),
            "Помидор: 2.5 кг; Лук: 3; Мясо: 4*100",
        )


if __name__ == "__main__":
    unittest.main()

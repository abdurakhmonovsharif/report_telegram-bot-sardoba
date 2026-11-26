from __future__ import annotations

import unittest
from types import SimpleNamespace

from aiogram.exceptions import TelegramAPIError

from app.bot.handlers.start import _normalize_branch_target
from app.services.report_sender import ReportSender

MAIN_KITCHEN_CHAT = -1001
BRANCH_KITCHEN_CHATS = [-2001, -2002, -2003, -2004]
BAR_CHAT = -3001

WAREHOUSES = {
    1: {"id": 1, "slug": "bar", "name": "Бар", "group_chat_id": BAR_CHAT},
    2: {"id": 2, "slug": "kitchen", "name": "Кухня", "group_chat_id": MAIN_KITCHEN_CHAT},
}


class FakeBot:
    def __init__(self, failing_chats: set[int] | None = None) -> None:
        self.failing_chats = failing_chats or set()
        self.chat_ids: list[int] = []

    async def send_message(self, *, chat_id: int, text: str) -> None:
        if chat_id in self.failing_chats:
            raise TelegramAPIError(method=SimpleNamespace(), message="chat not found")
        self.chat_ids.append(chat_id)


class FakeDB:
    def __init__(self, branch_groups: dict[int, list[int]] | None = None) -> None:
        self.branch_groups = branch_groups or {}
        self.events: list[dict] = []

    async def get_warehouse_by_id(self, warehouse_id: int) -> dict | None:
        return WAREHOUSES.get(warehouse_id)

    async def list_warehouse_branch_groups(self, warehouse_id: int) -> list[dict]:
        return [{"group_chat_id": chat_id} for chat_id in self.branch_groups.get(warehouse_id, [])]

    async def get_operation_group_binding(self, operation_type: str) -> dict | None:
        return None

    async def log_event(self, **kwargs) -> None:
        self.events.append(kwargs)


def make_settings() -> SimpleNamespace:
    return SimpleNamespace(
        default_report_chat_id=-9999,
        group_for_warehouse=lambda **kwargs: None,
        group_for=lambda branch, warehouse: None,
    )


def arrival_record(warehouse_id: int, **overrides) -> dict:
    record = {
        "id": 1,
        "operation_type": "arrival",
        "branch": "Geofizika",
        "warehouse": WAREHOUSES[warehouse_id]["name"],
        "warehouse_id": warehouse_id,
        "product_name": "Kartoshka",
        "quantity": "10",
        "line_items": [],
    }
    record.update(overrides)
    return record


USER = {"name": "Ali Valiyev", "phone_number": "+998901234567"}


class KitchenBranchGroupDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_kitchen_report_goes_to_main_and_all_branch_groups(self) -> None:
        bot = FakeBot()
        sender = ReportSender(bot=bot, settings=make_settings(), db=FakeDB({2: BRANCH_KITCHEN_CHATS}))

        await sender.send_request_report(request_record=arrival_record(2), photos=[], user_record=USER)

        self.assertEqual(bot.chat_ids, [MAIN_KITCHEN_CHAT, *BRANCH_KITCHEN_CHATS])

    async def test_bar_report_ignores_branch_groups(self) -> None:
        bot = FakeBot()
        sender = ReportSender(bot=bot, settings=make_settings(), db=FakeDB({1: [-4001]}))

        await sender.send_request_report(request_record=arrival_record(1), photos=[], user_record=USER)

        self.assertEqual(bot.chat_ids, [BAR_CHAT])

    async def test_duplicate_chat_ids_are_sent_once(self) -> None:
        bot = FakeBot()
        sender = ReportSender(
            bot=bot,
            settings=make_settings(),
            db=FakeDB({2: [MAIN_KITCHEN_CHAT, -2001, -2001]}),
        )

        await sender.send_request_report(request_record=arrival_record(2), photos=[], user_record=USER)

        self.assertEqual(bot.chat_ids, [MAIN_KITCHEN_CHAT, -2001])

    async def test_one_failing_group_does_not_block_others(self) -> None:
        bot = FakeBot(failing_chats={-2002})
        db = FakeDB({2: BRANCH_KITCHEN_CHATS})
        sender = ReportSender(bot=bot, settings=make_settings(), db=db)

        await sender.send_request_report(request_record=arrival_record(2), photos=[], user_record=USER)

        self.assertEqual(bot.chat_ids, [MAIN_KITCHEN_CHAT, -2001, -2003, -2004])
        self.assertEqual(len(db.events), 1)
        self.assertEqual(db.events[0]["context"]["target_group_id"], -2002)

    async def test_raises_when_every_group_fails(self) -> None:
        bot = FakeBot(failing_chats={MAIN_KITCHEN_CHAT, *BRANCH_KITCHEN_CHATS})
        sender = ReportSender(bot=bot, settings=make_settings(), db=FakeDB({2: BRANCH_KITCHEN_CHATS}))

        with self.assertRaises(TelegramAPIError):
            await sender.send_request_report(request_record=arrival_record(2), photos=[], user_record=USER)

    async def test_branch_groups_only_still_deliver_without_main_group(self) -> None:
        bot = FakeBot()
        warehouses_backup = dict(WAREHOUSES[2])
        WAREHOUSES[2]["group_chat_id"] = None
        try:
            sender = ReportSender(bot=bot, settings=make_settings(), db=FakeDB({2: [-2001]}))
            await sender.send_request_report(request_record=arrival_record(2), photos=[], user_record=USER)
        finally:
            WAREHOUSES[2] = warehouses_backup

        self.assertEqual(bot.chat_ids, [-2001])


class BranchAliasTests(unittest.TestCase):
    def test_branch_aliases_map_to_seeded_slugs(self) -> None:
        cases = {
            "geofizika": "geofizika",
            "Геофизика": "geofizika",
            "gijduvon": "gijdivon",
            "G‘ijduvon": "gijdivon",
            "gijdivon": "gijdivon",
            "severniy": "severniy",
            "Северный": "severniy",
            "MK-5": "mk5",
            "mk5": "mk5",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(_normalize_branch_target(raw), expected)

    def test_unknown_branch_returns_none(self) -> None:
        self.assertIsNone(_normalize_branch_target("toshkent"))


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest
from datetime import date
from unittest.mock import patch

from app.bot.handlers.act_razbora import act_razbora_date_button
from app.bot.handlers.arrival import arrival_date, arrival_date_button
from app.bot.i18n import t
from app.bot.keyboards import date_keyboard
from app.bot.states import ActRazboraStates, ArrivalStates
from app.core.dates import FUTURE, INVALID, TOO_OLD, parse_user_date
from tests.test_arrival import FakeCallback, FakeDB, FakeMessage, FakeRequestService, FakeState, make_user

TODAY = date(2026, 12, 9)


class ParseUserDateTests(unittest.TestCase):
    def test_every_written_form_means_the_same_day(self) -> None:
        for text in (
            "2026-12-09", "09.12.2026", "9.12.26", "09/12/2026", "9-12-2026",
            "9.12", "9/12", "9 12", "09.12", "09.12.", " 9.12.2026 ",
            "bugun", "Bugun", "сегодня", "today",
        ):
            with self.subTest(text=text):
                self.assertEqual(parse_user_date(text, TODAY).value, TODAY)

    def test_yesterday_words(self) -> None:
        for text in ("kecha", "вчера", "Yesterday"):
            with self.subTest(text=text):
                self.assertEqual(parse_user_date(text, TODAY).value, date(2026, 12, 8))

    def test_day_comes_first(self) -> None:
        self.assertEqual(parse_user_date("1.12", TODAY).value, date(2026, 12, 1))
        self.assertEqual(parse_user_date("8/12/2026", TODAY).value, date(2026, 12, 8))

    def test_without_year_early_january_means_last_year(self) -> None:
        jan = date(2027, 1, 3)
        self.assertEqual(parse_user_date("31.12", jan).value, date(2026, 12, 31))
        self.assertEqual(parse_user_date("2.1", jan).value, date(2027, 1, 2))

    def test_future_is_refused(self) -> None:
        self.assertEqual(parse_user_date("11.12.2026", TODAY).error, FUTURE)
        self.assertEqual(parse_user_date("10.12", TODAY).error, FUTURE)

    def test_too_old_is_refused(self) -> None:
        self.assertEqual(parse_user_date("02.02.2002", TODAY).error, TOO_OLD)
        self.assertEqual(parse_user_date("07.11.2026", TODAY).error, TOO_OLD)
        self.assertEqual(parse_user_date("08.11.2026", TODAY).value, date(2026, 11, 8))

    def test_nonsense_is_invalid(self) -> None:
        for text in ("", "abc", "32.12", "9.13.2026", "2026-02-30", "12345"):
            with self.subTest(text=text):
                self.assertEqual(parse_user_date(text, TODAY).error, INVALID)


class DateButtonTests(unittest.IsolatedAsyncioTestCase):
    def test_keyboard_shows_three_days_with_today_green(self) -> None:
        row = date_keyboard("arrival", "uz", today=TODAY).inline_keyboard[0]
        self.assertEqual([b.text for b in row], ["Bugun 09.12", "Kecha 08.12", "Oldingi kun 07.12"])
        self.assertEqual(row[0].callback_data, "arrival:date:2026-12-09")
        self.assertEqual(row[0].style, "success")
        self.assertEqual(date_keyboard("act_razbora", "ru", today=TODAY).inline_keyboard[0][1].text, "Вчера 08.12")
        calendar_row = date_keyboard("arrival", "uz", today=TODAY).inline_keyboard[1]
        self.assertEqual(calendar_row[0].text, "📆 Sana tanlash")
        self.assertEqual(calendar_row[0].callback_data, "arrival:cal:2026-12")

    async def test_arrival_button_sets_date_and_moves_to_comment(self) -> None:
        user = make_user()
        state = FakeState({})
        state.current_state = ArrivalStates.waiting_date
        message = FakeMessage(from_user=user)
        with patch("app.core.dates.tashkent_today", return_value=TODAY):
            await arrival_date_button(
                FakeCallback(data="arrival:date:2026-12-08", from_user=user, message=message), state, FakeDB()
            )
        self.assertEqual(state.data["request_date"], date(2026, 12, 8))
        self.assertIs(state.current_state, ArrivalStates.waiting_comment)
        self.assertEqual(message.answers[0]["text"], "📅 08.12.2026")
        self.assertEqual(message.answers[1]["text"], t("arrival_comment_prompt", "uz"))

    async def test_arrival_typed_short_date_and_future_refusal(self) -> None:
        user = make_user()
        state = FakeState({})
        state.current_state = ArrivalStates.waiting_date
        with patch("app.core.dates.tashkent_today", return_value=TODAY):
            future = FakeMessage(text="11.12", from_user=user)
            await arrival_date(future, state, FakeDB())
            self.assertTrue(future.answers[0]["text"].startswith(t("date_future", "uz")))
            self.assertIs(state.current_state, ArrivalStates.waiting_date)

            old = FakeMessage(text="02.02.2002", from_user=user)
            await arrival_date(old, state, FakeDB())
            self.assertIn("09.12.2026", old.answers[0]["text"])

            ok = FakeMessage(text="9.12", from_user=user)
            await arrival_date(ok, state, FakeDB())
        self.assertEqual(state.data["request_date"], TODAY)
        self.assertIs(state.current_state, ArrivalStates.waiting_comment)

    async def test_act_razbora_button_submits_with_that_date(self) -> None:
        user = make_user()
        state = FakeState(
            {
                "branch": "Geofizika",
                "branch_id": 1,
                "warehouse": "Без склада",
                "product_name": "Qo'y go'shti",
                "quantity": "100",
                "line_items": [],
            }
        )
        state.current_state = ActRazboraStates.waiting_date
        request_service = FakeRequestService()
        with patch("app.core.dates.tashkent_today", return_value=TODAY):
            await act_razbora_date_button(
                FakeCallback(data="act_razbora:date:2026-12-09", from_user=user, message=FakeMessage(from_user=user)),
                state,
                FakeDB(),
                request_service,
            )
        self.assertEqual(len(request_service.calls), 1)
        self.assertEqual(request_service.calls[0]["request_date"], TODAY)
        self.assertTrue(state.cleared)



def _days(markup):
    """Tappable day numbers, as ints, in grid order."""
    return [
        int(b.text.strip("•"))
        for row in markup.inline_keyboard[2:-1]
        for b in row
        if ":date:" in (b.callback_data or "")
    ]


class CalendarTests(unittest.IsolatedAsyncioTestCase):
    def test_december_grid_is_monday_first_and_only_allows_the_last_31_days(self) -> None:
        from app.bot.keyboards import calendar_keyboard

        markup = calendar_keyboard("arrival", "uz", date(2026, 12, 1), today=TODAY)
        rows = markup.inline_keyboard
        self.assertEqual([b.text for b in rows[0]], ["◀️", "Dekabr 2026", " "])
        self.assertEqual([b.text for b in rows[1]], ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"])
        weeks = rows[2:-1]
        self.assertEqual(len(weeks), 5)  # 1 Dec 2026 is a Tuesday; 31 Dec a Thursday
        self.assertTrue(all(len(week) == 7 for week in weeks))
        self.assertEqual(weeks[0][0].text, " ")
        self.assertEqual(weeks[0][1].text, "1")
        self.assertEqual(_days(markup), list(range(1, 10)))
        today_button = next(b for w in weeks for b in w if b.text == "•9•")
        self.assertEqual(today_button.callback_data, "arrival:date:2026-12-09")
        self.assertEqual(today_button.style, "success")
        self.assertEqual(weeks[1][3].text, "·")  # 10 Dec: future
        self.assertEqual(weeks[1][3].callback_data, "arrival:cal:noop")
        self.assertEqual(rows[-1][0].callback_data, "arrival:cal:back")

    def test_previous_month_and_navigation_limits(self) -> None:
        from app.bot.keyboards import calendar_keyboard

        november = calendar_keyboard("act_razbora", "ru", date(2026, 11, 1), today=TODAY)
        self.assertEqual(november.inline_keyboard[0][0].text, " ")  # October is all too old
        self.assertEqual(november.inline_keyboard[0][1].text, "Ноябрь 2026")
        self.assertEqual(november.inline_keyboard[0][2].callback_data, "act_razbora:cal:2026-12")
        self.assertEqual(_days(november), list(range(8, 31)))
        # Asking for a month outside the range shows the nearest allowed one.
        self.assertEqual(calendar_keyboard("arrival", "uz", date(2027, 5, 1), today=TODAY).inline_keyboard[0][1].text, "Dekabr 2026")
        self.assertEqual(calendar_keyboard("arrival", "uz", date(2020, 1, 1), today=TODAY).inline_keyboard[0][1].text, "Noyabr 2026")

    async def test_calendar_opens_navigates_and_goes_back_in_place(self) -> None:
        from app.bot.handlers.arrival import arrival_date_calendar

        user = make_user()
        message = FakeMessage(from_user=user)
        edits: list = []

        async def edit_reply_markup(reply_markup=None):
            edits.append(reply_markup)

        message.edit_reply_markup = edit_reply_markup
        with patch("app.core.dates.tashkent_today", return_value=TODAY):
            for data in ("arrival:cal:2026-12", "arrival:cal:2026-11", "arrival:cal:back", "arrival:cal:noop"):
                await arrival_date_calendar(FakeCallback(data=data, from_user=user, message=message), FakeDB())
        self.assertEqual(len(edits), 3)
        self.assertEqual(edits[0].inline_keyboard[0][1].text, "Dekabr 2026")
        self.assertEqual(edits[1].inline_keyboard[0][1].text, "Noyabr 2026")
        self.assertEqual(edits[2].inline_keyboard[0][0].text, "Bugun 09.12")
        self.assertEqual(message.answers, [])

    async def test_calendar_day_in_act_razbora_uses_the_same_path(self) -> None:
        user = make_user()
        state = FakeState(
            {"branch": "Geofizika", "branch_id": 1, "warehouse": "Без склада",
             "product_name": "Туша", "quantity": "100", "line_items": []}
        )
        state.current_state = ActRazboraStates.waiting_date
        request_service = FakeRequestService()
        message = FakeMessage(from_user=user)
        with patch("app.core.dates.tashkent_today", return_value=TODAY):
            await act_razbora_date_button(
                FakeCallback(data="act_razbora:date:2026-11-20", from_user=user, message=message),
                state,
                FakeDB(),
                request_service,
            )
        self.assertEqual(message.answers[0]["text"], "📅 20.11.2026")
        self.assertEqual(request_service.calls[0]["request_date"], date(2026, 11, 20))

    async def test_stale_too_old_day_is_refused(self) -> None:
        user = make_user()
        state = FakeState({})
        state.current_state = ArrivalStates.waiting_date
        message = FakeMessage(from_user=user)
        with patch("app.core.dates.tashkent_today", return_value=TODAY):
            await arrival_date_button(
                FakeCallback(data="arrival:date:2026-10-01", from_user=user, message=message), state, FakeDB()
            )
        self.assertNotIn("request_date", state.data)
        self.assertIn("09.12.2026", message.answers[0]["text"])


if __name__ == "__main__":
    unittest.main()

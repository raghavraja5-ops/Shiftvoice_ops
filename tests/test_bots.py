"""Rules, permissions and the chain reaction. No network: Sarvam is replaced where a test needs it."""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import access, booking, engine, server, speech, store, talk  # noqa: E402
from bot.understand import quick  # noqa: E402

O, K = "indiranagar", "koramangala"


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        store.reset(os.path.join(self.dir.name, "t.db"))
        self.ws = engine.create_demo()
        self.p = {x["id"].split(".")[1]: x for x in store.db().rows("select * from people where ws=?", self.ws)}
        self.web = server.app.test_client()

    def tasks(self, outlet=O):
        return store.db().rows("select * from tasks where ws=? and outlet=? and done is null and cancelled is null", self.ws, outlet)

    def orders(self):
        return store.db().rows("select * from orders where ws=? and flagged is not null and state='new'", self.ws)

    def call(self, key, path, **d):
        t = store.new_session(self.p[key])
        h = {"Authorization": "Bearer " + t}
        return self.web.post(path, json=d, headers=h) if d or path != "/api/state" else self.web.get(path, headers=h)


class Chain(Base):
    def test_one_sentence_reaches_everyone(self):
        r = engine.report(self.p["cook"], O, "finished", "mutton")
        self.assertEqual(set(r["stopped"]), {"mutton_biryani", "ghee_roast"})
        self.assertEqual({t["channel"] for t in self.tasks()}, {"swiggy", "zomato"})
        self.assertEqual({o["code"] for o in self.orders()}, {"Table R4", "Swiggy 4471"})  # food already cooking is left alone
        self.assertEqual(engine.menu(self.ws, K)["mutton_biryani"]["sell"], True)  # the other outlet is untouched
        self.assertEqual(store.db().one("select is_on from listings where ws=? and outlet=? and channel='test' and dish='mutton_biryani'", self.ws, O)["is_on"], 0)
        self.assertEqual(store.db().one("select total from drafts where ws=?", self.ws)["total"], 6240)

    def test_undo_puts_everything_back(self):
        r = engine.report(self.p["cook"], O, "finished", "mutton")
        engine.undo(self.p["cook"], r["stop"])
        self.assertEqual((self.tasks(), self.orders()), ([], []))
        self.assertTrue(engine.menu(self.ws, O)["mutton_biryani"]["sell"])
        self.assertEqual(store.db().one("select state from drafts where ws=?", self.ws)["state"], "dropped")

    def test_undo_after_one_app_was_done_asks_to_turn_it_back_on(self):
        r = engine.report(self.p["cook"], O, "finished", "mutton")
        t = next(t for t in self.tasks() if t["channel"] == "swiggy")
        engine.task_done(self.p["counter"], t["id"])
        engine.undo(self.p["cook"], r["stop"])
        left = self.tasks()
        self.assertEqual([(t["channel"], t["want"]) for t in left], [("swiggy", 1)])

    def test_low_leaves_delivery_first(self):
        engine.report(self.p["cook"], O, "low", "paneer_tikka", 2)
        m = engine.menu(self.ws, O)["paneer_tikka"]
        self.assertEqual((m["sell"], m["deliver"], m["left"]), (True, False, 2))
        engine.report(self.p["cook"], O, "low", "paneer_tikka", 5)
        self.assertTrue(engine.menu(self.ws, O)["paneer_tikka"]["deliver"])

    def test_second_ingredient_keeps_dish_off(self):
        engine.report(self.p["cook"], O, "broken", "tandoor", minutes=30)
        engine.report(self.p["cook"], O, "finished", "paneer")
        engine.report(self.p["cook"], O, "back", "tandoor")
        m = engine.menu(self.ws, O)
        self.assertEqual((m["paneer_tikka"]["sell"], m["butter_naan"]["sell"]), (False, True))
        with self.assertRaises(engine.Ask):
            engine.report(self.p["cook"], O, "back", "paneer_tikka")

    def test_unclear_dish_changes_nothing(self):
        with self.assertRaises(engine.Ask):
            engine.report(self.p["cook"], O, "finished", "biryani")
        self.assertEqual(engine.stops(self.ws, O), [])

    def test_reminder_then_alert_once(self):
        engine.report(self.p["cook"], O, "finished", "mutton")
        store.db().run("update tasks set created=created-130")
        engine.tick(self.ws); engine.tick(self.ws)
        self.assertEqual(sum(1 for t in self.tasks() if t["reminded"]), 2)
        store.db().run("update tasks set created=created-130")
        engine.tick(self.ws); engine.tick(self.ws)
        n = store.db().one("select count(*) n from messages where ws=? and text like '%told the manager%'", self.ws)["n"]
        self.assertEqual(n, 2)

    def test_slip_admits_what_is_still_on_sale(self):
        engine.report(self.p["cook"], O, "finished", "mutton")
        t = next(t for t in self.tasks() if t["channel"] == "swiggy")
        engine.task_done(self.p["counter"], t["id"])
        s = engine.slip_text(self.ws, [O])
        self.assertIn("Still on Zomato", s)
        self.assertNotIn("Still on Swiggy", s)

    def test_swap(self):
        engine.report(self.p["cook"], O, "finished", "mutton")
        o = next(o for o in self.orders() if o["code"] == "Swiggy 4471")
        with self.assertRaises(engine.Refuse):
            engine.order_fix(self.p["counter"], o["id"], "swap", "ghee_roast")
        engine.order_fix(self.p["counter"], o["id"], "swap", "chicken_biryani")
        self.assertIn(["chicken_biryani", 1], json.loads(store.db().one("select lines from orders where id=?", o["id"])["lines"]))


class Access(Base):
    def test_cook_cannot_touch_other_jobs(self):
        engine.report(self.p["cook"], O, "finished", "mutton")
        t, o = self.tasks()[0]["id"], self.orders()[0]["id"]
        d = store.db().one("select id from drafts where ws=?", self.ws)["id"]
        for body in ({"kind": "task", "id": t}, {"kind": "order", "id": o, "how": "cancel"}, {"kind": "draft", "id": d, "how": "approve"}):
            self.assertEqual(self.call("cook", "/api/do", **body).status_code, 403, body)
        self.assertEqual(self.call("cook", "/api/team", name="X", role="owner").status_code, 403)

    def test_cook_screen_has_no_money_guests_or_other_bots(self):
        engine.report(self.p["cook"], O, "finished", "mutton")
        raw = self.call("cook", "/api/state").get_data(as_text=True)
        d = json.loads(raw)
        self.assertEqual([b["id"] for b in d["bots"]], ["kitchen"])
        for word in ("price", "Rohit", "6240", "tonight", "team", "slip"):
            self.assertNotIn(f'"{word}"', raw)

    def test_waiter_handles_tables_not_delivery(self):
        engine.report(self.p["cook"], O, "finished", "mutton")
        ids = {o["code"]: o["id"] for o in self.orders()}
        self.assertEqual(self.call("waiter", "/api/do", kind="order", id=ids["Swiggy 4471"], how="cancel").status_code, 403)
        self.assertEqual(self.call("waiter", "/api/do", kind="order", id=ids["Table R4"], how="swap", to="chicken_biryani").status_code, 200)
        self.assertEqual(self.call("waiter", "/api/do", kind="report", action="finished", item="fish").status_code, 403)

    def test_manager_stays_in_own_outlet(self):
        r = engine.report(self.p["cook2"], K, "finished", "mutton")
        self.assertEqual(self.call("manager", "/api/do", kind="undo", id=r["stop"]).status_code, 403)
        d = self.call("manager", "/api/do", kind="report", action="finished", item="fish", outlet=K)
        self.assertEqual(d.status_code, 200)  # the outlet the browser sent is ignored
        self.assertTrue(engine.menu(self.ws, K)["meen_kuzhambu"]["sell"])
        self.assertFalse(engine.menu(self.ws, O)["meen_kuzhambu"]["sell"])
        self.assertNotIn("Koramangala", json.dumps(self.call("manager", "/api/state").get_json()["log"]))

    def test_boss_only_sees_what_is_stuck(self):
        engine.report(self.p["cook"], O, "finished", "mutton")
        kinds = lambda who: sorted(n["card"]["kind"] for n in self.call(who, "/api/state").get_json()["needs"])
        self.assertEqual((kinds("waiter"), kinds("counter"), kinds("manager"), kinds("owner")), (["order"], ["order", "task", "task"], ["draft"], []))
        store.db().run("update orders set flagged=flagged-150"); engine.tick(self.ws)
        self.assertEqual((kinds("manager"), kinds("owner")), (["draft", "order", "order"], []))
        store.db().run("update orders set flagged=flagged-150"); store.db().run("update tasks set created=created-300"); engine.tick(self.ws)
        self.assertEqual(kinds("owner"), ["late", "late", "order", "order"])

    def test_spending_limit(self):
        engine.report(self.p["cook"], O, "finished", "mutton"); engine.report(self.p["cook"], O, "finished", "chicken")
        store.db().run("update drafts set total=12000")
        d = store.db().one("select id from drafts where ws=?", self.ws)["id"]
        self.assertEqual(self.call("manager", "/api/do", kind="draft", id=d, how="approve").status_code, 403)
        self.assertEqual(self.call("owner", "/api/do", kind="draft", id=d, how="approve").status_code, 200)

    def test_manager_cannot_make_a_manager(self):
        self.assertEqual(self.call("manager", "/api/team", name="X", role="manager").status_code, 403)
        r = self.call("manager", "/api/team", name="Ravi", role="cook", outlet=K)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(store.db().one("select outlet from people where name='Ravi'")["outlet"], O)

    def test_invite_works_once_and_removal_signs_out(self):
        code = self.call("owner", "/api/team", name="Ravi", role="cook", outlet=O).get_json()["link"].split("join=")[1]
        a = self.web.post("/api/join", json={"code": code})
        self.assertEqual(self.web.post("/api/join", json={"code": code}).status_code, 410)
        h = {"Authorization": "Bearer " + a.get_json()["token"]}
        self.assertEqual(self.web.get("/api/state", headers=h).status_code, 200)
        self.call("owner", "/api/team", remove=store.db().one("select id from people where name='Ravi'")["id"])
        self.assertEqual(self.web.get("/api/state", headers=h).status_code, 401)

    def test_restaurants_are_separate(self):
        r = engine.report(self.p["cook"], O, "finished", "mutton")
        other = engine.create_demo()
        boss = store.db().one("select * from people where ws=? and role='owner'", other)
        with self.assertRaises(engine.Refuse):
            engine.undo(boss, r["stop"])
        self.assertTrue(engine.menu(other, O)["mutton_biryani"]["sell"])

    def test_cook_undo_expires(self):
        r = engine.report(self.p["cook"], O, "finished", "mutton")
        store.db().run("update stops set at=at-61")
        with self.assertRaises(engine.Refuse):
            engine.undo(self.p["cook"], r["stop"])
        engine.undo(self.p["manager"], r["stop"])

    def test_refusals_are_logged(self):
        self.call("cook", "/api/team", name="X", role="cook")
        log = self.call("owner", "/api/state").get_json()["log"]
        self.assertTrue(any(not x["ok"] and x["who"] == "Ramesh" for x in log))


class Talking(Base):
    def test_word_reader(self):
        f = lambda s: [(a["type"], a["item"], a["left"]) for a in quick(s) or []]
        self.assertEqual(f("Mutton khatam"), [("finished", "mutton", None)])
        self.assertEqual(f("Paneer khatam, nahi nahi, mutton"), [("finished", "mutton", None)])
        self.assertEqual(f("மட்டன் தீந்து போச்சு"), [("finished", "mutton", None)])
        self.assertEqual(f("ಚಿಕನ್ ಖಾಲಿ ಆಯ್ತು"), [("finished", "chicken", None)])
        self.assertEqual(f("Paneer do plate bacha hai"), [("low", "paneer", 2)])
        for unsure in ("Mutton khatam nahi hua", "mutton hai kya", "is mutton finished?", "don't say mutton khatam"):
            self.assertIsNone(quick(unsure), unsure)

    def test_question_then_answer(self):
        r = talk.turn(self.p["cook"], "kitchen", O, "Biryani khatam")
        self.assertEqual(engine.stops(self.ws, O), [])
        talk.turn(self.p["cook"], "kitchen", O, "mutton")
        self.assertEqual([s["item"] for s in engine.stops(self.ws, O)], ["mutton_biryani"])
        self.assertTrue(r["text"])

    def test_waiter_saying_it_asks_the_kitchen(self):
        talk.turn(self.p["waiter"], "orders", O, "Mutton khatam")
        self.assertEqual(engine.stops(self.ws, O), [])
        c = store.db().one("select * from checks where ws=?", self.ws)
        engine.check_answer(self.p["cook"], c["id"], True)
        self.assertEqual([s["item"] for s in engine.stops(self.ws, O)], ["mutton"])

    def test_unsure_not_is_asked(self):
        with mock.patch.object(speech, "ask_json", return_value={"actions": [{"type": "back", "mention": "fish"}]}):
            r = talk.turn(self.p["cook"], "kitchen", O, "fish toh bilkul bhi nahi hai aaj ka maal")
        self.assertEqual(engine.stops(self.ws, O), [])
        talk.turn(self.p["cook"], "kitchen", O, "fish khatam")
        self.assertEqual([s["item"] for s in engine.stops(self.ws, O)], ["fish"])

    def test_same_message_twice_acts_once(self):
        for _ in range(2):
            talk.turn(self.p["cook"], "kitchen", O, "Paneer khatam", rid="abc")
        self.assertEqual(store.db().one("select count(*) n from stops where ws=?", self.ws)["n"], 1)

    def test_owner_is_asked_which_outlet(self):
        talk.turn(self.p["owner"], "munshi", "all", "Fish khatam")
        talk.turn(self.p["owner"], "munshi", "all", "Koramangala")
        self.assertEqual([s["item"] for s in engine.stops(self.ws, K)], ["fish"])

    def test_invented_number_is_not_repeated(self):
        with mock.patch.object(speech, "chat", return_value="You made 98765 rupees tonight."), mock.patch.dict(os.environ, {"SARVAM_API_KEY": "x"}):
            r = talk.answer(self.p["owner"], "all", {"type": "ask", "item": None}, "how is tonight", "en-IN")
        self.assertNotIn("98765", r[0])

    def test_rule_needs_owner_and_a_yes(self):
        with mock.patch("bot.understand.understand", return_value=([{"type": "rule", "item": None}], "x")), \
                mock.patch("bot.understand.read_rule", return_value={"kind": "low_off", "value": 4}):
            talk.turn(self.p["manager"], "munshi", O, "when four are left take it off")
            self.assertIsNone(store.db().one("select * from rule_drafts where ws=?", self.ws))
            talk.turn(self.p["owner"], "munshi", "all", "when four are left take it off")
        self.assertEqual(engine.rules(self.ws)["low_off"], 2)
        engine.rule_act(self.p["owner"], store.db().one("select id from rule_drafts where ws=?", self.ws)["id"], True)
        self.assertEqual(engine.rules(self.ws)["low_off"], 4)


class Booking(Base):
    def chat(self):
        return self.web.post("/api/guest/start", json={"r": store.db().one("select public from ws where id=?", self.ws)["public"]}).get_json()["chat"]

    def say(self, g, text, read=None, choice=None):
        with mock.patch.object(speech, "ask_json", return_value=read or {}):
            return booking.turn(self.ws, g, text, choice=choice)

    def test_books_only_after_yes(self):
        g, day = self.chat(), booking.day_of(time.time() + 86400)
        r = self.say(g, "table for four tomorrow at 8", {"intent": "book", "party": 4, "date": day, "time": "08:00"})
        self.assertIn("8:00 PM", r["text"])
        r = self.say(g, "Asha 98450 55501", {"intent": "book", "name": "Asha", "phone": "9845055501"})
        self.assertEqual(r["log"][-1]["card"]["kind"], "confirm")
        self.assertIsNone(store.db().one("select * from bookings"))
        self.say(g, "haan ji")
        b = store.db().one("select * from bookings")
        self.assertEqual((b["party"], b["name"]), (4, "Asha"))

    def test_full_offers_other_times(self):
        g, day = self.chat(), booking.day_of(time.time() + 86400)
        ts = booking._stamp(day, "20:00")
        for t in ("M3",):
            store.db().put("bookings", id="x" + t, ws=self.ws, outlet=O, tbl=t, starts=ts, party=10, name="a", at=1, state="booked")
        r = self.say(g, "ten people tomorrow 8pm", {"intent": "book", "party": 10, "date": day, "time": "20:00"})
        self.assertEqual(r["log"][-1]["card"]["kind"], "pick")

    def test_never_promises_a_finished_dish(self):
        engine.report(self.p["cook"], O, "finished", "mutton")
        r = self.say(self.chat(), "mutton biryani hai?", {"intent": "menu", "dish": "mutton biryani"})
        self.assertIn("finished tonight", r["text"])
        self.assertIn("Chicken Biryani", r["text"])

    def test_changing_the_time_keeps_the_day(self):
        s = {"date": "2030-01-05", "time": "20:00"}
        booking.merge(s, {"date": "2030-01-01", "time": "21:00"}, "actually make it 9 pm")
        self.assertEqual(s, {"date": "2030-01-05", "time": "21:00"})
        booking.merge(s, {"date": "2030-01-06"}, "sunday please")
        self.assertEqual(s["date"], "2030-01-06")

    def test_made_up_phone_is_ignored(self):
        s = {}
        booking.merge(s, {"phone": "9999999999", "name": "Asha"}, "Asha here")
        self.assertNotIn("phone", s)


class Shop(Base):
    def test_shop_goes_grey_and_refuses(self):
        r = store.db().one("select public from ws where id=?", self.ws)["public"]
        self.assertEqual(self.web.post("/api/shop/order", json={"r": r, "dish": "mutton_biryani"}).status_code, 200)
        engine.report(self.p["cook"], O, "finished", "mutton")
        self.assertIn("Test order 1", [o["code"] for o in self.orders()])
        self.assertEqual(self.web.post("/api/shop/order", json={"r": r, "dish": "mutton_biryani"}).status_code, 409)


if __name__ == "__main__":
    unittest.main()

"""The rules of cover, pay and access. No network: the model is replaced where a test needs it."""
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import access, agent, config, engine, flows, kitchen, live, push, server, speech, store, view  # noqa: E402

IND, KOR = "indiranagar", "koramangala"


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        store.reset(os.path.join(self.dir.name, "t.db"))
        self.ws = engine.create_demo()
        self.web = server.app.test_client()
        unlocked = mock.patch.dict(os.environ, {"BOT_OPEN": "1"})
        unlocked.start()
        self.addCleanup(unlocked.stop)

    def p(self, key):
        return store.db().one("select * from people where id=?", f"{self.ws}.{key}")

    def tomorrow(self, key):
        return next(s for s in engine.shifts(self.ws, engine.iso(1), engine.iso(1), who=f"{self.ws}.{key}") if s["state"] in ("planned", "confirmed"))

    def ringing(self, key):
        return store.db().one("select * from calls where person=? and state='ringing'", f"{self.ws}.{key}")

    def gap(self):
        """Ramesh can't come tomorrow, so the parotta shift is empty and the first phone rings."""
        engine.cannot_come(self.p("ramesh"), self.tomorrow("ramesh")["id"], "fever")
        return store.db().one("select * from covers where ws=? and state='calling'", self.ws)

    def days(self, key="karthik"):
        d = view.state(self.p(key), None)
        return d["days"][d["tomorrow"]]

    def api(self, who, path, **d):
        h = {"Authorization": "Bearer " + store.new_session(self.p(who))}
        return self.web.post("/api/" + path, json=d, headers=h) if d else self.web.get("/api/" + path, headers=h)


class Kitchen(Base):
    def items(self, who="karthik", outlet=IND):
        return {x["name"]: x for x in kitchen.look(self.p(who), outlet)["items"]}

    def agent(self, who, *lines):
        p = self.p(who)
        a = agent.Agent(p, engine.open_talk(p))
        a.turn = 1
        return a

    def say(self, a, text):
        a.turn += 1
        a.msgs.append({"role": "user", "content": text})

    def test_a_cook_marks_a_dish_finished_and_the_manager_sees_it(self):
        rev = store.db().one("select rev from ws where id=?", self.ws)["rev"]
        kitchen.count(self.p("murugan"), IND, "Mutton Biryani", 0)
        x = self.items()["Mutton Biryani"]
        self.assertEqual((x["status"], x["by"], x["left"]), ("out", "Murugan", 0))
        self.assertEqual((x["expected"], x["gap"]), (4, 2800))
        self.assertIn("kg of mutton", x["order"]["text"])
        self.assertIn("Erode Mess, Indiranagar", x["order"]["text"])
        self.assertNotIn("Spice", x["order"]["text"])
        self.assertGreater(store.db().one("select rev from ws where id=?", self.ws)["rev"], rev)
        self.assertEqual(view.state(self.p("karthik"), None)["kitchen"][0]["out"], ["Mutton Biryani"])

    def test_each_outlet_and_each_restaurant_has_its_own_board(self):
        kitchen.count(self.p("murugan"), IND, "Chicken Biryani", 0)
        self.assertEqual(self.items("vijay", KOR)["Chicken Biryani"]["status"], "ok")
        other = engine.create_demo("dhaba")
        self.assertEqual(kitchen.brief(other, "jayanagar")["out"], [])
        self.assertNotIn("Masala Dosa", kitchen.brief(other, "jayanagar")["dishes"])
        self.assertEqual(kitchen.brief(self.ws, KOR)["claim"], 0)

    def test_who_can_do_what(self):
        with self.assertRaises(access.Denied):
            kitchen.look(self.p("murugan"), IND)
        with self.assertRaises(access.Denied):
            kitchen.count(self.p("murugan"), KOR, "Chicken Biryani", 0)
        with self.assertRaises(access.Denied):
            kitchen.look(self.p("karthik"), KOR)
        with self.assertRaises(access.Denied):
            kitchen.settle(self.p("murugan"), IND)
        self.assertEqual(self.api("murugan", "kitchen").status_code, 403)
        self.assertEqual(len(self.api("vijay", "kitchen").json["boards"]), 2)
        self.assertEqual(self.api("karthik", "kitchen", kind="count", outlet=KOR, item="CB", left=0).status_code, 200)  # always their own outlet
        self.assertEqual(self.items("vijay", KOR)["Chicken Biryani"]["status"], "ok")

    def test_bad_counts_change_nothing(self):
        for left in (-1, 1000, None):
            with self.assertRaises(engine.Refuse):
                kitchen.count(self.p("murugan"), IND, "Chicken Biryani", left)
        with self.assertRaises(engine.Refuse):
            kitchen.count(self.p("murugan"), IND, "Pizza", 0)
        for d in ({"received": 31}, {"damaged": 21}, {"received": -1}):
            with self.assertRaises(engine.Refuse):
                kitchen.delivery(self.p("karthik"), IND, **d)
        self.assertEqual(kitchen.brief(self.ws, IND)["claim"], 6600)

    def test_a_delivery_is_corrected_then_settled(self):
        self.assertEqual(kitchen.delivery(self.p("valli"), IND, damaged=1)["claim"], 6100)
        x = kitchen.look(self.p("karthik"), IND)["delivery"]
        self.assertIn("ஈரோடு மெஸ்", x["messages"][0]["text"])
        kitchen.settle(self.p("karthik"), IND)
        self.assertEqual(kitchen.brief(self.ws, IND)["claim"], 0)
        with self.assertRaises(engine.Refuse):
            kitchen.settle(self.p("karthik"), IND)

    def test_a_slip_adds_to_the_stock_once(self):
        got = {"result": {"supplier_name": "FreshCrate", "items": [{"name": "Mutton", "quantity": 12, "unit": "kg"}, {"name": "Broom", "quantity": 2}]}}
        with mock.patch.object(kitchen.sarvam, "document_extract", return_value=got):
            r = kitchen.slip(self.p("karthik"), IND, b"\x89PNG1")
            self.assertEqual((r["added"][0]["now"], r["skipped"]), (18, ["Broom"]))
            with self.assertRaises(engine.Refuse):
                kitchen.slip(self.p("karthik"), IND, b"\x89PNG1")
        self.assertEqual(self.items()["Mutton"]["left"], 18)

    def test_the_sample_slip_is_the_restaurants_own(self):
        self.assertEqual((kitchen.sample(IND), kitchen.sample("whitefield"), kitchen.sample("../x")), ("erode.png", "dhaba.png", "erode.png"))
        self.assertEqual(self.web.get("/api/kitchen/sample?outlet=whitefield").status_code, 200)

    def test_only_photos_and_pdfs_are_read(self):
        h = {"Authorization": "Bearer " + store.new_session(self.p("karthik"))}
        with mock.patch.object(speech, "ready", return_value=True):
            r = self.web.post("/api/kitchen/slip", data={"slip": (io.BytesIO(b"<html>"), "a.png")}, headers=h)
        self.assertEqual(r.status_code, 400)

    def test_a_corrected_dish_puts_the_first_one_back(self):
        a = self.agent("murugan")
        self.say(a, "மட்டன் பிரியாணி காலி ஆயிடுச்சு")
        a.do_dish_count("Mutton Biryani", 0)
        self.say(a, "இல்ல இல்ல, சிக்கன் பிரியாணி தான்")
        a.do_dish_count("Chicken Biryani", 0)
        i = self.items()
        self.assertEqual((i["Mutton Biryani"]["left"], i["Chicken Biryani"]["left"]), (4, 0))
        self.assertEqual(a.done, ["Chicken Biryani: finished"])
        self.say(a, "பரோட்டா இல்ல, சிக்கன் 65 உம் காலி")  # another dish, not a correction
        a.do_dish_count("Chicken 65", 0)
        self.assertEqual(self.items()["Chicken Biryani"]["left"], 0)

    def test_a_count_is_never_called_saved_when_it_isnt(self):
        a = self.agent("murugan")
        a.done = ["something earlier"]
        self.say(a, "पनीर टिक्का खत्म, ऑर्डर भेज दिया क्या")
        for t in ("यह save कर रहा हूँ।", "பதிவு பண்றேன்.", "ಸೇವ್ ಮಾಡ್ತೀನಿ.", "సేవ్ చేస్తున్నాను.", "I'm saving that now."):
            self.assertTrue(a.doubtful(t), t)
        a.do_dish_count("Chicken 65", 0)
        self.assertFalse(a.doubtful("சரிங்க, பதிவு பண்ணிட்டேன்."))

    def test_staff_hear_no_money(self):
        a = self.agent("murugan")
        self.assertIn("never sent by themselves", a.kitchen_facts()[0])
        self.assertNotIn("claim", " ".join(a.kitchen_facts()))
        self.assertNotIn("to_claim", json.dumps(a.do_delivery_count(damaged=1)))
        self.assertIn("₹", " ".join(self.agent("karthik").kitchen_facts()))

    def test_live_voice_stays_locked_without_the_passcode(self):
        with mock.patch.dict(os.environ, {"BOT_OPEN": ""}), mock.patch.object(speech, "ready", return_value=True):
            self.assertEqual(self.web.get("/shift-cover/api/voice").json, {"open": False})
            self.assertEqual(self.web.get("/api/live").status_code, 401)
            self.assertEqual(self.web.post("/api/kitchen/slip").status_code, 401)
            self.assertEqual(self.web.post("/api/team", json={}).status_code, 401)
            with mock.patch.object(threading, "Thread") as t:  # a count still works, but nothing paid runs
                self.assertEqual(self.api("murugan", "kitchen", kind="count", item="CB", left=0).status_code, 200)
                t.assert_not_called()

    def test_one_build_works_under_its_own_folder(self):
        r = self.web.get("/demo?as=x")
        self.assertEqual((r.status_code, r.headers["Location"]), (302, "/shift-cover/demo?as=x"))
        self.assertIn(b"data-alone", self.web.get("/shift-cover/").data)
        for x in ("mic.js", "sw.js", "voice/ta.mp3", "icon-192.png", "manifest.webmanifest", "og.jpg"):
            self.assertEqual(self.web.get("/shift-cover/" + x).status_code, 200, x)
        self.assertEqual(self.web.get("/og.jpg").status_code, 200)
        html = self.web.get("/shift-cover/").get_data(as_text=True)
        self.assertIn("https://shiftvoice-os.vercel.app/og.jpg", html)

    def test_a_handover_is_written_by_dictate_with_the_teams_names(self):
        sent = []

        def post(path, body, headers, timeout=60):
            sent.append((path, body.decode()))
            return 200, json.dumps({"text": "பர்னர் 2 weak", "transcript": "x", "language_code": "ta-IN", "model": "dictate-v1", "output": {"text": "Burner 2 is weak.\n- Murugan comes at 3 PM", "degraded": None}}).encode(), 5
        with mock.patch.object(kitchen.dictate.demo, "live_mode", return_value=True), mock.patch.object(kitchen.sarvam, "_post", side_effect=post):
            n = kitchen.handover(self.p("karthik"), IND, b"x", "audio/webm")
        self.assertEqual((n["said"], n["lines"]), ("பர்னர் 2 weak", ["Burner 2 is weak.", "Murugan comes at 3 PM"]))
        self.assertEqual([x[0] for x in sent], ["/v2/dictate"])
        self.assertIn('{"word": "Murugan"}', sent[0][1])

    def test_a_handover_with_no_speech_is_refused(self):
        with mock.patch.object(kitchen.dictate.demo, "live_mode", return_value=True), \
                mock.patch.object(kitchen.sarvam, "_post", return_value=(200, b'{"text": "", "transcript": "", "output": {"text": null, "degraded": null}}', 5)):
            with self.assertRaises(engine.Refuse):
                kitchen.handover(self.p("karthik"), IND, b"x", "audio/webm")
        self.assertEqual(kitchen.notes(self.p("karthik"), IND), [])

    def test_a_handover_note_stays_with_its_outlet(self):
        said = {"transcript": "Burner 2 is weak, call the mechanic", "language_code": "en-IN", "model": "saaras:v4"}
        with mock.patch.object(kitchen.dictate.demo, "live_mode", return_value=True), mock.patch.object(kitchen.sarvam, "transcribe", return_value=said), \
                mock.patch.object(kitchen.sarvam, "dictate_clip", side_effect=kitchen.sarvam.SarvamError("busy")), \
                mock.patch.object(kitchen.sarvam, "chat", return_value={"content": "- Burner 2 is weak\n- Call the mechanic"}):
            kitchen.handover(self.p("karthik"), IND, b"x", "audio/webm")  # Dictate is busy, so it's written the plain way
        self.assertEqual(kitchen.notes(self.p("vijay"), IND)[0]["lines"], ["Burner 2 is weak", "Call the mechanic"])
        self.assertEqual(kitchen.notes(self.p("vijay"), KOR), [])
        self.assertEqual(kitchen.handover(self.p("karthik"), IND)["lines"][1], "Paneer: 12 kg received")
        self.assertEqual([n["sample"] for n in kitchen.notes(self.p("karthik"), IND)], [True, False])
        with self.assertRaises(access.Denied):
            kitchen.notes(self.p("murugan"), IND)
        with mock.patch.dict(os.environ, {"BOT_OPEN": ""}), mock.patch.object(speech, "ready", return_value=True):
            self.assertEqual(self.api("karthik", "handover", outlet=IND).status_code, 200)  # the sample is open to all
            self.assertEqual(self.web.post("/api/handover", data={"audio": (io.BytesIO(b"x"), "a.webm", "audio/webm")}).status_code, 401)

    def test_boards_go_when_the_restaurant_does(self):
        kitchen.brief(self.ws, IND)
        self.assertTrue(os.listdir(kitchen.folder()))
        kitchen.forget(self.ws)
        self.assertFalse(os.listdir(kitchen.folder()))


class Cover(Base):
    def test_a_gap_is_found_and_filled(self):
        before = self.days()
        self.gap()
        self.assertEqual(self.days()["covered"], before["covered"] - 1)
        m = self.p("murugan")
        deal = engine.take(engine.answer(m, self.ringing("murugan")["id"]), m, "extra", 1300)
        self.assertEqual(deal["rupees"], 1300)
        self.assertEqual(self.days()["covered"], before["covered"])
        self.assertEqual(view.state(m, None)["hisaab"]["extra"], 1300)

    def test_one_phone_at_a_time_then_the_manager(self):
        self.gap()
        for key in ("murugan", "senthil"):
            self.assertEqual(store.db().one("select count(*) n from calls where ws=? and state='ringing'", self.ws)["n"], 1)
            c = engine.answer(self.p(key), self.ringing(key)["id"])
            engine.decline(c, self.p(key), "busy")
            engine.end(c["id"])
        self.assertEqual(view.state(self.p("karthik"), None)["covers"][0]["state"], "manager")

    def test_pay_outside_the_limit_is_refused_whatever_was_said(self):
        self.gap()
        m = self.p("murugan")
        c = engine.answer(m, self.ringing("murugan")["id"])
        for rs in (0, 100, 1501, 99999):
            with self.assertRaises(engine.Refuse):
                engine.take(c, m, "extra", rs)
        self.assertIsNone(store.db().one("select 1 from ledger where call=?", c["id"]))

    def test_no_day_off_on_a_blocked_day(self):
        c = self.gap()
        for day in engine.offers(c, self.p("murugan"))["days"]:
            self.assertNotIn(dt.date.fromisoformat(day).weekday(), engine.rules(self.ws)["no_off"])

    def test_dropping_a_covered_shift_takes_the_deal_back(self):
        for kind, rs in (("extra", 1300), ("day_off", None)):
            self.ws = engine.create_demo()
            cover, m = self.gap(), self.p("murugan")
            before = engine.hisaab(self.ws, [m])[m["id"]]
            day = None if rs else engine.offers(cover, m)["days"][0]
            engine.take(engine.answer(m, self.ringing("murugan")["id"]), m, kind, rs, day)
            engine.cannot_come(m, self.tomorrow("murugan")["id"], "changed plans")
            after = engine.hisaab(self.ws, [m])[m["id"]]
            self.assertEqual([after[k] for k in ("extra", "absent", "total")], [before[k] for k in ("extra", "absent", "total")])
            if day:
                self.assertEqual(engine.shifts(self.ws, day, day, who=m["id"])[0]["state"], "planned")

    def test_the_shift_goes_to_one_person_only(self):
        c = self.gap()
        m, i = self.p("murugan"), self.p("senthil")
        call = engine.answer(m, self.ringing("murugan")["id"])
        engine.take(call, m, "extra", 1300)
        with self.assertRaises(engine.Refuse):
            engine.take({**call, "cover": c["id"]}, i, "extra", 1300)

    def test_a_raised_offer_calls_everyone_again_once(self):
        c = self.gap()
        for key in ("murugan", "senthil"):
            x = engine.answer(self.p(key), self.ringing(key)["id"])
            engine.decline(x, self.p(key))
            engine.end(x["id"])
        engine.decide(self.p("karthik"), c["id"], "raise", 2000)
        self.assertTrue(self.ringing("murugan"))
        self.assertEqual(engine.rules(self.ws)["max_extra"], 1500)

    def test_too_early_to_check_in(self):
        s = engine.shifts(self.ws, engine.iso(), engine.iso(), who=self.p("ramesh")["id"])[0]
        store.db().run("update shifts set state='confirmed' where id=?", s["id"])
        with mock.patch.object(engine, "now", lambda: engine.begins(s) - dt.timedelta(hours=3)), self.assertRaises(engine.Refuse):
            engine.check_in(self.p("ramesh"), s["id"])
        with mock.patch.object(engine, "now", lambda: engine.begins(s) - dt.timedelta(minutes=30)):
            engine.check_in(self.p("ramesh"), s["id"])



class Loop(Base):
    """What happens when the call doesn't simply end in a yes."""
    def setUp(self):
        super().setUp()
        store.db().run("update ws set demo=0, created=0, checked=? where id=?", json.dumps({"check": engine.iso(), "day": engine.iso(), **{"flow:" + k: engine.iso() for k in flows.settings(self.ws)}}), self.ws)  # today's own calls are over, whatever time the tests run

    def at(self, minutes=0, moment=None):
        """Lets the clock run as if it were this many minutes from now, or at one moment."""
        t = moment or engine.now() + dt.timedelta(minutes=minutes)
        a, b = mock.patch.object(engine, "now", lambda: t), mock.patch.object(engine.time, "time", lambda: t.timestamp())
        with a, b:
            engine.tick(self.ws)

    def ask(self, key, state="done"):
        c = self.ringing(key)
        if state == "done":
            engine.answer(self.p(key), c["id"])
        engine.end(c["id"], state)
        return c

    def cover(self):
        return store.db().one("select * from covers where ws=? order by rowid desc", self.ws)

    def said(self, key):
        return next(x for x in json.loads(self.cover()["people"]) if x["id"].endswith("." + key))

    def test_no_answer_is_tried_once_more_then_the_manager(self):
        self.gap()
        self.ask("murugan", "missed")
        self.ask("senthil", "missed")
        self.assertEqual(self.cover()["state"], "calling")
        self.assertIsNone(self.ringing("murugan"))
        self.at(3)
        self.ask("murugan", "missed")
        self.at(3)
        self.ask("senthil", "missed")
        self.at(9)
        self.assertEqual(self.cover()["state"], "manager")

    def test_a_missed_call_can_be_returned(self):
        c = self.gap()
        self.ask("murugan", "missed")
        self.ask("senthil", "declined")
        self.assertEqual(view.state(self.p("murugan"), None)["missed"][0]["id"], c["id"])
        self.assertEqual(self.api("murugan", "do", kind="call_back", id=c["id"]).status_code, 200)
        m = self.p("murugan")
        engine.take(engine.answer(m, self.ringing("murugan")["id"]), m, "extra", 1200)
        self.assertEqual(view.state(self.p("senthil"), None)["missed"], [])
        with self.assertRaises(engine.Refuse):
            engine.call_back(self.p("senthil"), c["id"])

    def test_a_person_never_called_cannot_ring_back(self):
        c = self.gap()
        with self.assertRaises(engine.Refuse):
            engine.call_back(self.p("selvi"), c["id"])

    def test_call_me_later(self):
        self.gap()
        c = engine.answer(self.p("murugan"), self.ringing("murugan")["id"])
        self.assertEqual(engine.later(c, self.p("murugan"), 10), 10)
        engine.end(c["id"])
        self.ask("senthil", "declined")
        self.at(5)
        self.assertIsNone(self.ringing("murugan"))
        self.assertEqual(self.cover()["state"], "calling")
        self.at(11)
        self.assertTrue(self.ringing("murugan"))

    def test_nobody_is_rung_while_on_another_call(self):
        talk = engine.open_talk(self.p("murugan"))
        self.gap()
        self.assertIsNone(self.ringing("murugan"))
        self.ask("senthil", "declined")
        self.assertEqual(self.cover()["state"], "calling")
        engine.end(talk["id"])
        self.at()
        self.assertTrue(self.ringing("murugan"))

    def test_nobody_is_booked_twice_in_a_day(self):
        """Two shifts are empty on the same day and the same person is lined up for both."""
        self.gap()
        engine.cannot_come(self.p("kavitha"), self.tomorrow("kavitha")["id"])
        self.assertTrue(self.ringing("senthil"))  # Murugan's phone is busy with the first one
        i, m = self.p("senthil"), self.p("murugan")
        other = engine.answer(i, self.ringing("senthil")["id"])
        engine.take(other, i, "extra", 1400)
        with self.assertRaises(engine.Refuse):
            engine.take({**other, "cover": store.db().one("select cover from calls where id=?", self.ringing("murugan")["id"])["cover"]}, i, "extra", 1400)
        c = self.ringing("murugan")
        engine.end(c["id"], "declined")
        self.assertIsNone(self.ringing("senthil"))
        k = store.db().one("select * from covers where id=?", c["cover"])
        self.assertEqual((k["state"], [x["why"] for x in json.loads(k["people"]) if x["id"] == i["id"]]), ("manager", ["Already working that day"]))
        self.assertEqual(len([s for s in engine.shifts(self.ws, engine.iso(1), engine.iso(1), who=m["id"]) if s["state"] in engine.WORKING]), 0)

    def test_i_can_come_after_all(self):
        r, s = self.p("ramesh"), self.tomorrow("ramesh")
        before, missed = self.days(), engine.hisaab(self.ws, [r])[r["id"]]["absent"]
        self.gap()
        live = engine.answer(self.p("murugan"), self.ringing("murugan")["id"])
        self.assertTrue([x for x in view.state(r, None)["shifts"] if x["id"] == s["id"]][0]["back"])
        self.assertEqual(self.api("ramesh", "do", kind="come_back", id=s["id"]).status_code, 200)
        self.assertEqual((self.tomorrow("ramesh")["id"], self.days()["covered"], self.days()["total"]), (s["id"], before["covered"], before["total"]))
        with self.assertRaisesRegex(engine.Refuse, "Nobody is needed"):
            engine.take(live, self.p("murugan"), "extra", 1200)
        self.assertEqual(engine.hisaab(self.ws, [r])[r["id"]]["absent"], missed)

    def test_too_late_to_come_back(self):
        s = self.tomorrow("ramesh")
        self.gap()
        m = self.p("murugan")
        engine.take(engine.answer(m, self.ringing("murugan")["id"]), m, "extra", 1200)
        with self.assertRaisesRegex(engine.Refuse, "already agreed"):
            engine.come_back(self.p("ramesh"), s["id"])
        with self.assertRaises(access.Denied):
            engine.come_back(self.p("selvi"), s["id"])

    def test_evening_check_no_answer(self):
        s = self.tomorrow("ramesh")
        store.db().run("update shifts set state='done' where ws=? and day=?", self.ws, engine.iso())  # or a shift that starts during the test rings too
        engine.start_check(None, self.ws)
        self.ask("ramesh", "missed")
        self.assertEqual(view.state(self.p("karthik"), None)["unreached"], [])
        self.at(5)
        self.assertIsNone(self.ringing("ramesh"))
        self.at(11)
        self.ask("ramesh", "missed")
        self.at(30)
        self.assertIsNone(self.ringing("ramesh"))
        self.assertEqual([x["name_of"] for x in view.state(self.p("karthik"), None)["unreached"]], ["Ramesh"])
        engine.check_one(self.p("karthik"), s["id"])
        self.assertTrue(self.ringing("ramesh"))
        engine.confirm_shift(self.p("ramesh"), s["id"])  # a tap settles it, so the phone stops
        self.assertIsNone(self.ringing("ramesh"))
        self.assertEqual(view.state(self.p("karthik"), None)["unreached"], [])

    def test_a_picked_person_is_asked_and_can_refuse(self):
        self.gap()
        sid, k = self.cover()["shift"], self.p("karthik")
        for rs in (100, 9999):
            with self.assertRaises(engine.Refuse):
                engine.pick(k, sid, self.p("senthil")["id"], rs)
        engine.pick(k, sid, self.p("senthil")["id"], 1600)
        self.assertIsNone(self.ringing("murugan"))
        self.assertIsNone(engine.shift(self.ws, sid)["person"])
        self.ask("senthil", "declined")
        self.assertEqual(self.cover()["state"], "manager")
        engine.pick(k, sid, self.p("murugan")["id"], 1300, agreed=True)
        self.assertEqual(engine.shift(self.ws, sid)["person"], self.p("murugan")["id"])
        self.assertEqual(view.state(self.p("murugan"), None)["hisaab"]["extra"], 1300)
        with self.assertRaises(access.Denied):
            engine.pick(self.p("murugan"), sid, self.p("senthil")["id"])

    def test_only_the_owner_can_go_past_the_limits(self):
        self.gap()
        engine.change_rule(self.p("vijay"), "max_covers", 1)
        sid, i = self.cover()["shift"], self.p("senthil")
        with self.assertRaisesRegex(engine.Refuse, "extra shifts"):
            engine.pick(self.p("karthik"), sid, i["id"])
        engine.pick(self.p("vijay"), sid, i["id"])
        engine.take(engine.answer(i, self.ringing("senthil")["id"]), i, "extra", 1400)

    def test_a_firm_no_is_not_asked_again(self):
        self.gap()
        c = engine.answer(self.p("murugan"), self.ringing("murugan")["id"])
        engine.decline(c, self.p("murugan"), "Out of town", firm=True)
        engine.end(c["id"])
        c = engine.answer(self.p("senthil"), self.ringing("senthil")["id"])
        engine.decline(c, self.p("senthil"), "Wants more")
        engine.end(c["id"])
        engine.decide(self.p("karthik"), self.cover()["id"], "raise", 2000)
        self.assertIsNone(self.ringing("murugan"))
        c = engine.answer(self.p("senthil"), self.ringing("senthil")["id"])
        engine.decline(c, self.p("senthil"), "Family function", firm=True)
        engine.end(c["id"])
        with self.assertRaisesRegex(engine.Refuse, "Nobody is left"):
            engine.decide(self.p("karthik"), self.cover()["id"], "raise", 2500)
        self.assertEqual(self.cover()["state"], "manager")

    def test_late_is_phoned_before_being_replaced(self):
        s = next(x for x in engine.shifts(self.ws, engine.iso(1), engine.iso(1), IND) if x["station"] == "biryani" and x["person"])
        key, start = s["person"].split(".")[1], engine.begins(s)
        tomorrow = start.date()
        with mock.patch.object(engine, "today", lambda: tomorrow):
            store.db().run("update shifts set state='in' where ws=? and id!=? and state in ('planned','confirmed')", self.ws, s["id"])
            go = lambda m: self.at(moment=start + dt.timedelta(minutes=m))  # noqa: E731
            go(3)
            self.assertIsNone(self.ringing(key))
            go(6)
            c = self.ringing(key)
            self.assertEqual(c["kind"], "late")
            engine.answer(self.p(key), c["id"])
            store.db().run("update calls set outcome='yes', state='done' where id=?", c["id"])
            go(30)
            self.assertEqual(engine.shift(self.ws, s["id"])["state"], "confirmed" if s["state"] == "confirmed" else "planned")
            go(61)
            self.assertEqual(engine.shift(self.ws, s["id"])["state"], "absent")

    def test_night_calls_wait_unless_the_shift_is_early(self):
        engine.change_rule(self.p("vijay"), "quiet", True)
        night = dt.datetime.combine(engine.today(), dt.time(23, 30), engine.IST)
        with mock.patch.object(engine, "now", lambda: night):
            self.gap()
            self.assertIsNone(self.ringing("murugan"))
            self.assertTrue(view.state(self.p("karthik"), None)["covers"][0]["asleep"])
            engine.cannot_come(self.p("valli"), self.tomorrow("valli")["id"])
            self.assertTrue(self.ringing("saravanan") or store.db().one("select 1 from covers where ws=? and state='manager'", self.ws))
        self.at(moment=night + dt.timedelta(hours=7, minutes=31))
        self.assertTrue(self.ringing("murugan"))

    def test_when_the_shift_is_over_the_search_ends(self):
        c = self.gap()
        s, state = engine.shift(self.ws, c["shift"]), lambda: store.db().one("select state from covers where id=?", c["id"])["state"]
        self.at(moment=engine.ends(s) - dt.timedelta(minutes=30))
        engine.end(self.ringing("murugan")["id"], "missed") if self.ringing("murugan") else None
        self.at(moment=engine.ends(s) - dt.timedelta(minutes=29))
        self.assertEqual(state(), "manager")  # too little of it is left to call anyone
        self.at(moment=engine.ends(s) + dt.timedelta(minutes=1))
        self.assertEqual((state(), engine.shift(self.ws, s["id"])["state"]), ("stopped", "short"))

    def test_without_auto_calling_the_manager_still_hears(self):
        engine.change_rule(self.p("vijay"), "auto", False)
        engine.cannot_come(self.p("ramesh"), self.tomorrow("ramesh")["id"])
        self.assertEqual(self.cover()["state"], "manager")
        self.assertIsNone(self.ringing("murugan"))
        engine.find_cover(self.p("karthik"), self.ws, self.cover()["shift"])
        self.assertTrue(self.ringing("murugan"))

    def test_a_removed_person_leaves_no_ghost_shifts(self):
        r = self.p("ramesh")
        self.assertEqual(self.api("karthik", "team", remove=r["id"]).status_code, 200)
        self.assertEqual([s for s in engine.shifts(self.ws, engine.iso(1), engine.iso(13), who=r["id"]) if s["state"] in ("planned", "confirmed")], [])
        self.assertTrue(self.ringing("murugan"))

    def test_a_changed_shift_needs_a_new_yes(self):
        b = self.tomorrow("saravanan") if self.has("saravanan") else None
        x = b or self.tomorrow("murugan")
        key, other = ("saravanan", "prep") if b and b["station"] == "dosa" else ("saravanan", "dosa") if b else ("murugan", "biryani")
        store.db().run("update shifts set state='confirmed' where id=?", x["id"])
        engine.set_shift(self.p("karthik"), {"id": x["id"], "person": self.p(key)["id"], "day": x["day"], "station": other})
        self.assertEqual(engine.shift(self.ws, x["id"])["state"], "planned")
        self.assertTrue(self.ringing(key))

    def has(self, key):
        return any(s["state"] in ("planned", "confirmed") for s in engine.shifts(self.ws, engine.iso(1), engine.iso(1), who=f"{self.ws}.{key}"))


class Notices(Base):
    def setUp(self):
        super().setUp()
        self.out = []
        for x in (mock.patch.object(push, "_put", self.out.append),):
            x.start()
            self.addCleanup(x.stop)

    def to(self, key):
        return [m["title"] for pid, m in self.out if pid.endswith("." + key)]

    def test_everyone_hears_what_concerns_them(self):
        self.gap()
        self.assertEqual(self.to("murugan"), ["ஈரோடு மெஸ் கூப்பிடறாங்க"])
        m = self.p("murugan")
        engine.take(engine.answer(m, self.ringing("murugan")["id"]), m, "extra", 1300)
        self.assertEqual(self.to("ramesh"), [push.SAY["ta-IN"]["covered"]])
        self.assertEqual(self.to("karthik"), ["Murugan is covering"])
        self.assertEqual(self.to("divya") + self.to("senthil"), [])

    def test_nothing_is_sent_for_a_change_that_was_only_checked(self):
        a = agent.Agent(self.p("karthik"), engine.open_talk(self.p("karthik")))
        a.turn = 1
        a.act("mark_absent", json.dumps({"name": "Ramesh", "day": "tomorrow", "reason": "fever"}))
        self.assertEqual(self.out, [])
        self.assertEqual(self.tomorrow("ramesh")["state"], "planned")

    def test_the_owner_hears_when_the_manager_does_not_decide(self):
        c = self.gap()
        store.db().run("update covers set state='manager', asked_at=? where id=?", engine.time.time() - engine.OWNER_AFTER - 5, c["id"])
        self.out.clear()
        engine.tick(self.ws)
        engine.tick(self.ws)
        self.assertEqual(self.to("vijay"), ["A shift is still empty"])

    def test_the_first_messages_share_one_key(self):
        got = []
        ts = [threading.Thread(target=lambda: got.append(push.keys()[1])) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual((len(got), len(set(got))), (8, 1))

    def test_only_real_notification_services_are_accepted(self):
        k = {"p256dh": "a", "auth": "b"}
        for u in ("http://fcm.googleapis.com/x", "https://127.0.0.1/x", "https://evil.example/fcm.googleapis.com", "https://fcm.googleapis.com.evil.example/x", "https://fcm.googleapis.com:8080/x", "https://a@evil.example/"):
            self.assertEqual(self.api("murugan", "push", endpoint=u, keys=k).status_code, 400, u)
        self.assertEqual(self.api("murugan", "push", endpoint="https://fcm.googleapis.com/fcm/send/1", keys=k).status_code, 200)
        self.assertEqual(self.api("senthil", "push", endpoint="https://fcm.googleapis.com/fcm/send/1", keys=k).status_code, 200)
        self.assertEqual([x["person"].split(".")[1] for x in store.db().rows("select person from push")], ["senthil"])


class Pages(Base):
    def test_text_goes_out_compressed_and_comes_back_whole(self):
        import gzip
        for x in server.PAGES:  # each page opens by its own address, not only from inside the app
            self.assertEqual(self.web.get("/shift-cover/" + x).status_code, 200, x)
        plain = self.web.get("/shift-cover/schedule")
        small = self.web.get("/shift-cover/schedule", headers={"Accept-Encoding": "gzip"})
        self.assertNotIn("Content-Encoding", plain.headers)
        self.assertEqual(small.headers["Content-Encoding"], "gzip")
        self.assertEqual(gzip.decompress(small.data), plain.data)
        self.assertEqual(int(small.headers["Content-Length"]), len(small.data))
        again = self.web.get("/shift-cover/schedule", headers={"Accept-Encoding": "gzip", "If-None-Match": small.headers["ETag"]})
        self.assertEqual(again.status_code, 304)


class Pay(Base):
    def test_an_advance_counts_only_once_approved(self):
        g = self.p("kavitha")
        due = engine.hisaab(self.ws, [g])[g["id"]]["total"]
        engine.ask_advance(g, 1000)
        self.assertEqual(engine.hisaab(self.ws, [g])[g["id"]]["total"], due)
        row = store.db().one("select id from ledger where person=? and state='pending'", g["id"])
        with self.assertRaises(access.Denied):
            engine.settle(g, row["id"], True)
        engine.settle(self.p("karthik"), row["id"], True)
        self.assertEqual(engine.hisaab(self.ws, [g])[g["id"]]["total"], due - 1000)


class Access(Base):
    def test_staff_get_only_their_own_data(self):
        d = json.dumps(self.api("ramesh", "state").json, ensure_ascii=False)
        for word in ("Murugan", "Selvi", "max_extra", '"pay"', '"calls"', '"covers"'):
            self.assertNotIn(word, d)

    def test_a_manager_gets_only_their_outlet(self):
        d = self.api("karthik", "state?outlet=" + KOR).json
        self.assertEqual({x["outlet"] for x in d["shifts"]}, {IND})
        self.assertNotIn("Prakash", {x["name"] for x in d["pay"]})
        self.assertNotIn("Divya", {x["name"] for x in d["pay"]})

    def test_the_owner_gets_both(self):
        self.assertEqual({x["outlet"] for x in self.api("vijay", "state?outlet=all").json["shifts"]}, {IND, KOR})

    def test_taps_are_refused_by_role(self):
        other = store.db().one("select id from shifts where ws=? and outlet=? and day=?", self.ws, KOR, engine.iso(1))["id"]
        mine = self.tomorrow("selvi")["id"]
        for who, d in [("ramesh", {"kind": "limit", "key": "max_extra", "value": 9000}), ("karthik", {"kind": "limit", "key": "max_extra", "value": 9000}), ("karthik", {"kind": "cannot", "id": other}),
                       ("ramesh", {"kind": "cannot", "id": mine}), ("ramesh", {"kind": "approve_pay", "outlet": IND}), ("karthik", {"kind": "approve_pay", "outlet": KOR}), ("ramesh", {"kind": "check_team"})]:
            self.assertEqual(self.api(who, "do", **d).status_code, 403, (who, d))
        self.assertEqual(self.api("ramesh", "team", name="X", role="owner").status_code, 403)
        self.assertEqual(self.api("karthik", "team", name="X", role="manager", outlet=IND, lang="en-IN").status_code, 403)

    def test_no_sign_in_no_data(self):
        self.assertEqual(self.web.get("/api/state").status_code, 401)

    def test_calls_from_another_website_are_refused(self):
        ws = {"Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Key": "x", "Sec-WebSocket-Version": "13"}
        with mock.patch.dict(os.environ, BOT_URL="https://shift.example"), mock.patch.object(server.simple_websocket.Server, "accept", side_effect=ValueError("let in")):
            r = self.web.get("/api/live", base_url="ws://localhost", headers={**ws, "Origin": "https://evil.example"})
            self.assertEqual(r.status_code, 403)
            with self.assertRaisesRegex(ValueError, "let in"):
                server.app.testing = True
                self.web.get("/api/live", base_url="ws://localhost", headers={**ws, "Origin": "https://shift.example"})

    def test_who_can_read_a_call(self):
        """The owner reads every call. A manager reads their own, and calls about shifts at their outlet."""
        staff, lead = engine.open_talk(self.p("ramesh")), engine.open_talk(self.p("karthik"))
        for c, text in ((staff, "private words"), (lead, "raise my limit")):
            engine.line(c["id"], "them", text)
            engine.line(c["id"], "bot", "ok")
            engine.end(c["id"])
        self.gap()
        work = self.ringing("murugan")
        sees = {(k, x["id"]): self.api(k, "call/" + x["id"]).status_code == 200 for k in ("vijay", "karthik", "divya", "ramesh", "murugan") for x in (staff, lead, work)}
        self.assertEqual({k for k, v in sees.items() if v}, {("vijay", staff["id"]), ("vijay", lead["id"]), ("vijay", work["id"]), ("karthik", lead["id"]), ("karthik", work["id"])})
        for k in ("vijay", "karthik", "divya"):
            self.assertEqual({c["id"] for c in self.api(k, "state?outlet=all").json["calls"]} & {staff["id"], lead["id"], work["id"]}, {i for (w, i), v in sees.items() if v and w == k})
        self.assertEqual((engine.readers(staff), engine.readers(lead), engine.readers(work)), (["Vijay"], ["Vijay"], ["Karthik", "Vijay"]))

    def test_a_removed_person_is_signed_out(self):
        t = store.new_session(self.p("mani"))
        self.assertEqual(self.api("karthik", "team", remove=self.p("mani")["id"]).status_code, 200)
        self.assertEqual(self.web.get("/api/state", headers={"Authorization": "Bearer " + t}).status_code, 401)


class Voice(Base):
    def on(self, key):
        self.gap()
        return agent.Agent(self.p(key), engine.answer(self.p(key), self.ringing(key)["id"]))

    def names(self, a):
        return {t["function"]["name"] for t in a.tools()}

    def test_a_deal_is_saved_only_after_a_yes(self):
        a = self.on("murugan")
        a.hears("1300 kudunga", "ta-IN")
        a.act("check_deal", '{"kind":"extra","rupees":1300}')
        self.assertFalse(a.done)
        a.hears("ok", "ta-IN")
        a.settle("ok")
        self.assertTrue(a.done)
        self.assertEqual(store.db().one("select amount from ledger where call=?", a.call["id"])["amount"], 1300)

    def test_a_question_or_a_no_is_not_a_yes(self):
        a = self.on("murugan")
        for n, (label, left) in enumerate((("OTHER", True), ("", True), ("NO", False))):
            a.hears("1300", "ta-IN")
            if not n:
                a.act("check_deal", '{"kind":"extra","rupees":1300}')
            a.hears("can I come at 3 instead", "ta-IN")
            with mock.patch.object(a, "label", return_value=label):
                a.settle("can I come at 3 instead")
            self.assertEqual((bool(a.done), bool(a.staged)), (False, left))

    def test_answering_the_phone_is_not_a_promise_to_come(self):
        a = agent.Agent(self.p("ramesh"), engine.open_talk(self.p("ramesh")))
        a.hears("हां बोलो", "hi-IN")
        self.assertEqual(a.coming(engine.iso(1)), "UNCLEAR")

    def test_it_cannot_say_saved_when_nothing_was(self):
        a, said = self.on("murugan"), [[("text", "Done, it's confirmed. See you.")], [("text", "Is ₹1300 fine for you?")]]
        a.hears("hmm", "en-IN")
        with mock.patch.object(speech, "stream_chat", lambda *_, **__: iter(said.pop(0))):
            out = "".join(v for k, v in a.think(threading.Event(), []) if k == "text")
        self.assertEqual(out, "Is ₹1300 fine for you?")

    def test_what_each_role_can_do_by_voice(self):
        by = {k: self.names(agent.Agent(self.p(k), engine.open_talk(self.p(k)))) for k in ("ramesh", "karthik", "vijay")}
        self.assertFalse(by["ramesh"] & {"change_limit", "raise_offer", "look_pay", "put_on_shift", "settle_advance"})
        self.assertFalse(by["ramesh"] & {"add_person", "change_station", "change_shift_time"})
        self.assertNotIn("answer_limit_request", by["karthik"])
        self.assertIn("change_limit", by["vijay"])

    def test_a_tool_the_role_lacks_is_refused(self):
        a = agent.Agent(self.p("ramesh"), engine.open_talk(self.p("ramesh")))
        a.hears("make the limit 9000", "en-IN")
        a.act("change_limit", '{"limit":"max_extra","value":9000}')
        a.hears("yes", "en-IN")
        a.settle("yes")
        self.assertEqual(engine.rules(self.ws)["max_extra"], 1500)

    def test_the_agent_never_receives_other_peoples_pay(self):
        text = agent.Agent(self.p("ramesh"), engine.open_talk(self.p("ramesh"))).system()
        for x in ("murugan", "kavitha"):
            self.assertNotIn(self.p(x)["name"], text)
        self.assertNotIn("1,500", text)

    def test_a_call_addresses_only_the_person_on_the_line(self):
        vijay = agent.Agent(self.p("vijay"), engine.open_talk(self.p("vijay")))
        text = vijay.system()
        self.assertIn("You are talking to Vijay", text)
        self.assertIn("Address them only as Vijay", text)
        self.assertEqual(vijay.addressed("வணக்கம் திவ்யா, நாளைக்கு யாரு வராங்க?"), "வணக்கம் விஜய், நாளைக்கு யாரு வராங்க?")
        self.assertEqual(vijay.addressed("Hi Divya, tomorrow looks fine."), "Hi Vijay, tomorrow looks fine.")
        self.assertEqual(vijay.addressed("Divya is the manager at Koramangala."), "Divya is the manager at Koramangala.")
        ramesh = agent.Agent(self.p("ramesh"), engine.open_talk(self.p("ramesh"))).system()
        self.assertNotIn("Divya", ramesh)
        self.assertIn("The manager is Karthik", ramesh)
        self.assertIn("Address them only as Ramesh", ramesh)
        palani = agent.Agent(self.p("palani"), engine.open_talk(self.p("palani"))).system()
        self.assertIn("The manager is Divya", palani)
        self.assertNotIn("Karthik", palani)
        murugan = agent.Agent(self.p("murugan"), engine.open_talk(self.p("murugan"))).system()
        self.assertIn("The manager is Karthik", murugan)
        self.assertNotIn("Divya", murugan)
        opening = agent.Agent(self.p("vijay"), engine.open_talk(self.p("vijay")))
        self.assertIn("விஜய்", opening.opening())
        self.assertNotIn("திவ்யா", opening.hello or "")
        with mock.patch.object(speech, "stream_chat", side_effect=lambda *a, **k: iter([("text", "சொல்லுங்க.")])):
            list(opening.think(threading.Event(), []))
        self.assertEqual(opening.greeted[1], "Hi Vijay.")  # they called, so the English doesn't say who was calling

    def test_a_clear_no_counts_even_if_the_model_forgets_to_save_it(self):
        a = self.on("murugan")
        a.hears("I'm out of town", "en-IN")
        with mock.patch.object(a, "label", lambda q: "NO"):
            a.left()
        engine.end(a.call["id"])
        p = next(x for x in json.loads(store.db().one("select people from covers where ws=? order by rowid desc", self.ws)["people"]) if x["name"] == "Murugan")
        self.assertEqual((p["state"], p["firm"]), ("no", True))

    def test_an_unfinished_absence_reaches_the_manager(self):
        a = agent.Agent(self.p("ramesh"), engine.open_talk(self.p("ramesh")))
        a.hears("I'm unwell", "en-IN")
        with mock.patch.object(a, "label", return_value="UNCLEAR"), mock.patch.object(speech, "english", lambda t, *_: t):
            a.act("cannot_come", '{"day":"tomorrow","reason":"unwell"}')
        a.left()
        self.assertTrue(any("May not be coming" in n["text"] for n in view.state(self.p("karthik"), None)["notes"]))


class Setup(Base):
    """Limits, timings and new people, by voice and by tap."""
    def talk(self, key):
        a = agent.Agent(self.p(key), engine.open_talk(self.p(key)))
        a.turn = 1
        return a

    def yes(self, a):
        a.hears("ஆமா சரி", "ta-IN")
        return a.settle("ஆமா சரி")

    def do(self, a, tool, **k):
        return a.act(tool, json.dumps(k))

    def test_the_owner_changes_a_limit_after_a_yes(self):
        a = self.talk("vijay")
        r = self.do(a, "change_limit", limit="max_extra", value=1800)
        self.assertIn("offered extra pay", r["what_it_means"])
        self.assertIn("only a day off", engine.effect(self.ws, "max_extra", 1000))
        self.assertEqual(engine.rules(self.ws)["max_extra"], 1500)
        self.assertTrue(self.yes(a))
        self.assertEqual(view.state(self.p("vijay"), "all")["limits"]["max_extra"], 1800)

    def test_every_limit_on_the_screen_can_be_changed_by_voice(self):
        for tool, args, key, want in (("change_limit", {"limit": "min_rest", "value": 9}, "min_rest", 9), ("change_limit", {"limit": "max_covers", "value": 3}, "max_covers", 3), ("change_limit", {"limit": "paid_leaves", "value": 2}, "paid_leaves", 2),
                                      ("change_limit", {"limit": "check_at", "value": 19}, "check_at", 19), ("change_calling", {"setting": "auto", "on": False}, "auto", False), ("change_calling", {"setting": "quiet", "on": True}, "quiet", True),
                                      ("change_days_off", {"day": "Friday", "can_take_off": False}, "no_off", [4, 5, 6])):
            a = self.talk("vijay")
            self.do(a, tool, **args)
            self.yes(a)
            self.assertEqual(engine.rules(self.ws)[key], want, tool)

    def test_values_that_make_no_sense_are_refused(self):
        a = self.talk("vijay")
        for tool, args in (("change_limit", {"limit": "max_extra", "value": 50000}), ("change_limit", {"limit": "min_rest", "value": 2}), ("change_station", {"station": "meals", "outlet": IND, "start": "10:00"}),
                           ("change_station", {"station": "parotta", "outlet": IND, "start": "22:00", "end": "23:00"}), ("change_station", {"station": "parotta", "outlet": IND, "start": "noon"}), ("raise_offer", {"rupees": 9000, "station": "parotta", "day": "tomorrow"})):
            self.assertTrue({"refused", "error"} & set(self.do(a, tool, **args)), (tool, args))
        self.assertFalse(a.staged)

    def test_a_manager_asks_and_the_owner_decides(self):
        a = self.talk("karthik")
        self.do(a, "change_limit", limit="max_extra", value=2000)
        self.yes(a)
        self.assertEqual(engine.rules(self.ws)["max_extra"], 1500)
        self.assertEqual(view.state(self.p("divya"), None)["asks"], [])
        ask = view.state(self.p("vijay"), "all")["asks"][0]
        self.assertEqual(self.api("karthik", "do", kind="settle_ask", id=ask["id"], yes=True).status_code, 403)
        o = self.talk("vijay")
        self.do(o, "answer_limit_request", name="Karthik", agree=True)
        self.yes(o)
        self.assertEqual(engine.rules(self.ws)["max_extra"], 2000)
        self.assertEqual(view.state(self.p("vijay"), "all")["asks"], [])

    def test_a_manager_cannot_ask_for_the_other_outlet(self):
        with self.assertRaises(access.Denied):
            engine.ask_limit(self.p("karthik"), "stations", {"outlet": KOR, "station": "dosa", "start": 480})

    def test_new_hours_move_coming_shifts_and_ask_again(self):
        was = [s for s in engine.shifts(self.ws, engine.iso(1), engine.iso(13), IND) if s["station"] == "parotta"]
        a = self.talk("vijay")
        self.do(a, "change_station", station="parotta", outlet=IND, start="4 pm")
        self.yes(a)
        for s in was:
            x = engine.shift(self.ws, s["id"])
            self.assertEqual((x["start"], x["end"], x["state"]), (960, 1380, "planned"))
        other = next(s for s in engine.shifts(self.ws, engine.iso(1), engine.iso(1), KOR) if s["station"] == "parotta")
        self.assertEqual(other["start"], 900)
        engine.set_shift(self.p("karthik"), {"person": self.p("murugan")["id"], "day": engine.iso(1), "station": "parotta"})
        self.assertEqual(self.tomorrow("murugan")["start"], 960)

    def test_new_hours_never_cut_into_someones_rest(self):
        m, k = self.p("murugan"), self.p("karthik")
        for off in (3, 4):
            for s in engine.shifts(self.ws, engine.iso(off), engine.iso(off), who=m["id"]):
                store.db().run("delete from shifts where id=?", s["id"])
        engine.set_shift(k, {"person": m["id"], "day": engine.iso(3), "station": "parotta"})
        engine.set_shift(k, {"person": m["id"], "day": engine.iso(4), "station": "biryani"})
        with self.assertRaisesRegex(engine.Refuse, "hours of rest"):
            engine.change_rule(self.p("vijay"), "stations", {"outlet": IND, "station": "biryani", "start": 7 * 60})
        self.assertEqual(engine.hours(self.ws, IND, "biryani")["start"], 540)

    def test_one_shift_can_start_later(self):
        a = self.talk("karthik")
        self.do(a, "change_shift_time", name="Ramesh", day="tomorrow", start="16:30")
        self.yes(a)
        s = self.tomorrow("ramesh")
        self.assertEqual((s["start"], s["end"], s["state"]), (990, 1380, "planned"))
        self.assertTrue(self.ringing("ramesh"))
        self.assertEqual(engine.hours(self.ws, IND, "parotta")["start"], 900)

    def test_a_higher_offer_for_one_shift_while_still_calling(self):
        self.gap()
        a = self.talk("karthik")
        self.do(a, "raise_offer", rupees=2000, station="parotta", day="tomorrow")
        self.yes(a)
        self.assertEqual(store.db().one("select cap from covers where ws=? and state='calling'", self.ws)["cap"], 2000)
        self.assertEqual(engine.rules(self.ws)["max_extra"], 1500)

    def test_a_person_is_added_detail_by_detail(self):
        a = self.talk("vijay")
        r = self.do(a, "add_person", name="Kathir", name_own="கதிர்")
        self.assertEqual(r["still_need"][0], "what work they'll do")
        r = self.do(a, "add_person", station="parotta")
        self.assertEqual(r["still_need"], ["which outlet", "which language they speak", "monthly pay"])
        self.do(a, "add_person", outlet=KOR, language="Tamil")
        self.assertFalse(a.staged)
        r = self.do(a, "add_person", monthly_pay=2200)
        self.assertIn("can't be right", r["refused"])
        r = self.do(a, "add_person", monthly_pay=22000)
        for x in ("Kathir", "Parotta master", "Koramangala", "Tamil", "₹22,000"):
            self.assertIn(x, r["next"])
        self.assertEqual([v for _, v in r["card"]["fields"]], ["Parotta master", "Koramangala", "Parotta", "Tamil", "₹22,000"])
        self.assertIsNone(store.db().one("select 1 from people where ws=? and name='Kathir'", self.ws))
        a.turn += 1
        self.do(a, "add_person", monthly_pay=21000)  # corrected before the yes
        self.yes(a)
        p = store.db().one("select * from people where ws=? and name='Kathir'", self.ws)
        self.assertEqual((p["outlet"], p["pay"], p["lang"], json.loads(p["skills"]), p["own"]), (KOR, 21000, "ta-IN", ["parotta"], "கதிர்"))
        self.assertEqual((a.form, a.spelt(p)), ({}, "கதிர்"))

    def test_a_yes_to_something_never_set_up_saves_nothing(self):
        a = self.talk("vijay")
        self.do(a, "add_person", name="Kathir", station="parotta", outlet=KOR, language="Tamil", monthly_pay=22000)
        a.hears("இல்ல சம்பளம் 21000", "ta-IN")
        a._add("கதிர், parotta master, ₹21,000 சம்பளம், சரியா?")  # it said the new amount without using the tool
        self.assertFalse(self.yes(a))
        self.assertIsNone(store.db().one("select 1 from people where ws=? and name='Kathir'", self.ws))
        self.do(a, "add_person", monthly_pay=21000)
        a._add("கதிர், ₹21,000 சம்பளம், சரியா?")
        self.assertTrue(self.yes(a))
        self.assertEqual(store.db().one("select pay from people where ws=? and name='Kathir'", self.ws)["pay"], 21000)

    def test_a_call_says_where_it_is_from_and_who_asked(self):
        self.gap()
        m = self.p("murugan")
        b = agent.Agent(m, engine.answer(m, self.ringing("murugan")["id"]))
        o = b.opening()
        with mock.patch.object(speech, "stream_chat", lambda *_, **__: iter([("text", "நாளைக்கு shift பாக்க முடியுமா?")])):
            said = "".join(v for k, v in b.think(threading.Event(), []) if k == "text")
        self.assertEqual(said, "வணக்கம் முருகன், ஈரோடு மெஸ்-ல இருந்து கார்த்திக் சார்பா பேசறேன். நாளைக்கு shift பாக்க முடியுமா?")
        self.assertEqual([x["content"] for x in b.msgs if x["role"] == "assistant"], [said])
        self.assertIn("ஈரோடு மெஸ்-ல இருந்து கார்த்திக் சார்பா", o)  # it started by itself, so nobody is said to have asked
        self.assertIn("Ramesh can't come tomorrow", o)
        engine.check_one(self.p("vijay"), self.tomorrow("selvi")["id"])
        s = self.p("selvi")
        a = agent.Agent(s, engine.answer(s, self.ringing("selvi")["id"]))
        self.assertIn("விஜய் உங்களை கூப்பிட சொன்னாங்க", a.opening())
        self.assertIn("Vijay, the owner, asked for this call", a.system())
        for x in (o, a.opening()):
            self.assertNotRegex(x, r"\bAI\b|assistant")

    def test_a_second_call_carries_on_from_the_first(self):
        self.gap()
        m = self.p("murugan")
        c = engine.answer(m, self.ringing("murugan")["id"])
        engine.line(c["id"], "them", "I'm driving")
        engine.later(c, m, 10)
        engine.end(c["id"])
        engine.end(self.ringing("senthil")["id"], "declined")
        engine.call_back(m, store.db().one("select id from covers where ws=? and state in ('calling','manager')", self.ws)["id"])
        a = agent.Agent(m, engine.answer(m, self.ringing("murugan")["id"]))
        self.assertIn("carry on from where that call stopped", a.opening())
        self.assertIn("I'm driving", a.system())
        s = self.p("senthil")
        self.assertNotIn("I'm driving", agent.Agent(s, engine.open_talk(s)).system())  # what one person says never reaches another
        k = agent.Agent(self.p("karthik"), engine.open_talk(self.p("karthik")))
        self.assertIn("I'm driving", json.dumps(k.act("what_was_said", '{"name":"Murugan"}')))

    def test_a_clear_yes_is_set_up_without_waiting_for_the_model(self):
        self.gap()
        c = engine.answer(self.p("murugan"), self.ringing("murugan")["id"])
        a = agent.Agent(self.p("murugan"), c)
        a._add("நாளைக்கு parotta shift பாத்துக்க முடியுமா?")
        a.hears("சரி, வரேன்", "ta-IN")
        with mock.patch.object(speech, "stream_chat", lambda *_, **__: iter([("text", "மதியம் 3 மணில இருந்து, ₹1200 extra. ஓகேவா?")])):
            list(a.think(threading.Event(), []))
        self.assertIn("₹1,200", list(a.staged.values())[0]["say"])
        a.left()  # the line drops here: they said yes, so it must not be written down as a no
        self.assertIsNone(store.db().one("select outcome from calls where id=?", c["id"])["outcome"])
        a.hears("ஆமா", "ta-IN")
        self.assertTrue(a.settle("ஆமா"))
        self.assertEqual(store.db().one("select outcome from calls where id=?", c["id"])["outcome"], "yes")

    def asks_too_much(self):
        """Murugan wants 2000, and the most there is is 1500."""
        self.gap()
        c = engine.answer(self.p("murugan"), self.ringing("murugan")["id"])
        a = agent.Agent(self.p("murugan"), c)
        a._add("shift பாத்துக்க முடியுமா?")
        a.hears("2,000 ரூபாய் எக்ஸ்ட்ரா குடுத்தா வரேன்", "ta-IN")
        self.assertIn("1,500", a.do_check_deal(rupees=2000)["you_can_give"].replace("1500", "1,500"))
        return a, c

    def paid(self, c):
        return json.loads(store.db().one("select deal from covers where id=?", c["cover"])["deal"] or "{}").get("rupees")

    def test_a_yes_to_the_most_there_is_keeps_that_amount(self):
        a, c = self.asks_too_much()
        a._add("₹2000 extra தர முடியாதுங்க. ₹1500 extra தான் தர முடியும். அது ஓகேவா?")
        a.hears("சரி", "ta-IN")
        self.assertTrue(a.settle("சரி"))
        self.assertEqual(self.paid(c), 1500)

    def test_a_yes_to_the_refused_amount_saves_nothing(self):
        a, c = self.asks_too_much()
        a._add("₹2000 extra, ஓகேவா?")
        a.hears("சரி", "ta-IN")
        self.assertFalse(a.settle("சரி"))
        self.assertIsNone(self.paid(c))

    def test_an_amount_they_ask_for_is_always_checked(self):
        self.gap()
        a = agent.Agent(self.p("murugan"), engine.answer(self.p("murugan"), self.ringing("murugan")["id"]))
        a._add("shift பாத்துக்க முடியுமா?")
        for text, want in (("I will come if you give 2000 extra", 2000), ("who is this?", None), ("1200 or 1500?", None)):
            a.hears(text, "en-IN")
            self.assertEqual(a.names_pay(), want, text)
            a._add("சரிங்க, shift பாத்துக்க முடியுமா?")
        a.hears("give 2000", "en-IN")
        a.do_check_deal(rupees=2000)
        self.assertIsNone(a.names_pay())  # already on the table

    def test_it_never_goes_back_below_its_own_offer(self):
        a, c = self.asks_too_much()
        a.hears("what is the most you can give?", "en-IN")
        with mock.patch.object(a, "label", return_value="OTHER"):
            a.settle("what is the most you can give?")
        r = a.do_check_deal(rupees=1200)
        self.assertFalse(r["saved"])  # a question isn't a yes, even when it checks the same offer twice
        self.assertIn("1,500", r["next"])
        self.assertIsNone(self.paid(c))
        a._add("₹1500 தான், பாத்துக்க முடியுமா?")
        a.hears("1300 is fine", "en-IN")  # they named less themselves
        self.assertIn("1,300", a.do_check_deal(rupees=1300)["next"])

    def test_a_reply_that_could_not_be_read_saves_nothing(self):
        a, c = self.asks_too_much()
        a._add("₹1500 தான், பாத்துக்க முடியுமா?")
        a.hears("what is the most you can give?", "en-IN")
        with mock.patch.object(a, "label", return_value=""):  # Sarvam didn't answer
            self.assertFalse(a.settle("what is the most you can give?"))
        self.assertFalse(a.do_check_deal(rupees=1500)["saved"])
        self.assertIsNone(self.paid(c))

    def test_talking_over_the_offer_does_not_lower_it(self):
        a, c = self.asks_too_much()
        a._add("₹2000 extra முடியாது. …")  # cut off before the 1500 that's on their screen
        a.hears("சரி", "ta-IN")
        self.assertFalse(a.settle("சரி"))
        self.assertTrue(a.takes())
        self.assertEqual(a.offered(), 1500)

    def test_a_yes_is_set_up_with_the_amount_just_named(self):
        self.gap()
        a = agent.Agent(self.p("murugan"), engine.answer(self.p("murugan"), self.ringing("murugan")["id"]))
        for line, want in (("₹2000 முடியாது, ₹1500 extra தர முடியும், ஓகேவா?", 1500), ("shift பாத்துக்க முடியுமா?", None), ("₹900 தான், ஓகேவா?", None)):
            a._add(line)
            self.assertEqual(a.offered(), want, line)

    def test_a_question_or_a_day_off_is_not_taken_as_yes(self):
        self.gap()
        a = agent.Agent(self.p("murugan"), engine.answer(self.p("murugan"), self.ringing("murugan")["id"]))
        for line, text in (("shift பாத்துக்க முடியுமா?", "ஹலோ"), ("shift பாத்துக்க முடியுமா?", "சரி, 1500 குடுங்க"), ("பதிலா Monday leave எடுத்துக்கலாமா?", "சரி")):
            a._add(line)
            a.hears(text, "ta-IN")
            self.assertFalse(a.takes(), text)

    def test_the_owner_hears_about_managers_too(self):
        f = " ".join(agent.Agent(self.p("vijay"), engine.open_talk(self.p("vijay"))).facts())
        self.assertIn("Karthik (manager at Indiranagar)", f)
        self.assertIn("Calls the team started lately: Karthik", f)
        self.assertNotIn("Calls the team started", " ".join(agent.Agent(self.p("divya"), engine.open_talk(self.p("divya"))).facts()))

    def test_everything_it_offers_to_do_it_can_do(self):
        self.gap()
        calls = [engine.open_talk(self.p(k)) for k in ("ramesh", "karthik", "vijay")] + [engine.answer(self.p("murugan"), self.ringing("murugan")["id"])]
        for k, c in zip(("ramesh", "karthik", "vijay", "murugan"), calls):
            a = agent.Agent(self.p(k), c)
            for t in a.tools():
                self.assertTrue(hasattr(a, "do_" + t["function"]["name"]), t["function"]["name"])

    def test_a_correction_never_saves_the_old_amount(self):
        for tool, one, two in (("change_limit", {"limit": "max_extra", "value": 1800}, {"limit": "max_extra", "value": 1800}), ("give_advance", {"name": "Ramesh", "rupees": 1000}, {"name": "Ramesh", "rupees": 1000})):
            a = self.talk("vijay")
            self.do(a, tool, **one)
            a._add("சரியா?")
            a.hears("இல்ல, 1700", "ta-IN")
            with mock.patch.object(a, "label", return_value="OTHER"):
                self.assertFalse(a.settle("இல்ல, 1700"))
            self.assertFalse(self.do(a, tool, **two).get("saved"), tool)  # the model repeats itself; it still isn't a yes

    def test_details_are_read_out_of_plain_speech(self):
        a = agent.Agent(self.p("vijay"), engine.open_talk(self.p("vijay")), "person")
        for said, read, need in (("பேரு கதிர், பரோட்டா மாஸ்டர்", "NAME: Kathir\nNAME_OWN: கதிர்\nSTATION: parotta (parotta master)\nLANGUAGE: Tamil", 3), ("கோரமங்கலால", "OUTLET: koramangala", 2), ("மத்தவங்களுக்கு எவ்வளவு?", "NONE", 2), ("தமிழ், 22,000 ரூபாய்", "LANGUAGE: Tamil\nPAY: 22,000", 0)):
            a.hears(said, "ta-IN")
            replies = [[("text", read)], [("text", "சரிங்க.")]]
            with mock.patch.object(speech, "stream_chat", lambda *_, **__: iter(replies.pop(0))):
                list(a.think(threading.Event(), []))
            self.assertEqual(len(a.form_state()[1]), need, said)
        self.assertEqual((a.form["name"], a.form["pay"], a.form["outlet"], len(a.staged)), ("Kathir", 22000, KOR, 1))

    def test_no_and_a_new_amount_corrects_the_form(self):
        a = self.talk("karthik")
        self.do(a, "add_person", name="Bala", station="service", language="Tamil", monthly_pay=5000)
        a._add("₹5,000, சரியா?")
        a.turn += 1
        a.hears("இல்ல 15000", "ta-IN")
        with mock.patch.object(a, "label", return_value="NO"):
            self.assertFalse(a.settle("இல்ல 15000"))
        replies = [[("text", "NONE")], [("text", "பாலா, ₹15,000, சரியா?")]]
        with mock.patch.object(speech, "stream_chat", lambda *_, **__: iter(replies.pop(0))):
            list(a.think(threading.Event(), []))
        a.turn += 1
        self.assertTrue(self.yes(a))
        self.assertFalse(a.adding())
        self.assertEqual(store.db().one("select pay from people where ws=? and name='Bala'", self.ws)["pay"], 15000)

    def test_the_word_for_name_is_not_part_of_the_name(self):
        for own, en, want in (("பெருக்கதிர்", "Perukkathir", "கதிர்"), ("பேவ் கதிர்", "Pav Kathir", "கதிர்"), ("பெருமாள்", "Perumal", "பெருமாள்"), ("கதிர்", "Kathir", "கதிர்")):
            a = agent.Agent(self.p("vijay"), engine.open_talk(self.p("vijay")), "person")
            a.hears(own, "ta-IN")
            with mock.patch.object(speech, "stream_chat", lambda *_, **__: iter([("text", f"NAME: {en}\nNAME_OWN: {own}")])), mock.patch.object(speech, "spell", return_value=None):
                got = a.fill()
            self.assertEqual((got["name_own"], got["name"]), (want, "Perumal" if en == "Perumal" else got["name"]))
            self.assertIn(got["name"].lower(), ("kathir", "perumal"))

    def test_a_name_changes_only_when_one_is_said(self):
        a = agent.Agent(self.p("vijay"), engine.open_talk(self.p("vijay")), "person")
        for said, read, want in (("பேரு கதிர்", "NAME: Kathir\nNAME_OWN: கதிர்", "Kathir"), ("கோரமங்கலா, தமிழ்", "NAME: Katthi\nNAME_OWN: கத்தி\nOUTLET: koramangala", "Kathir"), ("இல்ல, கவின்னு பேரு", "NAME: Kavin\nNAME_OWN: கவின்", "Kavin")):
            a.hears(said, "ta-IN")
            replies = [[("text", read)], [("text", "சரிங்க.")]]
            with mock.patch.object(speech, "stream_chat", lambda *_, **__: iter(replies.pop(0))), mock.patch.object(speech, "spell", return_value=None):
                list(a.think(threading.Event(), []))
            self.assertEqual(a.form["name"], want)
        self.assertEqual((a.form["own"], a.form["outlet"]), ("கவின்", KOR))

    def test_the_english_spelling_matches_what_was_said(self):
        for a, b, same in (("Kathir", "Kadir", True), ("Kavin", "Kavitha", False), ("Bala", "Paala", True), ("Manikandan", "Manigandan", True), ("Selvi", "Senthil", False)):
            self.assertEqual(agent.sounds(a) == agent.sounds(b), same, a)

    def test_nobody_is_made_a_manager_by_mistake(self):
        for said, read, want in (("கல்பனா, கவுண்டர்", "NAME: Kalpana\nROLE: manager\nSTATION: counter", "staff"), ("ரவி, புது மேனேஜர்", "NAME: Ravi\nROLE: manager", "manager")):
            a = agent.Agent(self.p("vijay"), engine.open_talk(self.p("vijay")), "person")
            a.hears(said, "ta-IN")
            replies = [[("text", read)], [("text", "சரிங்க.")]]
            with mock.patch.object(speech, "stream_chat", lambda *_, **__: iter(replies.pop(0))):
                list(a.think(threading.Event(), []))
            self.assertEqual(a.form["role"], want)
        a.hears("தமிழ், 15000", "ta-IN")  # said outright, so it's kept even if the reading misses it
        with mock.patch.object(speech, "stream_chat", lambda *_, **__: iter([("text", "NONE")])):
            self.assertEqual(a.fill(), {"language": "ta-IN", "monthly_pay": 15000})

    def test_nothing_goes_into_the_form_on_a_guess(self):
        a = agent.Agent(self.p("vijay"), engine.open_talk(self.p("vijay")), "person")
        self.assertFalse(a.adding())  # it speaks first
        a.hears("பேரு கதிர், பரோட்டா மாஸ்டர்", "ta-IN")
        self.assertTrue(a.adding())
        r = self.do(a, "add_person", name="Kathir", station="parotta", outlet=IND, language="Tamil", monthly_pay=20000)
        self.assertEqual(r["still_need"], ["which outlet", "which language they speak", "monthly pay"])
        self.do(a, "add_person", stop=True)
        self.assertEqual((a.form, a.adding()), ({}, False))

    def test_adding_people_follows_the_role(self):
        a = self.talk("karthik")
        self.do(a, "add_person", name="Kathir", station="dosa", outlet=KOR, language="Tamil", monthly_pay=18000)
        self.yes(a)
        p = store.db().one("select * from people where ws=? and name='Kathir'", self.ws)
        self.assertEqual((p["role"], p["outlet"]), ("staff", IND))
        self.assertIn("already a Murugan", self.do(a, "add_person", name="murugan")["refused"])
        self.assertIn("doesn't have meals", self.do(a, "add_person", name="Bala", station="meals")["refused"])
        self.assertIn("error", self.do(self.talk("ramesh"), "add_person", name="Bala"))

    def test_the_form_and_the_voice_share_the_same_checks(self):
        ok = {"name": "Bala", "role": "staff", "outlet": KOR, "lang": "ta-IN", "pay": 20000, "skills": ["meals"]}
        for bad in ({"pay": 200}, {"name": "Murugan"}, {"skills": ["biryani"]}, {"name": "123"}):
            self.assertEqual(self.api("vijay", "team", **{**ok, **bad}).status_code, 409, bad)
        self.assertEqual(self.api("vijay", "team", **ok).status_code, 200)


class Language(Base):
    def test_a_borrowed_word_never_changes_the_language(self):
        for own, auto in (("இல்ல, தேங்க்ஸ்.", "Illa, thanks."), ("ஆமா, வரேன்.", "Aamaam, varen."), ("சரி, ஓகே, பை.", "Sari okay, bye."), ("ஓகே, தேங்க்யூ, பாய்.", "Okay. Thank you. Bye."), ("அட்வான்ஸ் எவ்வளோ?", "Advance evvalavu eduthirukken?"), ("எஸ்", "Yes.")):
            self.assertEqual(speech.choose(own, auto, "ta-IN"), (own, "ta-IN"), auto)

    def test_a_real_change_of_language_is_followed(self):
        self.assertEqual(speech.choose("கேன் யூ", "Can you list who is coming tomorrow?", "ta-IN", "ta-IN", 1.0), ("Can you list who is coming tomorrow?", "en-IN"))
        self.assertEqual(speech.choose("வாட்ஸ் ரன்னிங் லோ", "What's running low?", "ta-IN", "ta-IN", 1.0)[1], "en-IN")
        self.assertEqual(speech.choose("மட்டன் பிரியாணி ஃபினிஷ்", "Mutton biryani finished", "ta-IN", "ta-IN", 1.0)[1], "ta-IN")
        self.assertEqual(speech.choose("ஓகே", "Okay. Thank you.", "ta-IN", "en-IN"), ("Okay. Thank you.", "en-IN"))
        self.assertEqual(speech.choose("இல்ல, நான் வரேன்", "Illa, naan varen", "ta-IN", "en-IN")[1], "ta-IN")
        self.assertEqual(speech.choose("இங்கிலீஷ்ல பேசுங்க", "English la pesunga", "ta-IN")[1], "en-IN")

    def test_an_answer_in_the_wrong_language_is_never_spoken(self):
        for lines, want in (([[("text", "No problem, Lakshmi. Someone else will be called.")], [("text", "பரவால்லங்க, வேற ஆள கூப்பிடுறோம்.")]], "பரவால்லங்க, வேற ஆள கூப்பிடுறோம்."),
                            ([[("text", "Your shift is tomorrow evening.")]] * 2, "நாளைக்கு சாயங்காலம் shift.")):
            a = agent.Agent(self.p("lakshmi"), engine.open_talk(self.p("lakshmi")))
            a.hears("இல்ல, தேங்க்ஸ்", "ta-IN")
            with mock.patch.object(speech, "stream_chat", lambda *_, **__: iter(lines.pop(0))), mock.patch.object(speech, "translate", lambda *_: "நாளைக்கு சாயங்காலம் shift."):
                self.assertEqual("".join(v for k, v in a.think(threading.Event(), []) if k == "text"), want)

    def test_letters_of_another_script_are_caught(self):
        a = agent.Agent(self.p("vijay"), engine.open_talk(self.p("vijay")))
        self.assertTrue(a.astray("நாளைக்கு இண்டிरानगरல எல்லாரும் வராங்க."))
        self.assertFalse(a.astray("நாளைக்கு Indiranagar-ல 9 shift-உம் ஓகேங்க, ₹1200."))
        self.assertFalse(a.astray("ஓகே Vijay."))
        with mock.patch.object(speech, "spell", lambda t, to: "<" + t + ">"):
            self.assertEqual(speech.into("இண்டிरानगरல வராங்க", "ta-IN"), "இண்டி<रानगर>ல வராங்க")

    def test_times_are_said_the_way_people_say_them(self):
        self.assertEqual(speech.local("3 pm to 11 pm, சரியா?", "ta-IN"), "மதியம் 3 மணியில இருந்து ராத்திரி 11 மணி வரைக்கும், சரியா?")
        self.assertEqual(speech.local("afternoon 2 pm to night 10 pm வரைக்கும்", "ta-IN").count("afternoon"), 0)
        self.assertEqual(speech.local("காலை 7 am-க்கு வாங்க.", "ta-IN"), "காலை 7 மணிக்கு வாங்க.")
        self.assertEqual(speech.local("3 pm to 11 pm", "en-IN"), "3 pm to 11 pm")

        self.assertEqual(speech.local("2 pm to 10 pm, ठीक है?", "hi-IN"), "दोपहर 2 बजे से रात 10 बजे तक, ठीक है?")
        self.assertEqual(speech.local("ನಾಳೆ ಮಧ್ಯಾಹ್ನ 3 pm", "kn-IN").count("ಮಧ್ಯಾಹ್ನ"), 1)
        self.assertEqual(speech.local("రేపు 3 pm to 11 pm", "te-IN"), "రేపు మధ్యాహ్నం 3 గంటల నుంచి రాత్రి 11 గంటల వరకు")

    def test_everyone_coming_is_never_said_as_nobody_coming(self):
        self.assertEqual(speech.local("கோரமங்கலால யாரும் வரல.", "ta-IN"), "கோரமங்கலால எல்லாரும் வராங்க.")
        self.assertIn("யாரும் வரல", speech.local("நாளைக்கு parotta-க்கு யாரும் வரல.", "ta-IN"))

    def test_background_talk_is_not_passed_on(self):
        a = agent.Agent(self.p("murugan"), engine.open_talk(self.p("murugan")))
        a.hears("இங்கேயே ஊறக்கூடாது", "ta-IN")
        with mock.patch.object(a, "label", return_value="NO"):
            self.assertIn("refused", a.act("ask_manager", '{"message":"something odd"}'))
            a.keep_word()
        self.assertEqual(view.state(self.p("karthik"), None)["notes"], [])

    def test_names_and_amounts_are_read_well(self):
        self.assertEqual(speech.script("நாளைக்கு shift"), "ta-IN")
        self.assertTrue(speech.is_english("can you come tomorrow"))
        self.assertFalse(speech.is_english("naan varen"))
        self.assertEqual(speech.choose("", "I'm on the way, ten minutes", "ta-IN", "en-IN")[1], "en-IN")

    def test_nobody_is_paid_more_than_they_asked_for(self):
        self.gap()
        engine.pick(self.p("karthik"), store.db().one("select shift from covers where ws=? and state='calling'", self.ws)["shift"], self.p("murugan")["id"], 1600)
        a = agent.Agent(self.p("murugan"), engine.answer(self.p("murugan"), self.ringing("murugan")["id"]))
        a.hears("1400 குடுத்தா வரேன்", "ta-IN")
        a.act("check_deal", '{"kind":"extra","rupees":1600}')
        self.assertIn("₹1,400", list(a.staged.values())[0]["say"])


class Dhaba(Base):
    """The second sample: the same rules, another menu and four languages at one station."""

    def setUp(self):
        super().setUp()
        self.ws = engine.create_demo("dhaba")

    def test_the_two_restaurants_stay_apart(self):
        d = self.api("vijay", "state?outlet=all").json
        self.assertEqual((d["restaurant"], [o["id"] for o in d["outlets"]]), ("Delhi Dhaba", ["jayanagar", "whitefield"]))
        self.assertNotIn("dosa", d["stations"])
        self.assertEqual(self.api("rohit", "state?outlet=indiranagar").json["outlet"], "jayanagar")
        with self.assertRaises(engine.Refuse):
            engine.add_person(self.p("vijay"), "Asha", "staff", IND, "hi-IN", 15000, ["dosa"])

    def test_one_search_crosses_three_languages(self):
        engine.cannot_come(self.p("harpreet"), self.tomorrow("harpreet")["id"], "fever")
        said = []
        for k in ("manjunath", "selvam", "srinivas"):
            p = self.p(k)
            said.append(agent.Agent(p, engine.answer(p, self.ringing(k)["id"])).opening())
            engine.end(self.ringing(k) and self.ringing(k)["id"] or store.db().one("select id from calls where person=? and state='live'", p["id"])["id"])
        for text, own in zip(said, ("ದೆಹಲಿ ಢಾಬಾ", "டெல்லி தாபா", "ఢిల్లీ ధాబా")):
            self.assertIn(own, text)

    def test_every_station_is_staffed_every_day(self):
        for ws in (self.ws, engine.create_demo("erode")):
            for o in engine.place(ws).outlets:
                for day in range(8):
                    on = [s["station"] for s in engine.shifts(ws, engine.iso(day), engine.iso(day), o) if s["person"]]
                    for st, n in config.NEED[o].items():
                        self.assertGreaterEqual(on.count(st), n, (o, st, day))

    def test_every_name_can_be_written_in_every_language(self):
        for at in config.PLACES.values():
            for x in at.people:
                self.assertEqual({k: speech.script(v) for k, v in config.SPELT[x[1]].items()}, {k: k for k in config.LANGS if k != "en-IN"})


class Hearing(Base):
    """What a call does with pauses, stray sounds and other voices. Each case is from a real test call."""

    def call(self, key="vijay"):
        p, out = self.p(key), []
        x = live.Live.__new__(live.Live)
        with mock.patch.object(speech, "Mouth"), mock.patch.object(speech, "Ears"):
            x.__init__(mock.Mock(), p, engine.open_talk(p))
        x.mouth.busy.return_value = False
        x.said = lambda text, lang=None, note=None, press=False, other=None: out.append((text, note, other))
        return x, out

    def test_a_pause_in_the_middle_of_a_sentence_isnt_the_end_of_it(self):
        with mock.patch.object(live, "PAUSE", 0.05):
            x, out = self.call()
            x.final("उनका नाम।", "hi-IN")
            self.assertEqual(out, [])
            x.final("राज है।", "hi-IN")
            self.assertEqual([o[0] for o in out], ["उनका नाम। राज है।"])
            x.final("அவர் பேரு", "ta-IN")
            time.sleep(0.15)
            self.assertEqual(out[-1][0], "அவர் பேரு")  # they did stop there, so it's answered anyway
            self.assertEqual(len(out), 2)
        self.assertTrue(speech.unfinished("उनका नाम?"))
        self.assertFalse(speech.unfinished("क्या आप बता सकते हैं उनका नाम?"))
        self.assertFalse(speech.unfinished("1,20,000।"))

    def test_a_stray_sound_is_never_an_answer(self):
        x, out = self.call()
        x.a.msgs = [{"role": "assistant", "content": "நாளைக்கு வர்றீங்களா?"}]
        x.final("ல.", "ta-IN")
        self.assertEqual(out[0][0], "")
        self.assertIn("stray sound", out[0][1])
        x.a.msgs = [{"role": "assistant", "content": "சரிங்க."}]
        x.final("ல.", "ta-IN")
        self.assertEqual(len(out), 1)
        for t in ("ஆ.", "ಹಾ.", "ನಾ.", "हाँ", "5", "no"):
            self.assertFalse(speech.scrap(t), t)

    def test_one_sentence_in_another_language_doesnt_move_the_call(self):
        with mock.patch.object(speech.Ears, "_open"):
            now = ["hi-IN"]
            e = speech.Ears("hi-IN", lambda: now[0], [], [], None, None, None)
            for t in ("उनका मेन स्टेशन तंदूर।", "जयनगर में।"):
                self.assertEqual(e.pick(t, t)[1:], ("hi-IN", None))
            ta = "ப்ளீஸ், இந்த ஒரு தடவ மேட்ட மாத்தி விட்டுருங்க."
            text, lang, other = e.pick("प्लीज़ इंदा", ta)
            self.assertEqual((text, lang, other), ("प्लीज़ इंदा", "hi-IN", ta))
            self.assertEqual(e.pick("नान", "எனக்கு தமிழ் தான் வரும்ங்க")[1], "ta-IN")  # twice in a row: they mean it
            now[0] = "hi-IN"
            e.kept = 5
            self.assertEqual(e.pick("", "தமிழ்ல பேசுங்க")[1], "ta-IN")  # and so does asking

    def test_two_different_hearings_are_both_kept(self):
        with mock.patch.object(speech.Ears, "_open"):
            e = speech.Ears("ta-IN", lambda: "ta-IN", [], [], None, None, None)
            self.assertEqual(e.pick("சமோயா எவ்வளவு", "சம்பளம் எவ்ளோ பேசியிருக்க")[2], "சம்பளம் எவ்ளோ பேசியிருக்க")
        a = agent.Agent(self.p("karthik"), engine.open_talk(self.p("karthik")))
        a.hears("சமோயா எவ்வளவு", "ta-IN", "சம்பளம் எவ்வளவு")
        self.assertIn("சம்பளம் எவ்வளவு", a.nudge())
        a.hears("சரி", "ta-IN")
        self.assertNotIn("the same words may have been", a.nudge())

    def test_a_reply_goes_on_record_once_and_only_as_far_as_it_was_heard(self):
        x, _ = self.call()
        x.log = lambda who, text, lang: said.append(text)
        said = []
        x.saying = x.due = "one two three four five six seven eight"
        x.sent, x.until = 4.0, time.time() + 2
        x.a.last = {"content": x.saying}
        x.interrupt()
        x.settled()
        x.settled()
        self.assertEqual(said, ["one two three four …"])
        x.stop = live.threading.Event()
        x.saying = x.due = "all of it"
        x.until = 0
        x.settled()
        x.settled()
        self.assertEqual(said[1:], ["all of it"])


class Honest(Base):
    """It does what was asked, or says that it can't."""

    def talk(self, key):
        a = agent.Agent(self.p(key), engine.open_talk(self.p(key)))
        a.turn = 1
        return a

    def test_call_ramesh_calls_ramesh(self):
        a = self.talk("karthik")
        r = a.act("call_person", '{"name":"Ramesh"}')
        self.assertEqual(r["calling"], "Ramesh")
        c = self.ringing("ramesh")
        self.assertEqual((c["kind"], c["by"]), ("check", self.p("karthik")["id"]))
        self.assertIn("refused", a.act("call_person", '{"name":"Ramesh"}'))
        self.assertNotIn("call_person", [t["function"]["name"] for t in self.talk("ramesh").tools()])

    def test_everyones_pay_and_taking_someone_off_the_team(self):
        a = self.talk("karthik")
        r = a.act("look_pay", "{}")["due_so_far_this_month"]
        self.assertIn("Murugan", r)
        self.assertNotIn("Vijay", r)
        self.assertTrue(a.act("remove_person", '{"name":"Murugan"}')["possible"])
        self.assertEqual(self.p("murugan")["active"], 1)
        a.hears("ஆமா", "ta-IN")
        self.assertTrue(a.settle("ஆமா"))
        self.assertEqual(self.p("murugan")["active"], 0)
        self.assertEqual(self.api("murugan", "state").status_code, 401)

    def test_no_to_anything_else_ends_the_call(self):
        for q, t, end in (("ಬೇರೆ ಏನಾದ್ರೂ ಕೇಳ್ಬೇಕಿತ್ತಾ?", "ನಾ.", True), ("வேற ஏதாவது பாக்கணுமா?", "இல்லைங்க, நன்றி", True), ("और कुछ चाहिए?", "नहीं, बस", True), ("வேற ஏதாவது பாக்கணுமா?", "சம்பளம் எவ்ளோ?", False), ("நாளைக்கு வருவீங்களா?", "இல்ல", False), ("ఏమైనా shift వేయమంటారా?", "సరే, థాంక్స్", True)):
            a = self.talk("ramesh")
            a.msgs = [{"role": "assistant", "content": q}, {"role": "user", "content": t}]
            a.closing(t)
            a.replied()
            self.assertEqual(a.bye, end, t)

    def test_indiranagar_isnt_hindi(self):
        self.assertIsNone(re.search(agent.SAID["hi-IN"], "இந்திராநகர்"))
        self.assertTrue(re.search(agent.SAID["hi-IN"], "இந்தி பேசுவார்"))

    def test_every_way_of_adding_someone_opens_the_form(self):
        for t in ("ओके, मुझे एक और बंदा को ऐड करना पड़ेगा हमारी टीम पे।", "இன்னொரு ஒரு எம்ப்ளாயி ஆட் பண்ண முடியுமா?", "ಒಬ್ಬ ಹುಡುಗನ್ನ ಸೇರಿಸಬೇಕು", "ఒకరిని టీమ్‌లో యాడ్ చేయాలి", "add a new cook"):
            self.assertTrue(agent.JOINING.search(t), t)
        for t in ("मास्टर कल आएगा?", "ரமேஷ் நாளைக்கு வரானா?", "ಒಬ್ಬರೂ ಬಂದಿಲ್ವಾ?"):
            self.assertFalse(agent.JOINING.search(t), t)

    def test_work_and_names_are_never_guessed_from_another_answer(self):
        a = self.talk("vijay")
        a.form = {"name": "Raj"}
        for text, read, want in (("हाँ, हो ना।", "STATION: curry\nALSO: prep", {}), ("डोसा मास्टर", "STATION: prep", {"station": "dosa", "role": "staff"}), ("டிபன் போடுவாரு", "STATION: dosa", {"station": "dosa", "role": "staff"})):
            a.msgs = [{"role": "user", "content": text}]
            with mock.patch.object(speech, "stream_chat", lambda *x, **k: [("text", read)]):
                self.assertEqual(a.fill() or {}, want, text)
        a.form, a.taken = {}, "Kiran"
        a.msgs = [{"role": "user", "content": "biryani master"}]
        with mock.patch.object(speech, "stream_chat", lambda *x, **k: [("text", "NAME: Kiran B\nSTATION: biryani")]):
            self.assertNotIn("name", a.fill())

    def test_an_outlet_never_becomes_a_name(self):
        a = self.talk("vijay")
        for form in ({"name": "Raj"}, {}):
            a.form = dict(form)
            a.msgs = [{"role": "user", "content": "இந்திராநகர், தமிழ், 21000 ரூபாய்"}]
            with mock.patch.object(speech, "stream_chat", lambda *x, **k: [("text", "NAME: Indira\nNAME_OWN: இந்திரா\nOUTLET: indiranagar")]):
                got = a.fill()
            self.assertNotIn("name", got)
            self.assertEqual((got["outlet"], got["language"], got["monthly_pay"]), (IND, "ta-IN", 21000))
        a.msgs = [{"role": "user", "content": "இல்ல, இந்திரா. இந்திராநகர் தான்"}]
        with mock.patch.object(speech, "stream_chat", lambda *x, **k: [("text", "NAME: Indira\nNAME_OWN: இந்திரா")]):
            self.assertEqual(a.fill()["name"], "Indira")

    def test_nobody_is_added_until_they_are(self):
        a = self.talk("vijay")
        a.form = {"name": "Raj"}
        for t in ("राज को add कर दिया।", "ராஜ சேர்த்துட்டேன்.", "Raj has been added."):
            self.assertTrue(a.doubtful(t), t)
        for t in ("जी, राज को add कर रहा हूँ।", "ராஜ சேர்க்கட்டுமா?"):
            self.assertFalse(a.doubtful(t), t)

    def test_what_is_left_to_do_stays_out_of_the_record(self):
        a = self.talk("vijay")
        a.form = {"name": "Raj", "skills": ["parotta"], "outlet": IND, "lang": "ta-IN"}
        a.act("add_person", '{"monthly_pay":21000}')
        a.hears("சரி", "ta-IN")
        self.assertTrue(a.settle("சரி"))
        self.assertEqual(a.done, ["Raj is on the team now"])
        self.assertIn("offer to put them on one", a.msgs[-1]["content"])
        self.assertEqual(store.db().one("select name from people where id=?", a.cards[-1]["person"])["name"], "Raj")


class NewPhone(Base):
    def test_someone_new_gets_a_phone_and_can_be_called(self):
        r = self.api("karthik", "team", name="Raj", role="staff", lang="ta-IN", pay=24000, skills=["parotta"]).json
        self.assertIn(r["id"], self.api("vijay", "ringing").json["people"])
        x = self.api("vijay", "demo/phone", key=r["id"]).json
        self.assertEqual((x["name"], x["lang"]), ("Raj", "Tamil"))
        me = lambda: self.web.get("/api/state", headers={"Authorization": "Bearer " + x["token"]}).json  # noqa: E731
        self.assertEqual(me()["me"]["name"], "Raj")
        engine.cannot_come(self.p("ramesh"), self.tomorrow("ramesh")["id"], "fever")
        self.assertIsNotNone(me()["ring"])  # no shifts this week, so the first to be asked
        for who, key in (("ramesh", r["id"]), ("karthik", "vijay")):
            self.assertEqual(self.api(who, "demo/phone", key=key).status_code, 403)

    def test_pay_starts_on_the_day_someone_joins(self):
        x = engine.add_person(self.p("karthik"), "Raj", "staff", IND, "ta-IN", 24000, ["parotta"])
        self.assertEqual(engine.hisaab(self.ws, [x])[x["id"]]["base"], engine.day_pay(x))
        nxt = (engine.today().replace(day=28) + dt.timedelta(days=4)).isoformat()[:7]
        self.assertEqual(engine.hisaab(self.ws, [x], nxt)[x["id"]]["base"], 0)

    def test_scanning_the_code_is_noticed(self):
        r = self.api("vijay", "team", name="Raj", role="staff", outlet=IND, lang="ta-IN", pay=18000, skills=["parotta"]).json
        self.assertIsNone(self.api("vijay", "ringing").json["joined"])
        self.assertEqual(self.web.post("/api/join", json={"code": r["link"].split("=")[-1]}).status_code, 200)
        self.assertEqual(self.api("vijay", "ringing").json["joined"]["key"], r["id"])
        self.assertTrue(next(p for p in self.api("vijay", "state?outlet=all").json["people"] if p["id"] == r["id"])["joined"])


if __name__ == "__main__":
    unittest.main()

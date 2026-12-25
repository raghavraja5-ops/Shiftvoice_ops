"""The rules of cover, pay and access. No network: the model is replaced where a test needs it."""
import datetime as dt
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import access, agent, engine, server, speech, store, view  # noqa: E402

IND, KOR = "indiranagar", "koramangala"


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        store.reset(os.path.join(self.dir.name, "t.db"))
        self.ws = engine.create_demo()
        self.web = server.app.test_client()

    def p(self, key):
        return store.db().one("select * from people where id=?", f"{self.ws}.{key}")

    def tomorrow(self, key):
        return next(s for s in engine.shifts(self.ws, engine.iso(1), engine.iso(1), who=f"{self.ws}.{key}") if s["state"] in ("planned", "confirmed"))

    def ringing(self, key):
        return store.db().one("select * from calls where person=? and state='ringing'", f"{self.ws}.{key}")

    def gap(self):
        """Ramesh can't come tomorrow, so the tandoor shift is empty and the first phone rings."""
        engine.cannot_come(self.p("ramesh"), self.tomorrow("ramesh")["id"], "fever")
        return store.db().one("select * from covers where ws=? and state='calling'", self.ws)

    def days(self, key="karthik"):
        d = view.state(self.p(key), None)
        return d["days"][d["tomorrow"]]

    def api(self, who, path, **d):
        h = {"Authorization": "Bearer " + store.new_session(self.p(who))}
        return self.web.post("/api/" + path, json=d, headers=h) if d else self.web.get("/api/" + path, headers=h)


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
        for key in ("murugan", "imran"):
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
        m, i = self.p("murugan"), self.p("imran")
        call = engine.answer(m, self.ringing("murugan")["id"])
        engine.take(call, m, "extra", 1300)
        with self.assertRaises(engine.Refuse):
            engine.take({**call, "cover": c["id"]}, i, "extra", 1300)

    def test_a_raised_offer_calls_everyone_again_once(self):
        c = self.gap()
        for key in ("murugan", "imran"):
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


class Pay(Base):
    def test_an_advance_counts_only_once_approved(self):
        g = self.p("geeta")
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
        self.assertEqual({x["outlet"] for x in self.api("meera", "state?outlet=all").json["shifts"]}, {IND, KOR})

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

    def test_calls_people_start_stay_private(self):
        c = engine.open_talk(self.p("ramesh"))
        engine.line(c["id"], "them", "private words")
        engine.line(c["id"], "bot", "ok")
        for who in ("karthik", "meera"):
            self.assertNotIn("private words", json.dumps(self.api(who, "state").json))
            self.assertGreaterEqual(self.api(who, "call/" + c["id"]).status_code, 400)

    def test_a_removed_person_is_signed_out(self):
        t = store.new_session(self.p("sunil"))
        self.assertEqual(self.api("karthik", "team", remove=self.p("sunil")["id"]).status_code, 200)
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
        by = {k: self.names(agent.Agent(self.p(k), engine.open_talk(self.p(k)))) for k in ("ramesh", "karthik", "meera")}
        self.assertFalse(by["ramesh"] & {"change_limit", "raise_offer", "look_pay", "put_on_shift", "settle_advance"})
        self.assertNotIn("change_limit", by["karthik"])
        self.assertIn("change_limit", by["meera"])

    def test_a_tool_the_role_lacks_is_refused(self):
        a = agent.Agent(self.p("ramesh"), engine.open_talk(self.p("ramesh")))
        a.hears("make the limit 9000", "en-IN")
        a.act("change_limit", '{"limit":"max_extra","value":9000}')
        a.hears("yes", "en-IN")
        a.settle("yes")
        self.assertEqual(engine.rules(self.ws)["max_extra"], 1500)

    def test_the_agent_never_receives_other_peoples_pay(self):
        text = agent.Agent(self.p("ramesh"), engine.open_talk(self.p("ramesh"))).system()
        for x in ("murugan", "geeta"):
            self.assertNotIn(self.p(x)["name"], text)
        self.assertNotIn("1,500", text)

    def test_an_unfinished_absence_reaches_the_manager(self):
        a = agent.Agent(self.p("ramesh"), engine.open_talk(self.p("ramesh")))
        a.hears("I'm unwell", "en-IN")
        with mock.patch.object(a, "label", return_value="UNCLEAR"), mock.patch.object(speech, "english", lambda t, *_: t):
            a.act("cannot_come", '{"day":"tomorrow","reason":"unwell"}')
        a.left()
        self.assertTrue(any("May not be coming" in n["text"] for n in view.state(self.p("karthik"), None)["notes"]))


class Language(unittest.TestCase):
    def test_names_and_amounts_are_read_well(self):
        self.assertEqual(speech.script("நாளைக்கு shift"), "ta-IN")
        self.assertTrue(speech.is_english("can you come tomorrow"))
        self.assertFalse(speech.is_english("naan varen"))


if __name__ == "__main__":
    unittest.main()

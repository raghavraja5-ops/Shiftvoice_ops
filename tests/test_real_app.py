"""Signing in, and the calls that do a whole job. No network: the model is replaced where a test needs it."""
import datetime as dt
import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import access, accounts, agent, engine, flows, kitchen, server, speech, store, view  # noqa: E402
from tests.test_bots import IND, KOR, Base  # noqa: E402

PIN = accounts.PIN


class SignIn(Base):
    def setUp(self):
        super().setUp()
        self.ws = accounts.sample("erode")

    def enter(self, name, pin=PIN, **k):
        return self.web.post("/api/sign-in", json={"name": name, "pin": pin}, **k)

    def state(self, token):
        return self.web.get("/api/state", headers={"Authorization": "Bearer " + token})

    def test_each_role_signs_in_to_the_same_restaurant(self):
        got = {n: self.enter(n + ".erode").json for n in ("vijay", "karthik", "ramesh")}
        self.assertEqual({n: g["role"] for n, g in got.items()}, {"vijay": "owner", "karthik": "manager", "ramesh": "staff"})
        for g in got.values():
            self.assertEqual(self.state(g["token"]).status_code, 200)
        self.assertEqual({store.who(g["token"])["ws"] for g in got.values()}, {"sample-erode"})

    def test_every_listed_sign_in_works(self):
        d = self.web.get("/api/judges").json
        for place in d["places"]:
            for p in place["people"]:
                r = self.enter(p["sign_in"], d["pin"])
                self.assertEqual((r.status_code, r.json.get("role")), (200, p["role"]), p)

    def test_the_first_cook_listed_is_the_one_whose_phone_rings(self):
        for place in self.web.get("/api/judges").json["places"]:
            star, first = [p for p in place["people"] if p["role"] == "staff"][:2]
            me = store.who(self.enter(star["sign_in"]).json["token"])
            shift = engine.shifts(me["ws"], engine.iso(1), engine.iso(1), who=me["id"])[0]
            engine.cannot_come(me, shift["id"])
            rung = store.db().one("select p.name from calls c join people p on p.id=c.person where c.ws=? and c.kind='cover' and c.state='ringing'", me["ws"])
            self.assertEqual(rung["name"], first["name"], place["id"])
            again = [p for p in self.web.get("/api/judges").json["places"] if p["id"] == place["id"]][0]
            self.assertEqual([p["name"] for p in again["people"]][3], first["name"])

    def test_an_open_screen_sees_that_the_sample_started_again(self):
        owner, cook = (self.enter(n + ".erode").json["token"] for n in ("vijay", "ramesh"))
        old = self.state(cook).json
        self.web.post("/api/fresh", json={}, headers={"Authorization": "Bearer " + owner})
        for _ in range(12):
            r = self.web.get(f"/api/state?rev={old['rev']}", headers={"Authorization": "Bearer " + cook})
            self.assertEqual(r.status_code, 200)
            store.bump("sample-erode")

    def test_a_wrong_name_and_a_wrong_pin_get_the_same_answer(self):
        a, b = self.enter("vijay.erode", "111222"), self.enter("nobody.erode", "111222")
        self.assertEqual((a.status_code, a.json), (b.status_code, b.json))
        self.assertEqual(a.status_code, 401)

    def test_guessing_is_stopped_without_locking_out_others(self):
        h = lambda ip: {"X-Forwarded-For": ip}  # noqa: E731
        for _ in range(accounts.TRIES["here"]):
            self.assertEqual(self.enter("vijay.erode", "000001", headers=h("1.1.1.1")).status_code, 401)
        self.assertEqual(self.enter("vijay.erode", PIN, headers=h("1.1.1.1")).status_code, 429)
        self.assertEqual(self.enter("vijay.erode", PIN, headers=h("2.2.2.2")).status_code, 200)

    def private(self, pin="70317"):
        """The app as it runs on the open internet, with a PIN of its own."""
        for x in (mock.patch.dict(os.environ, BOT_PRIVATE_PIN=pin), mock.patch.multiple(accounts, PRIVATE=True, PIN=pin, _checked=set()), mock.patch.object(store, "_SESSION_SECRET", None)):
            x.start()
            self.addCleanup(x.stop)

    def test_a_private_pin_is_never_shown_and_the_old_one_stops_working(self):
        old = self.enter("vijay.erode").json["token"]
        self.private()
        r = self.web.get("/api/judges")
        self.assertIsNone(r.json["pin"])
        self.assertNotIn("70317", r.get_data(as_text=True))
        self.assertEqual(self.enter("vijay.erode", PIN).status_code, 401)
        self.assertEqual(self.state(old).status_code, 401)
        new = self.enter("vijay.erode", "70317")
        self.assertEqual(new.status_code, 200)
        self.assertEqual(self.state(new.json["token"]).status_code, 200)

    def test_a_private_copy_needs_the_pin_too(self):
        self.private()
        web = server.app.test_client()
        for pin in (None, "", PIN, "70318"):
            self.assertEqual(web.post("/api/demo", json={"place": "erode", "pin": pin}).status_code, 401)
        self.assertEqual(web.post("/api/demo", json={"place": "erode", "pin": "70317"}).status_code, 200)
        self.assertEqual(web.post("/api/demo", json={"place": "dhaba"}).status_code, 200)  # this browser already opened one

    def test_the_reviewers_link_opens_the_samples_without_a_pin(self):
        self.private()
        key, web = "0123456789abcdef0123", server.app.test_client()
        go = lambda k, n: web.post("/api/judge", json={"key": k, "name": n})  # noqa: E731
        self.assertEqual(go("", "vijay.erode").status_code, 401)  # no link has been made
        with mock.patch.dict(os.environ, BOT_JUDGE_KEY=key):
            d = web.get("/api/judges?key=" + key).json
            self.assertEqual((d["open"], d["pin"]), (True, None))
            for x in (p for place in d["places"] for p in place["people"]):
                r = go(key, x["sign_in"])
                self.assertEqual((r.status_code, r.json.get("role")), (200, x["role"]))
                self.assertEqual(self.state(r.json["token"]).status_code, 200)
            for k, n in ((None, "vijay.erode"), ("", "vijay.erode"), (key[:-1], "vijay.erode"), (key, "lakshmi.erode"), (key, None)):
                self.assertEqual(go(k, n).status_code, 401, (k, n))
            self.assertFalse(web.get("/api/judges").json["open"])
            self.assertEqual(web.post("/api/demo", json={"place": "erode", "key": "x"}).status_code, 401)
            self.assertEqual(web.post("/api/demo", json={"place": "erode", "key": key}).status_code, 200)

    def test_guessing_a_private_pin_from_many_places_is_stopped(self):
        self.private()
        with mock.patch.dict(accounts.TRIES, all=5):
            for i in range(5):
                self.assertEqual(self.enter("vijay.erode", "11112", headers={"X-Forwarded-For": f"3.3.3.{i}"}).status_code, 401)
            self.assertEqual(self.enter("vijay.erode", "11112", headers={"X-Forwarded-For": "4.4.4.4"}).status_code, 429)

    def test_pins_are_never_kept_as_typed(self):
        self.assertFalse([a for a in store.db().rows("select pin from accounts") if PIN in a["pin"]])

    def test_the_shared_pin_cannot_be_changed(self):
        t = self.enter("vijay.erode").json["token"]
        r = self.web.post("/api/pin", json={"pin": "482915", "was": PIN}, headers={"Authorization": "Bearer " + t})
        self.assertNotEqual(r.status_code, 200)
        self.assertEqual(self.enter("vijay.erode").status_code, 200)

    def test_someone_removed_cannot_sign_in(self):
        engine.remove_person(self.p("karthik"), self.p("mani")["id"])
        self.assertEqual(self.enter("mani.erode").status_code, 401)

    def test_a_sample_left_alone_starts_fresh(self):
        engine.remove_person(self.p("karthik"), self.p("mani")["id"])
        store.db().run("update ws set seen=? where id=?", time.time() - accounts.STALE - 5, self.ws)
        self.assertEqual(self.enter("mani.erode").status_code, 200)

    def test_two_people_with_one_name_get_two_sign_ins(self):
        for lang in ("ta-IN", "en-IN"):
            store.db().put("people", **{**self.p("mani"), "id": f"{self.ws}.m{lang}", "name": "Mani"})
        got = {accounts.of(store.db().one("select * from people where id=?", f"{self.ws}.m{k}"))["name"] for k in ("ta-IN", "en-IN")}
        self.assertEqual(got, {"mani2.erode", "mani3.erode"})

    def test_a_weak_pin_is_refused(self):
        for x in ("111111", "123456", "12345", "abcdef", ""):
            with self.assertRaises(engine.Refuse):
                accounts.good_pin(x)

    def test_a_private_sample_has_no_sign_ins(self):
        self.assertIsNone(accounts.of(store.db().one("select * from people where ws=? limit 1", engine.create_demo())))


class Jobs(Base):
    """The morning call, the closing count, the night summary and a message to the team."""
    def setUp(self):
        super().setUp()
        for x in (mock.patch.object(speech, "ready", return_value=False), mock.patch.object(speech, "english", lambda t, *_: t)):
            x.start()
            self.addCleanup(x.stop)

    def on(self, key):
        return agent.Agent(self.p(key), engine.answer(self.p(key), self.ringing(key)["id"]))

    def tell(self, who="karthik", text="Come at 9 tomorrow, there is a big order", **k):
        return self.api(who, "do", kind="tell", text=text, **k)

    def test_a_message_rings_everyone_at_the_outlet_and_nobody_else(self):
        n = self.tell().json["n"]
        rung = store.db().rows("select p.outlet, p.role from calls c join people p on p.id=c.person where c.kind='tell'")
        self.assertEqual(len(rung), n)
        self.assertEqual({(x["outlet"], x["role"]) for x in rung}, {(IND, "staff")})

    def test_staff_cannot_send_one(self):
        for body in ({"kind": "tell", "text": "holiday tomorrow"}, {"kind": "run_flow", "id": "close"}, {"kind": "flow", "id": "night", "on": False}):
            self.assertEqual(self.api("ramesh", "do", **body).status_code, 403, body)

    def test_only_the_owner_changes_the_daily_calls(self):
        self.assertEqual(self.api("karthik", "do", kind="flow", id="close", on=False).status_code, 403)
        self.assertEqual(self.api("vijay", "do", kind="flow", id="close", on=False, at=21 * 60).status_code, 200)
        self.assertEqual({k: flows.settings(self.ws)["close"][k] for k in ("on", "at")}, {"on": False, "at": 21 * 60})

    def test_hearing_it_and_reading_it_both_count(self):
        self.tell()
        a = self.on("ramesh")
        self.assertIn("message_heard", {t["function"]["name"] for t in a.tools()})
        self.assertIn("Come at 9 tomorrow", a.system())
        a.act("message_heard", "{}")
        engine.end(a.call["id"])
        rid = flows.news(self.p("murugan"))[0]["id"]
        self.assertEqual(self.api("murugan", "do", kind="heard", id=rid).status_code, 200)
        self.assertIsNone(self.ringing("murugan"))
        ppl = {x["name"]: x["text"] for x in flows.look(self.p("karthik"), [IND])["tells"][0]["people"]}
        self.assertEqual((ppl["Ramesh"], ppl["Murugan"]), ("Heard it", "Read it"))

    def test_someone_who_does_not_pick_up_is_tried_once_more(self):
        self.tell()
        rid = store.db().one("select id from runs where ws=?", self.ws)["id"]
        for left in (1, 0):
            c = self.ringing("ramesh")
            engine.end(c["id"], "missed")
            q = store.db().one("select * from calls where run=? and person=? and state='queued'", rid, self.p("ramesh")["id"])
            self.assertEqual(bool(q), bool(left))
            if q:
                store.db().run("update calls set at=0+? where id=?", time.time() - 1, q["id"])
                flows.tick(self.ws, time.time())

    def test_the_closing_count_saves_what_is_said(self):
        with mock.patch.object(flows, "_to", return_value=[self.p("karthik")]):
            self.assertEqual(self.api("karthik", "do", kind="run_flow", id="close").json["names"], ["Karthik"])
        a = self.on("karthik")
        first = flows.uncounted(a.run)[0]["name"]
        self.assertIn(first, a.system())
        with self.assertRaises(engine.Refuse):
            a.do_count_done()
        a.hears(f"{first} 3", "en-IN")
        a.act("dish_count", json.dumps({"dish": first, "left": 3}))
        self.assertNotIn(first, [x["name"] for x in flows.uncounted(a.run)])
        a.act("count_done", "{}")
        self.assertEqual(store.db().one("select outcome from calls where id=?", a.call["id"])["outcome"], "yes")

    def test_the_night_summary_is_for_the_owner_only(self):
        self.assertEqual(self.api("karthik", "do", kind="run_flow", id="night").status_code, 403)
        self.assertEqual(self.api("vijay", "do", kind="run_flow", id="night").json["names"], ["Vijay"])
        a = self.on("vijay")
        self.assertIn("TODAY at", a.system())
        for k in ("karthik", "divya", "ramesh"):
            self.assertNotEqual(self.api(k, "call/" + a.call["id"]).status_code, 200)
            self.assertFalse(access.reads_call(self.p(k), a.call))

    def test_a_daily_call_goes_out_once_at_its_time(self):
        at = engine.now().replace(hour=22, minute=31)
        with mock.patch.object(engine, "now", return_value=at):
            flows.tick(self.ws, time.time() - 9999)
            flows.tick(self.ws, time.time() - 9999)
        self.assertEqual({r["flow"]: r["n"] for r in store.db().rows("select flow, count(*) n from runs where ws=? group by flow", self.ws)}, {"close": 2, "night": 1})

    def test_a_restaurant_opened_a_minute_ago_starts_quiet(self):
        with mock.patch.object(engine, "now", return_value=engine.now().replace(hour=22, minute=31)):
            flows.tick(self.ws, time.time())
        self.assertFalse(store.db().rows("select * from runs"))

    def test_the_owner_tells_the_team_by_voice_after_a_yes(self):
        a = agent.Agent(self.p("vijay"), engine.open_talk(self.p("vijay")))
        a.turn = 1
        a.hears("tell everyone we are closed on Friday", "en-IN")
        a.act("tell_team", json.dumps({"message": "We are closed on Friday"}))
        self.assertFalse(store.db().rows("select * from runs"))
        a.hears("yes", "en-IN")
        self.assertTrue(a.settle("yes"))
        self.assertEqual(len(store.db().rows("select * from calls where kind='tell'")), len(flows.team(self.ws)))

    def test_the_opening_line_is_never_someone_else(self):
        self.tell()
        a = self.on("ramesh")
        a.opening()
        with mock.patch.object(speech, "stream_chat", lambda *_, **__: iter([("text", "நாளைக்கு 9 மணிக்கு வாங்க")])):
            list(a.think(threading.Event(), []))
        self.assertIn("Karthik asked me to call you", a.greeted[1])
        self.assertNotRegex(a.greeted[1], r"(?i)(this is|i'm|i am) Karthik")


if __name__ == "__main__":
    unittest.main()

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
from bot import access, agent, engine, push, server, speech, store, view  # noqa: E402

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



class Loop(Base):
    """What happens when the call doesn't simply end in a yes."""
    def setUp(self):
        super().setUp()
        store.db().run("update ws set demo=0, created=0, checked=? where id=?", json.dumps({"check": engine.iso(), "day": engine.iso()}), self.ws)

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
        self.ask("imran", "missed")
        self.assertEqual(self.cover()["state"], "calling")
        self.assertIsNone(self.ringing("murugan"))
        self.at(3)
        self.ask("murugan", "missed")
        self.at(3)
        self.ask("imran", "missed")
        self.at(9)
        self.assertEqual(self.cover()["state"], "manager")

    def test_a_missed_call_can_be_returned(self):
        c = self.gap()
        self.ask("murugan", "missed")
        self.ask("imran", "declined")
        self.assertEqual(view.state(self.p("murugan"), None)["missed"][0]["id"], c["id"])
        self.assertEqual(self.api("murugan", "do", kind="call_back", id=c["id"]).status_code, 200)
        m = self.p("murugan")
        engine.take(engine.answer(m, self.ringing("murugan")["id"]), m, "extra", 1200)
        self.assertEqual(view.state(self.p("imran"), None)["missed"], [])
        with self.assertRaises(engine.Refuse):
            engine.call_back(self.p("imran"), c["id"])

    def test_a_person_never_called_cannot_ring_back(self):
        c = self.gap()
        with self.assertRaises(engine.Refuse):
            engine.call_back(self.p("selvi"), c["id"])

    def test_call_me_later(self):
        self.gap()
        c = engine.answer(self.p("murugan"), self.ringing("murugan")["id"])
        self.assertEqual(engine.later(c, self.p("murugan"), 10), 10)
        engine.end(c["id"])
        self.ask("imran", "declined")
        self.at(5)
        self.assertIsNone(self.ringing("murugan"))
        self.assertEqual(self.cover()["state"], "calling")
        self.at(11)
        self.assertTrue(self.ringing("murugan"))

    def test_nobody_is_rung_while_on_another_call(self):
        talk = engine.open_talk(self.p("murugan"))
        self.gap()
        self.assertIsNone(self.ringing("murugan"))
        self.ask("imran", "declined")
        self.assertEqual(self.cover()["state"], "calling")
        engine.end(talk["id"])
        self.at()
        self.assertTrue(self.ringing("murugan"))

    def test_nobody_is_booked_twice_in_a_day(self):
        """Two shifts are empty on the same day and the same person is lined up for both."""
        self.gap()
        engine.cannot_come(self.p("geeta"), self.tomorrow("geeta")["id"])
        self.assertTrue(self.ringing("imran"))  # Murugan's phone is busy with the first one
        i, m = self.p("imran"), self.p("murugan")
        other = engine.answer(i, self.ringing("imran")["id"])
        engine.take(other, i, "extra", 1400)
        with self.assertRaises(engine.Refuse):
            engine.take({**other, "cover": store.db().one("select cover from calls where id=?", self.ringing("murugan")["id"])["cover"]}, i, "extra", 1400)
        c = self.ringing("murugan")
        engine.end(c["id"], "declined")
        self.assertIsNone(self.ringing("imran"))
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
                engine.pick(k, sid, self.p("imran")["id"], rs)
        engine.pick(k, sid, self.p("imran")["id"], 1600)
        self.assertIsNone(self.ringing("murugan"))
        self.assertIsNone(engine.shift(self.ws, sid)["person"])
        self.ask("imran", "declined")
        self.assertEqual(self.cover()["state"], "manager")
        engine.pick(k, sid, self.p("murugan")["id"], 1300, agreed=True)
        self.assertEqual(engine.shift(self.ws, sid)["person"], self.p("murugan")["id"])
        self.assertEqual(view.state(self.p("murugan"), None)["hisaab"]["extra"], 1300)
        with self.assertRaises(access.Denied):
            engine.pick(self.p("murugan"), sid, self.p("imran")["id"])

    def test_only_the_owner_can_go_past_the_limits(self):
        self.gap()
        engine.change_rule(self.p("meera"), "max_covers", 1)
        sid, i = self.cover()["shift"], self.p("imran")
        with self.assertRaisesRegex(engine.Refuse, "extra shifts"):
            engine.pick(self.p("karthik"), sid, i["id"])
        engine.pick(self.p("meera"), sid, i["id"])
        engine.take(engine.answer(i, self.ringing("imran")["id"]), i, "extra", 1400)

    def test_a_firm_no_is_not_asked_again(self):
        self.gap()
        c = engine.answer(self.p("murugan"), self.ringing("murugan")["id"])
        engine.decline(c, self.p("murugan"), "Out of town", firm=True)
        engine.end(c["id"])
        c = engine.answer(self.p("imran"), self.ringing("imran")["id"])
        engine.decline(c, self.p("imran"), "Wants more")
        engine.end(c["id"])
        engine.decide(self.p("karthik"), self.cover()["id"], "raise", 2000)
        self.assertIsNone(self.ringing("murugan"))
        c = engine.answer(self.p("imran"), self.ringing("imran")["id"])
        engine.decline(c, self.p("imran"), "Family function", firm=True)
        engine.end(c["id"])
        with self.assertRaisesRegex(engine.Refuse, "Nobody is left"):
            engine.decide(self.p("karthik"), self.cover()["id"], "raise", 2500)
        self.assertEqual(self.cover()["state"], "manager")

    def test_late_is_phoned_before_being_replaced(self):
        s = next(x for x in engine.shifts(self.ws, engine.iso(1), engine.iso(1), IND) if x["station"] == "curry" and x["person"])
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
        engine.change_rule(self.p("meera"), "quiet", True)
        night = dt.datetime.combine(engine.today(), dt.time(23, 30), engine.IST)
        with mock.patch.object(engine, "now", lambda: night):
            self.gap()
            self.assertIsNone(self.ringing("murugan"))
            self.assertTrue(view.state(self.p("karthik"), None)["covers"][0]["asleep"])
            engine.cannot_come(self.p("deepa"), self.tomorrow("deepa")["id"])
            self.assertTrue(self.ringing("basavaraj") or store.db().one("select 1 from covers where ws=? and state='manager'", self.ws))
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
        engine.change_rule(self.p("meera"), "auto", False)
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
        b = self.tomorrow("basavaraj") if self.has("basavaraj") else None
        x = b or self.tomorrow("murugan")
        key, other = ("basavaraj", "prep") if b and b["station"] == "dosa" else ("basavaraj", "dosa") if b else ("murugan", "curry")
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
        self.assertEqual(self.to("murugan"), [push.SAY["ta-IN"]["ring"]])
        m = self.p("murugan")
        engine.take(engine.answer(m, self.ringing("murugan")["id"]), m, "extra", 1300)
        self.assertEqual(self.to("ramesh"), [push.SAY["hi-IN"]["covered"]])
        self.assertEqual(self.to("karthik"), ["Murugan is covering"])
        self.assertEqual(self.to("divya") + self.to("imran"), [])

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
        self.assertEqual(self.to("meera"), ["A shift is still empty"])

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
        self.assertEqual(self.api("imran", "push", endpoint="https://fcm.googleapis.com/fcm/send/1", keys=k).status_code, 200)
        self.assertEqual([x["person"].split(".")[1] for x in store.db().rows("select person from push")], ["imran"])


class Pages(Base):
    def test_text_goes_out_compressed_and_comes_back_whole(self):
        import gzip
        plain = self.web.get("/schedule")
        small = self.web.get("/schedule", headers={"Accept-Encoding": "gzip"})
        self.assertNotIn("Content-Encoding", plain.headers)
        self.assertEqual(small.headers["Content-Encoding"], "gzip")
        self.assertEqual(gzip.decompress(small.data), plain.data)
        self.assertEqual(int(small.headers["Content-Length"]), len(small.data))
        again = self.web.get("/schedule", headers={"Accept-Encoding": "gzip", "If-None-Match": small.headers["ETag"]})
        self.assertEqual(again.status_code, 304)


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


class Language(unittest.TestCase):
    def test_names_and_amounts_are_read_well(self):
        self.assertEqual(speech.script("நாளைக்கு shift"), "ta-IN")
        self.assertTrue(speech.is_english("can you come tomorrow"))
        self.assertFalse(speech.is_english("naan varen"))


if __name__ == "__main__":
    unittest.main()

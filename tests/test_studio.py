"""Content Studio. No network: the writer and the voice are stand-ins, so what's tested is every rule around them."""
import os
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import accounts, engine, server, speech, store, studio, view  # noqa: E402
from tests.test_bots import IND, KOR, Base  # noqa: E402

SAID = "Turn off the gas first. Wipe the tawa while it is hot. Never pour cold water on a hot tawa. Finish by 11 at night."
OWN = {"ta-IN": "வேலையை செய்யுங்க", "hi-IN": "यह काम कीजिए", "kn-IN": "ಈ ಕೆಲಸ ಮಾಡಿ", "te-IN": "ఈ పని చేయండి"}


def lang_of(rules):
    return next(k for k, v in {"ta-IN": "Tamil", "hi-IN": "Hindi", "kn-IN": "Kannada", "te-IN": "Telugu"}.items() if f"restaurant staff into {v}" in rules)


class Studio(Base):
    """The stand-in writer gives back one line for each sentence. The stand-in translator keeps the numbers, names and buttons of each line."""

    def setUp(self):
        super().setUp()
        store.db().run("delete from briefs where ws=?", self.ws)
        store.db().run("delete from clips where ws=?", self.ws)
        store.db().run("delete from heard where ws=?", self.ws)
        self.drafts, self.asked, self.made, self.wrong = [], [], [], {}
        for name, fake in (("_ask", self.ask),):
            self.patch(studio, name, fake)
        self.patch(studio, "_spell", lambda w, lang: OWN[lang])
        self.patch(speech, "ready", lambda: True)
        self.patch(speech, "record", self.record)
        self.patch(server, "CAPS", {**server.CAPS, "studio": 60})

    def patch(self, where, name, new):
        m = mock.patch.object(where, name, new)
        m.start()
        self.addCleanup(m.stop)

    def record(self, lines, lang):
        self.made.append((lang, lines))
        return b"\xff\xfb" + "".join(lines).encode(), [float(i + 1) for i in range(len(lines))]

    def ask(self, rules, text, most=700):
        self.asked.append((rules, text))
        if "into plain English" in rules:
            return self.drafts.pop(0)
        if "Every line starts with its number" not in rules:
            if self.drafts:
                return self.drafts.pop(0)
            said = re.search(r"What the manager said:\n(.*?)(?:\n\n|$)", text, re.S)[1]
            return "\n".join(f"{x} || {x}" for x in ["Closing the station", *[y.strip() for y in re.split(r"(?<=[.])\s+", said) if y.strip()]])
        lang = lang_of(rules)
        names = dict(re.findall(r"([A-Z][A-Za-z ]+) = ([^,.]+)", rules))
        out = []
        for r in text.split("\n\n")[0].splitlines():
            i, _, x = r.partition("| ")
            keep = " ".join(re.findall(r"\d+(?:\.\d+)?", x) + [v for k, v in names.items() if k in x] + re.findall(r"“[^”]+”", x))
            out.append(f"{i}| " + self.wrong.get(lang, "{}").format(f"{keep} " + OWN[lang] * max(1, len(x) // 25)))
        return "\n".join(out)

    def write(self, who="karthik", **d):
        return self.api(who, "studio/write", **{"kind": "job", "station": "parotta", "said": SAID, **d})

    def brief(self, who="karthik", **d):
        r = self.write(who, **d)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return r.json

    def act(self, person, kind, /, **d):
        return self.web.post("/api/do", json={"kind": kind, **d}, headers={"Authorization": "Bearer " + store.new_session(self.p(person))})

    def feed(self, who):
        return view.state(self.p(who), None)["briefs"]


class Who(Studio):
    def test_staff_cannot_open_or_write(self):
        self.assertEqual(self.api("ramesh", "studio").status_code, 403)
        self.assertEqual(self.write("ramesh").status_code, 403)
        for what in ("edit", "say"):
            self.assertEqual(self.api("ramesh", "studio/" + what, id="x").status_code, 403)
        self.assertEqual(self.asked, [])

    def test_a_manager_writes_only_for_their_own_outlet(self):
        b = self.brief(outlet=KOR)
        self.assertEqual(b["outlet"], IND)
        self.assertEqual(self.api("divya", "studio").json["briefs"], [])
        for what, d in (("write", {"ask": "make it shorter"}), ("edit", {"lang": "en-IN", "title": "x", "lines": ["y"]}), ("clip", {"lang": "ta-IN"})):
            self.assertNotEqual(self.api("divya", "studio/" + what, id=b["id"], **d).status_code, 200, what)
        for kind in ("send_brief", "drop_brief"):
            self.assertNotEqual(self.act("divya", kind, id=b["id"], who="team").status_code, 200, kind)
        self.assertEqual(len(self.api("vijay", "studio").json["briefs"]), 1)

    def test_nothing_crosses_between_restaurants(self):
        b = self.brief()
        self.act("karthik", "send_brief", id=b["id"], who="team")
        other = engine.create_demo("dhaba")
        h = {"Authorization": "Bearer " + store.new_session(store.db().one("select * from people where id=?", other + ".vijay"))}
        self.assertNotIn(b["id"], [x["id"] for x in self.web.get("/api/studio", headers=h).json["briefs"]])
        self.assertNotEqual(self.web.post("/api/studio/clip", json={"id": b["id"], "lang": "ta-IN"}, headers=h).status_code, 200)

    def test_staff_hear_only_what_was_sent_to_them(self):
        b = self.brief()
        self.assertNotEqual(self.api("ramesh", "studio/clip", id=b["id"], lang="ta-IN").status_code, 200)
        self.act("karthik", "send_brief", id=b["id"], who="team")
        r = self.api("ramesh", "studio/clip", id=b["id"], lang="ta-IN")
        self.assertEqual((r.status_code, r.mimetype), (200, "audio/mpeg"))
        self.assertNotEqual(self.api("selvi", "studio/clip", id=b["id"], lang="ta-IN").status_code, 200)

    def test_without_the_passcode_nothing_paid_runs(self):
        b = self.brief()
        before = len(self.asked)
        with mock.patch.dict(os.environ, {"BOT_OPEN": ""}):
            self.assertEqual(self.write().status_code, 401)
            self.assertEqual(self.api("karthik", "studio/clip", id=b["id"], lang="ta-IN").status_code, 401)
        self.assertEqual((len(self.asked), self.made), (before, []))


class Cap(Studio):
    def test_the_day_has_its_own_limit_and_old_recordings_still_play(self):
        server.CAPS["studio"] = 3  # two for one restaurant
        b = self.brief()
        self.assertEqual(self.api("karthik", "studio/clip", id=b["id"], lang="ta-IN").status_code, 200)
        r = self.write()
        self.assertEqual(r.status_code, 429)
        self.assertIn("Content Studio", r.json["error"])
        self.assertEqual(self.api("karthik", "studio/clip", id=b["id"], lang="hi-IN").status_code, 429)
        self.assertEqual(self.api("karthik", "studio/clip", id=b["id"], lang="ta-IN").status_code, 200)

    def test_calls_and_briefs_do_not_share_a_limit(self):
        server.CAPS["studio"] = 1
        self.brief()
        used = {x["scope"] for x in store.db().rows("select scope from usage where n>0")}
        self.assertTrue(used and all(x.startswith("studio") for x in used), used)

    def test_a_recording_is_made_once(self):
        b = self.brief()
        for _ in range(3):
            self.api("karthik", "studio/clip", id=b["id"], lang="te-IN")
        self.assertEqual(len(self.made), 1)

    def test_a_change_of_words_is_recorded_again(self):
        b = self.brief()
        self.api("karthik", "studio/clip", id=b["id"], lang="ta-IN")
        t = b["text"]["ta-IN"]
        n = self.api("karthik", "studio/edit", id=b["id"], lang="ta-IN", title=t["title"], lines=t["lines"][:2]).json
        self.assertNotIn("ta-IN", n["clips"])
        self.api("karthik", "studio/clip", id=b["id"], lang="ta-IN")
        self.assertEqual(len(self.made), 2)
        self.assertIn("ta-IN", self.api("karthik", "studio").json["briefs"][0]["clips"])


class Words(Studio):
    def test_a_clean_brief_has_all_five_languages_and_no_notes(self):
        b = self.brief()
        self.assertEqual(set(b["text"]), {"en-IN", *studio.TARGET})
        self.assertNotIn("check", b["text"]["en-IN"])
        self.assertTrue(all(len(t["lines"]) == 4 for t in b["text"].values()))

    def test_a_wrong_number_is_shown_to_the_manager(self):
        self.drafts = ["Closing || x\nTurn off the gas first. || x\nWipe the tawa while it is hot. || x\nNever pour cold water on a hot tawa. || x\nFinish by 12 at night. || x"] * 3
        notes = " ".join(self.brief()["text"]["en-IN"]["check"])
        self.assertIn("didn’t mention 12", notes)
        self.assertIn("said 11", notes)

    def test_a_lost_dont_is_tried_again(self):
        self.drafts = ["Closing || x\nTurn off the gas first. || x\nWipe the tawa while it is hot. || x\nFinish by 11 at night. || x"]
        b = self.brief()
        self.assertIn("Never pour cold water on a hot tawa.", b["text"]["en-IN"]["lines"])
        self.assertNotIn("check", b["text"]["en-IN"])

    def test_a_line_nobody_said_is_taken_out(self):
        self.drafts = ["Closing || x\n" + "\n".join(f"{x}. || x" for x in SAID.rstrip(".").split(". ")) + "\nLock every window upstairs. || x"]
        self.assertNotIn("Lock every window upstairs.", self.brief()["text"]["en-IN"]["lines"])

    def test_a_language_with_a_wrong_number_or_name_is_marked(self):
        self.wrong = {"hi-IN": "{} 77"}
        b = self.brief()
        self.assertTrue(b["text"]["hi-IN"].get("check"))
        self.assertFalse(b["text"]["ta-IN"].get("check"))
        self.wrong = {}
        good = self.ask
        self.patch(studio, "_ask", lambda rules, text, most=700: good(rules, text, most).replace("కార్తీక్", "రాము") if "Every line starts" in rules else good(rules, text, most))
        b = self.brief(said="Turn off the gas first. If the gas smells, call Karthik right away.")
        self.assertTrue(b["text"]["te-IN"].get("check"))
        self.assertFalse(b["text"]["kn-IN"].get("check"))

    def test_me_becomes_the_managers_name(self):
        self.assertIn("If the gas smells, call Karthik.", self.brief(said="Turn off the gas first. If the gas smells, call me.")["text"]["en-IN"]["lines"])

    def test_the_stations_hours_decide_morning_or_night(self):
        h = engine.hours(self.ws, IND, "parotta")
        self.assertEqual((h["start"], h["end"]), (15 * 60, 23 * 60))
        self.assertEqual(studio._which_half({"title": "x", "lines": ["Finish by 11 am."]}, h)["lines"], ["Finish by 11 pm."])
        self.drafts = ["Closing || x\nTurn off the gas first. || x\nFinish by 11 am. || x"]
        b = self.brief(said="Turn off the gas first. Finish by 11.")
        self.assertIn("Finish by 11 pm.", b["text"]["en-IN"]["lines"])
        self.assertIn("morning or night", " ".join(b["text"]["en-IN"]["check"]))

    def test_numbers(self):
        self.assertEqual(studio.numbers("1,200 rupees, twenty five minutes, 1.5 times, one tray"), {1200.0, 25.0, 1.5})

    def test_too_little_and_too_much_are_refused_before_paying(self):
        for said in ("clean it", "x " * 500):
            self.assertEqual(self.write(said=said).status_code, 409)
        self.assertEqual(self.write(station="tandoor").status_code, 409)
        self.assertEqual(store.db().rows("select * from usage where scope like 'studio%'"), [])


class FirstShift(Studio):
    def test_the_app_fills_in_what_it_knows(self):
        b = self.brief(kind="first", said="")
        lines = " ".join(b["text"]["en-IN"]["lines"])
        for x in ("Erode Mess, Indiranagar", "3 pm to 11 pm", "Check in", "I can’t come", "Karthik"):
            self.assertIn(x, lines)
        self.assertIn("“வந்துட்டேன்”", " ".join(b["text"]["ta-IN"]["lines"]))
        self.assertEqual(b["who"], "new")

    def test_new_hours_make_it_out_of_date_until_it_is_written_again(self):
        b = self.brief(kind="first", said="")
        self.assertIsNone(b["old"])
        with mock.patch.object(engine, "hours", lambda *a: {"start": 16 * 60, "end": 23 * 60}):
            self.assertIn("4 pm", self.api("karthik", "studio").json["briefs"][0]["old"])
            n = self.api("karthik", "studio/write", id=b["id"]).json
            self.assertIsNone(n["old"])
            self.assertIn("Your shift is 4 pm to 11 pm.", n["text"]["en-IN"]["lines"])


class Sending(Studio):
    def sent(self, who="team", **d):
        b = self.brief(**d)
        r = self.act("karthik", "send_brief", id=b["id"], who=who)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return b["id"], r.json["n"]

    def test_it_reaches_that_station_only(self):
        i, n = self.sent()
        self.assertEqual(n, 3)
        self.assertEqual([len(self.feed(k)) for k in ("ramesh", "murugan", "senthil", "selvi", "palani")], [1, 1, 1, 0, 0])
        self.assertEqual(self.feed("ramesh")[0]["title"], next(b for b in self.api("karthik", "studio").json["briefs"])["text"]["ta-IN"]["title"])

    def test_everyone_or_one_person(self):
        self.sent(station=None)
        self.assertEqual(len(self.feed("selvi")), 1)
        _, n = self.sent(who=f"{self.ws}.valli")
        self.assertEqual((n, len(self.feed("valli")), len(self.feed("selvi"))), (1, 2, 1))
        b = self.brief()
        self.assertEqual(self.act("karthik", "send_brief", id=b["id"], who=f"{self.ws}.palani").status_code, 409)

    def test_someone_who_joins_later_gets_it(self):
        i, n = self.sent("new", kind="first", said="")
        self.assertEqual((n, self.feed("ramesh")), (0, []))
        store.db().put("people", **{**self.p("ramesh"), "id": f"{self.ws}.new", "name": "Kumar", "since": engine.iso(0)})
        self.assertEqual([b["id"] for b in self.feed("new")], [i])

    def test_heard_or_read_is_counted_once_and_a_new_send_starts_over(self):
        i, _ = self.sent()
        self.assertEqual(self.act("ramesh", "learned", id=i, how="heard").status_code, 200)
        self.act("ramesh", "learned", id=i, how="read")
        self.act("murugan", "learned", id=i, how="read")
        how = {p["name"]: p["how"] for p in self.api("karthik", "studio").json["briefs"][0]["people"]}
        self.assertEqual(how, {"Ramesh": "heard", "Murugan": "read", "Senthil": None})
        self.assertTrue(self.feed("ramesh")[0]["seen"])
        self.assertNotEqual(self.act("selvi", "learned", id=i, how="read").status_code, 200)
        self.act("karthik", "send_brief", id=i, who="team")
        self.assertFalse(self.feed("ramesh")[0]["seen"])

    def test_changing_it_takes_it_back_until_it_is_sent_again(self):
        i, _ = self.sent()
        self.api("karthik", "studio/edit", id=i, lang="ta-IN", title="புதுசு", lines=["கேஸ் ஆஃப் பண்ணுங்க."])
        self.assertEqual(self.feed("ramesh"), [])

    def test_removed_with_everything_that_belongs_to_it(self):
        i, _ = self.sent()
        self.api("ramesh", "studio/clip", id=i, lang="ta-IN")
        self.act("ramesh", "learned", id=i, how="read")
        self.assertEqual(self.act("karthik", "drop_brief", id=i).status_code, 200)
        self.assertEqual([len(store.db().rows(f"select id from {t} where ws=?", self.ws)) for t in ("briefs", "clips", "heard")], [0, 0, 0])
        self.assertEqual(self.feed("ramesh"), [])


class Samples(Base):
    def test_each_sample_has_one_ready_to_play_in_every_language(self):
        for place, star, lead in (("erode", "ramesh", "karthik"), ("dhaba", "harpreet", "rohit")):
            self.ws = accounts.sample(place)
            with mock.patch.object(speech, "record", side_effect=AssertionError("recorded again")):
                b = self.api(lead, "studio").json["briefs"][0]
                self.assertEqual(set(b["clips"]), set(b["text"]))
                for lang, ends in b["clips"].items():
                    r = self.api(lead, "studio/clip", id=b["id"], lang=lang)
                    self.assertEqual(r.status_code, 200)
                    self.assertAlmostEqual(len(r.data) / (speech.KBPS * 125), ends[-1], delta=0.1)
                    self.assertEqual(len(ends), len(b["text"][lang]["lines"]) + 1)
                    self.assertLessEqual(ends[-1], 30)
            mine = view.state(self.p(star), None)["briefs"]
            self.assertEqual([x["seen"] for x in mine], [False])
            self.assertTrue(all(len(p["how"] or "") for p in b["people"] if p["id"] != f"{self.ws}.{star}" and p["name"] != "Selvam"))
        self.assertEqual(store.db().rows("select * from usage where scope like 'studio%'"), [])

    def test_the_first_brief_comes_back_to_a_sample_that_has_none(self):
        """A shared sample that was open before briefs existed, or whose brief someone removed. The tour starts with it."""
        for place, star in (("erode", "ramesh"), ("dhaba", "harpreet")):
            ws = accounts.sample(place)
            for t in ("briefs", "clips", "heard"):
                store.db().run(f"delete from {t} where ws=?", ws)
            accounts.sample(place)
            accounts.sample(place)
            mine = view.state(engine.person(ws, f"{ws}.{star}"), None)["briefs"]
            self.assertEqual([x["seen"] for x in mine], [False], place)


del Studio  # a base, not a test
if __name__ == "__main__":
    unittest.main()

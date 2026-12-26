"""Calls that do a whole job: the morning call, the closing stock count, the owner's night summary, and a message to the team.

Each run is one row in runs, and its calls point back to it, so what happened is always read from the calls themselves.
The shift calls (cover, the evening check, someone late) live in engine.py and are only listed here."""
import json
import time
from concurrent.futures import ThreadPoolExecutor

from . import access, engine, kitchen, push, speech
from .config import OUTLETS
from .engine import Refuse, iso, js, rs
from .store import bump, db, new_id

# What runs by itself: who picks up, and when it goes out unless the owner has changed it.
REGULAR = {
    "morning": {"name": "Morning call", "to": "the manager", "kind": "brief", "at": 9 * 60, "about": "Who’s missing today, what’s finished and what’s waiting, before the day starts."},
    "close": {"name": "Closing stock count", "to": "the kitchen", "kind": "count", "at": 22 * 60, "about": "Asks what’s left of each item. The counts are saved and orders are written for whatever runs low."},
    "night": {"name": "Night summary", "to": "the owner", "kind": "brief", "at": 22 * 60 + 30, "about": "How the day went, what tomorrow needs, and anything waiting for a decision."},
}
LATE = 90  # minutes after its time a call still goes out, if the server was down
AGAIN = 300  # seconds before someone who didn't pick up is tried once more
MOST = 6  # items asked about on one closing call


def settings(ws):
    mine = engine.rules(ws).get("flows", {})
    return {k: {"on": True, "at": v["at"], **mine.get(k, {})} for k, v in REGULAR.items()}


def change(actor, which, on=None, at=None):
    access.need(actor, "flows.change")
    if which not in REGULAR:
        raise Refuse("I don't know that call.")
    with db().tx():
        rules = js(db().one("select rules from ws where id=?", actor["ws"])["rules"], {})
        new = {**settings(actor["ws"])[which]}
        if on is not None:
            new["on"] = bool(on)
        if at is not None:
            try:
                new["at"] = int(at)
            except (TypeError, ValueError):
                raise Refuse("That needs a time.")
            if not 5 * 60 <= new["at"] <= 23 * 60 + 45:
                raise Refuse("Pick a time between 5 am and 11:45 pm.")
        rules.setdefault("flows", {})[which] = new
        done = js(db().one("select checked from ws where id=?", actor["ws"])["checked"], {})
        n = engine.now()
        if new["at"] > n.hour * 60 + n.minute:
            done.pop("flow:" + which, None)  # its new time is still to come today
        db().run("update ws set rules=?, checked=? where id=?", json.dumps(rules), json.dumps(done), actor["ws"])
        engine.log(actor["ws"], None, actor, f"{REGULAR[which]['name']}: " + (f"every day at {engine.hour(new['at'])}" if new["on"] else "off"))
        bump(actor["ws"])
    return new


# ---------- starting one ----------

def _ring(run, p, kind):
    """Rings now, or as soon as they're off the phone."""
    if engine.busy(p["id"]):
        db().put("calls", id=new_id(), ws=run["ws"], outlet=run["outlet"] or p["outlet"], person=p["id"], kind=kind, state="queued", at=time.time(), by=run["by"], run=run["id"])
    else:
        i = new_id()
        db().put("calls", id=i, ws=run["ws"], outlet=run["outlet"] or p["outlet"], person=p["id"], kind=kind, state="ringing", at=time.time(), by=run["by"], run=run["id"])
        push.call(i)


def _open(ws, outlet, flow, actor=None, **more):
    i = new_id()
    db().put("runs", id=i, ws=ws, outlet=outlet, flow=flow, by=actor["id"] if actor else None, at=time.time(), **more)
    return db().one("select * from runs where id=?", i)


def _to(ws, which, outlet):
    """Who picks up. The stock count goes to a cook who's working today, or else to the manager."""
    if which == "night":
        return db().rows("select * from people where ws=? and role='owner' and active=1 order by rowid limit 1", ws)
    lead = db().rows("select * from people where ws=? and role='manager' and outlet=? and active=1 order by rowid limit 1", ws, outlet)
    if which == "close":
        on = {s["person"]: s for s in engine.shifts(ws, iso(), iso(), outlet) if s["person"] and s["state"] in ("in", "confirmed", "done") and s["station"] not in ("counter", "service", "cleaning")}
        n = engine.now()
        cooks = sorted(on.values(), key=lambda s: (not engine.begins(s) <= n <= engine.ends(s), -s["end"]))
        if cooks:
            return [engine.person(ws, cooks[0]["person"])]
    return lead


def start(ws, which, actor=None, outlet=None):
    """Sends a regular call out now. Returns the names it's going to."""
    if which not in REGULAR:
        raise Refuse("I don't know that call.")
    outs = [None] if which == "night" else [outlet] if outlet and outlet != "all" else engine.place(ws).outlets
    if actor:
        access.need(actor, "flows.change" if which == "night" else "flows.run")
        for o in outs:
            access.need(actor, "flows.run", o)
    names = []
    with db().tx():
        for o in outs:
            if which != "night" and o not in engine.place(ws).outlets:
                raise Refuse("I don't know that outlet.")
            ppl = _to(ws, which, o)
            if db().one("select 1 from runs r join calls c on c.run=r.id where r.ws=? and r.flow=? and r.outlet is ? and c.state in ('queued','ringing','live')", ws, which, o):
                if actor:
                    raise Refuse("That call is already on its way.")
                continue
            for p in ppl:
                _ring(_open(ws, o, which, actor), p, REGULAR[which]["kind"])
                names.append(p["name"])
        if actor and not names:
            raise Refuse("There's nobody to call for that yet.")
        if names:
            engine.log(ws, None if which == "night" else outs[0] if len(outs) == 1 else None, actor, f"{REGULAR[which]['name']}: calling {', '.join(names)}")
            bump(ws)
    return names


def team(ws, outlet=None):
    return [p for p in db().rows("select * from people where ws=? and role='staff' and active=1 order by rowid", ws) if outlet in (None, "all", p["outlet"])]


def plain(text):
    """A message to the staff in good English, whatever language it was said in."""
    return speech.english(text, "The restaurant's owner is telling the whole staff something. Write it the way a person would in a short message to them, like 'The restaurant is closed on Friday.'") if speech.script(text) else text


def tell(actor, text, outlet=None):
    """One message, said to everyone on the team by phone, each in their own language. Returns how many."""
    outlet = actor["outlet"] or (outlet if outlet in engine.place(actor["ws"]).outlets else None)
    access.need(actor, "flows.run", outlet)
    text = " ".join(str(text or "").split())[:300]
    if len(text) < 4:
        raise Refuse("What should they be told?")
    ppl = team(actor["ws"], outlet)
    if not ppl:
        raise Refuse("There's nobody on the team to call yet.")
    if db().one("select count(*) n from runs where ws=? and flow='tell' and at>?", actor["ws"], time.time() - 3600)["n"] >= 6:
        raise Refuse("That's six messages in an hour. Give people a little time.")
    src = speech.script(text) or "en-IN"
    langs = sorted({p["lang"] for p in ppl} | {"en-IN"})
    own = {src: text}
    if speech.ready():
        en = plain(text)
        with ThreadPoolExecutor(5) as ex:
            for k, t in zip(langs, ex.map(lambda k: text if k == src else en if k == "en-IN" else speech.translate(en, "en-IN", k), langs)):
                if t:
                    own[k] = t
    with db().tx():
        run = _open(actor["ws"], outlet, "tell", actor, text=text, own=json.dumps(own, ensure_ascii=False))
        for p in ppl:
            _ring(run, p, "tell")
        engine.log(actor["ws"], outlet, actor, f"Told the team: {own.get('en-IN', text)}")
        bump(actor["ws"])
    return len(ppl)


def heard(p, rid):
    """They read it on their phone, so nobody needs to ring them about it."""
    with db().tx():
        c = db().one("select c.* from calls c join runs r on r.id=c.run where c.run=? and c.person=? and r.flow='tell' order by c.at desc", rid, p["id"])
        if not c:
            raise Refuse("I can't find that message.")
        if c["state"] == "queued":
            db().run("update calls set state='done', ended=?, outcome='yes', said='Read it' where id=?", time.time(), c["id"])
        else:
            db().run("update calls set outcome='yes', said=coalesce(said,'Read it') where id=?", c["id"])
            if c["state"] == "ringing":
                engine.end(c["id"])
        bump(p["ws"])


# ---------- the clock and the end of a call ----------

def tick(ws, created):
    n, t = engine.now(), time.time()
    mins, today = n.hour * 60 + n.minute, iso()
    done = js(db().one("select checked from ws where id=?", ws)["checked"], {})
    for k, v in settings(ws).items():
        if v["on"] and v["at"] <= mins <= v["at"] + LATE and done.get("flow:" + k) != today:
            done["flow:" + k] = today
            db().run("update ws set checked=? where id=?", json.dumps(done), ws)
            if t - created > 600:  # a restaurant opened a minute ago starts quiet
                start(ws, k)
    for c in db().rows("select * from calls where ws=? and run is not null and state='queued' and at<=? order by at", ws, t):
        if c["at"] < t - 7200 or not db().one("select 1 from people where id=? and active=1", c["person"]):
            db().run("delete from calls where id=?", c["id"])
        elif not engine.busy(c["person"]):
            db().run("update calls set state='ringing', at=? where id=?", t, c["id"])
            push.call(c["id"])
            bump(ws)


def ended(c, state):
    """A call from a run is over without an answer. It's tried once more, and then whoever is waiting hears about it."""
    if c["outcome"] is not None:
        return
    run = db().one("select * from runs where id=?", c["run"])
    n = db().one("select count(*) n from calls where run=? and person=?", c["run"], c["person"])["n"]
    if n < 2:
        db().put("calls", id=new_id(), ws=c["ws"], outlet=c["outlet"], person=c["person"], kind=c["kind"], state="queued", at=time.time() + AGAIN, by=c["by"], run=c["run"])
    elif run and run["flow"] == "close":
        push.leads(c["ws"], c["outlet"], "The closing stock count wasn’t done", f"{engine.person(c['ws'], c['person'])['name']} didn’t answer twice.")


# ---------- what the calls talk about ----------

def message(run, lang):
    """The words for the team: as they were given, and in the person's own language."""
    own = js(run["own"], {})
    return own.get(lang) or own.get("en-IN") or run["text"]


def uncounted(run):
    return kitchen.uncounted(run["ws"], run["outlet"], run["at"])[:MOST]


def day(ws, outs):
    """Today in figures, counted from the records."""
    a = engine.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    out = []
    for o in outs:
        rows = engine.shifts(ws, iso(), iso(), o)
        on = [s for s in rows if s["state"] not in ("absent", "off")]
        cs = db().rows("select * from covers where ws=? and outlet=? and state='covered' and done_at>=?", ws, o, a)
        adv = db().one("select coalesce(sum(amount),0) n from ledger where ws=? and outlet=? and kind='advance' and state='agreed' and at>=?", ws, o, a)["n"]
        b = kitchen.brief(ws, o)
        nxt = [s for s in engine.shifts(ws, iso(1), iso(1), o) if s["state"] not in ("absent", "off")]
        out.append({"outlet": OUTLETS[o], "gaps": sum(not s["person"] for s in nxt), "unsure": sum(s["state"] == "planned" and bool(s["person"]) for s in nxt), "filled": sum(bool(s["person"]) for s in on), "shifts": len(on), "absent": sum(s["state"] == "absent" for s in rows), "covered": len(cs),
                    "extra": sum(js(c["deal"], {}).get("rupees") or 0 for c in cs), "advances": adv, "out": b["out"], "claim": b["claim"], "supplier": b["supplier"]})
    return out


def facts(run, outs):
    """What a morning or night call is built on, beside the roster it already knows."""
    lines = []
    for x in day(run["ws"], outs):
        lines.append(f"TODAY at {x['outlet']}: {'every shift was filled' if x['filled'] == x['shifts'] else f"{x['shifts'] - x['filled']} of {x['shifts']} shifts had nobody"}, {x['absent'] or 'nobody'} absent, {x['covered']} covered by calling, {rs(x['extra'])} extra pay agreed, {rs(x['advances'])} given in advances."
                     + (f" Finished in the kitchen: {', '.join(x['out'])}." if x["out"] else "") + (f" {rs(x['claim'])} still to claim from {x['supplier']}." if x["claim"] else "")
                     + f" TOMORROW: {x['gaps'] or 'no'} empty shift{'s' if x['gaps'] != 1 else ''}, {x['unsure'] or 'nobody'} still to confirm.")
    return lines


# ---------- for the screens ----------

SAYS = {"ringing": "Ringing", "live": "On the call", "queued": "Calling again soon", "missed": "No answer", "declined": "Declined", "done": "No answer"}


def _people(rid, names):
    last = {}
    for c in db().rows("select * from calls where run=? order by at", rid):
        last[c["person"]] = c
    return [{"id": i, "name": names.get(i, "Left the team"), "call": c["id"], "state": "yes" if c["outcome"] == "yes" else c["state"], "said": c["said"],
             "text": ("Read it" if c["said"] == "Read it" else "Heard it" if c["kind"] == "tell" else "Done") if c["outcome"] == "yes" else SAYS.get(c["state"], "")} for i, c in last.items()]


def look(p, outs):
    """Every call that runs by itself, and the latest messages to the team."""
    ws, names = p["ws"], {x["id"]: x["name"] for x in db().rows("select id,name from people where ws=?", p["ws"])}
    r, own = engine.rules(ws), access.can(p, "flows.change")
    mine = lambda x: x["outlet"] in outs or x["outlet"] is None and (own or x["flow"] == "tell")  # noqa: E731
    regular = []
    for k, v in settings(ws).items():
        runs = [x for x in db().rows("select * from runs where ws=? and flow=? order by at desc limit 8", ws, k) if mine(x)]
        last = [{"outlet": OUTLETS.get(x["outlet"]), "at": x["at"], "people": _people(x["id"], names)} for x in runs if x["at"] > runs[0]["at"] - 30]
        regular.append({"id": k, "name": REGULAR[k]["name"], "to": REGULAR[k]["to"], "about": REGULAR[k]["about"], "at": v["at"], "time": engine.hour(v["at"]), "on": v["on"], "last": last, "run": own or k != "night"})
    tells = [{"id": x["id"], "text": x["text"], "en": js(x["own"], {}).get("en-IN"), "by": names.get(x["by"]), "at": x["at"], "outlet": OUTLETS.get(x["outlet"]), "people": _people(x["id"], names)}
             for x in db().rows("select * from runs where ws=? and flow='tell' order by at desc limit 6", ws) if mine(x)]
    return {"regular": regular, "tells": tells, "check": {"at": r["check_at"] * 60, "time": engine.hour(r["check_at"] * 60)}, "auto": r["auto"], "size": {o: len(team(ws, o)) for o in outs}}


def news(p):
    """Messages to the team, for one person, in their language."""
    out = []
    for x in db().rows("select r.*, max(case when c.outcome='yes' then 1 else 0 end) seen from runs r join calls c on c.run=r.id where r.flow='tell' and c.person=? and r.at>? group by r.id order by r.at desc limit 5", p["id"], time.time() - 3 * 86400):
        by = db().one("select name from people where id=?", x["by"])
        out.append({"id": x["id"], "text": message(x, p["lang"]), "by": by and by["name"], "at": x["at"], "seen": bool(x["seen"])})
    return out

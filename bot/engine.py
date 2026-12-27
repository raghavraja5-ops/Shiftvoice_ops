"""Shifts, cover and pay. The agent talks; everything it can promise or save is decided here."""
import datetime as dt
import functools
import json
import time

from . import access, push
from .config import HELLO, LANGS, NEED, OLD_CALLS, OLD_ENGLISH, OUTLETS, PLACES, QUIET, RING, RULES, SPELT, STATIONS
from .store import bump, db, js, new_id

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
EARLY = 90  # minutes before the start when check-in opens
LATE = 20  # minutes after the start before someone who hasn't checked in is replaced
ASK_LATE = 5  # minutes after the start before they're phoned about it
ON_THE_WAY = 60  # minutes they get instead, once they've said they're coming
AGAIN = 120  # seconds before someone who didn't answer about a shift is tried once more
CHECK_AGAIN = 600  # the same for the evening check
OWNER_AFTER = 600  # seconds an empty shift waits for the manager before the owner hears about it
TOO_LATE = 120  # minutes of a shift that must be left for it to be worth calling anyone
WORKING = ("planned", "confirmed", "in", "done")


class Refuse(Exception):
    """A clear reason why something can't be done."""


# ---------- time ----------

def now():
    return dt.datetime.now(IST)


def today():
    return now().date()


def iso(offset=0):
    return (today() + dt.timedelta(days=offset)).isoformat()


def date(day):
    try:
        return dt.date.fromisoformat(str(day))
    except ValueError:
        raise Refuse("I need a real date for that.")


def hour(m):
    h, x = divmod(m, 60)
    return f"{(h - 1) % 12 + 1}{f':{x:02d}' if x else ''} {'am' if h % 24 < 12 else 'pm'}"


def when(s):
    return f"{hour(s['start'])} to {hour(s['end'])}"


def day_name(day):
    d = date(day)
    gap = (d - today()).days
    return {0: "today", 1: "tomorrow", -1: "yesterday"}.get(gap) or f"{DAYS[d.weekday()]} {d.day} {d:%b}"


def begins(s):
    return dt.datetime.combine(date(s["day"]), dt.time(), IST) + dt.timedelta(minutes=s["start"])


def ends(s):
    return dt.datetime.combine(date(s["day"]), dt.time(), IST) + dt.timedelta(minutes=s["end"])


# ---------- lookups ----------

def person(ws, pid):
    p = db().one("select * from people where id=? and ws=? and active=1", pid, ws)
    if not p:
        raise Refuse("I can't find that person.")
    return p


def shift(ws, sid):
    s = db().one("select * from shifts where id=? and ws=?", sid, ws)
    if not s:
        raise Refuse("I can't find that shift.")
    return s


def shifts(ws, a, b, outlet=None, who=None):
    q, v = "select * from shifts where ws=? and day>=? and day<=?", [ws, a, b]
    if outlet:
        q, v = q + " and outlet=?", v + [outlet]
    if who:
        q, v = q + " and person=?", v + [who]
    return db().rows(q + " order by day, start, station, id", *v)


@functools.lru_cache(4096)
def place(ws):
    """Which restaurant this is. It never changes for a workspace."""
    return PLACES[(db().one("select place from ws where id=?", ws) or {}).get("place") or "erode"]


def rules(ws):
    return {**RULES, **js(db().one("select rules from ws where id=?", ws)["rules"], {})}


def hours(ws, outlet, station):
    """When a station starts and ends at an outlet, and the fewest people it needs, as the owner last set it."""
    _, a, b, _ = STATIONS[station]
    return {"start": a, "end": b, "need": NEED[outlet].get(station, 0), **rules(ws).get("stations", {}).get(outlet, {}).get(station, {})}


def title(p):
    """What someone is called at work: their main station decides."""
    known = js(p["skills"], [])
    return STATIONS[known[0]][3] if p["role"] == "staff" and known else access.ROLES[p["role"]]


def rs(n):
    return f"₹{n:,}"


def log(ws, outlet, p, what, ok=True):
    db().put("log", ws=ws, outlet=outlet, person=p["name"] if p else "ShiftVoice", what=what, allowed=int(ok), at=time.time())


# ---------- the sample restaurant ----------

def create_demo(which="erode", ws=None):
    ws, at = ws or new_id(), PLACES[which]
    if db().one("select id from ws where id=?", ws):
        return ws
    with db().tx():
        db().put("ws", id=ws, place=which, created=time.time(), seen=time.time(), rules=json.dumps({"quiet": False}), checked="{}")  # a sample can be tried at any hour
        for k, name, role, outlet, lang, pay, skills, _ in at.people:
            db().put("people", id=f"{ws}.{k}", ws=ws, name=name, role=role, outlet=outlet, lang=lang, pay=pay, skills=json.dumps(skills))
        first = min((today().replace(day=1) - today()).days, -12)
        for off in range(first, 14):
            for s in _plan(at, off):
                state = "done" if off < 0 else "confirmed" if off < 2 and s[0] != at.star else "planned"
                if off == 0:
                    state = "in" if STATIONS[s[2]][1] <= now().hour * 60 else "confirmed"
                    state = "done" if STATIONS[s[2]][2] <= now().hour * 60 else state
                _add(ws, s[1], iso(off), s[2], f"{ws}.{s[0]}", state)
        for who, by, off, kind, rs in at.past:
            _past(ws, who, by, off, kind, rs)
        _asked(ws, at)
        s = db().one("select * from shifts where ws=? and person=? and day<? order by day desc", ws, f"{ws}.{at.short}", iso(-2))
        if s:
            db().run("update shifts set state='absent' where id=?", s["id"])
            db().put("shifts", id=new_id(), ws=ws, outlet=s["outlet"], day=s["day"], start=s["start"], end=s["end"], station=s["station"], person=None, state="short", was=s["person"])
        for who, rs, off, state in at.advances:
            o = next(p[3] for p in at.people if p[0] == who)
            db().put("ledger", id=new_id(), ws=ws, outlet=o, person=f"{ws}.{who}", kind="advance", amount=rs, day=iso(off), note="Advance", state=state, by=next(p[1] for p in at.people if p[2] == "manager" and p[3] == o) if state == "agreed" else None, at=time.time() + off * 86400)
        from . import studio
        studio.example(ws, which)
    return ws


def _plan(at, off):
    """Everyone at their main station, then people with a second skill fill what's still short."""
    out = []
    for o in at.outlets:
        on = {p[0]: p[6][0] for p in at.people if p[2] == "staff" and p[3] == o and (off - p[7]) % 7}
        for st, n in NEED[o].items():
            for p in at.people:
                if list(on.values()).count(st) >= n:
                    break
                if p[0] in on and st in p[6] and on[p[0]] != st and list(on.values()).count(on[p[0]]) > NEED[o][on[p[0]]]:
                    on[p[0]] = st
        out += [(k, o, st) for k, st in on.items()]
    return out


def _add(ws, outlet, day, station, who, state="planned", was=None, start=None, end=None):
    i, h = new_id(), hours(ws, outlet, station)
    db().put("shifts", id=i, ws=ws, outlet=outlet, day=day, start=h["start"] if start is None else start, end=h["end"] if end is None else end, station=station, person=who, state=state, was=was)
    return i


def _past(ws, who, by, off, kind, rs):
    w, b, day = f"{ws}.{who}", f"{ws}.{by}", iso(off)
    s = db().one("select * from shifts where ws=? and person=? and day=?", ws, w, day)
    if not s:
        return
    db().run("update shifts set state='absent' where id=?", s["id"])
    db().run("delete from shifts where ws=? and person=? and day=?", ws, b, day)
    i = _add(ws, s["outlet"], day, s["station"], b, "done", w)
    at, c = begins(s).timestamp() - 16 * 3600, new_id()
    deal = {"kind": kind, "rupees": rs, "day": iso(off + 3) if kind == "day_off" else None}
    db().put("covers", id=c, ws=ws, outlet=s["outlet"], shift=i, state="covered", cap=1500, people="[]", at=at, done_at=at + 95, person=b, deal=json.dumps(deal))
    db().put("ledger", id=new_id(), ws=ws, outlet=s["outlet"], person=b, kind=kind, amount=rs, day=deal["day"] or day, note=f"Covered {STATIONS[s['station']][0].lower()}", state="agreed", at=at + 95)
    p, m = db().one("select * from people where id=?", b), _manager(ws, s["outlet"])
    words, say = {"w": db().one("select name from people where id=?", w)["name"], "st": STATIONS[s["station"]][0].lower(), "rs": f"{rs:,}", "who": p["name"], "by": m["name"], "place": PLACES[place(ws).id].name}, lambda x: x[:2] + (x[2] if kind == "extra" else x[3], x[4])
    lines = [(HELLO[lang][1] + " " + x[0], *x[1:]) for lang, x in ((p["lang"], say(OLD_CALLS[p["lang"]][0])), ("en-IN", say(OLD_ENGLISH[0])))]
    _call(ws, p, lines, words, at + 40, 55, ("bot", "them", "bot", "them"), kind="cover", cover=c, shift=i, outcome="yes")


def _asked(ws, at):
    """The manager where most of the sample happens once asked who had taken an advance."""
    star = next(p for p in at.people if p[0] == at.star)
    m = _manager(ws, star[3])
    (a, x), (b, y) = [(next(p[1] for p in at.people if p[0] == who), f"{rs:,}") for who, rs, _, state in at.advances if state == "agreed" and any(p[0] == who and p[3] == star[3] for p in at.people)][:2]
    _call(ws, m, [OLD_CALLS[m["lang"]][1], OLD_ENGLISH[1]], {"a": a, "x": x, "b": b, "y": y}, dt.datetime.combine(today() - dt.timedelta(3), dt.time(11, 20), now().tzinfo).timestamp(), 24, ("them", "bot", "them"), kind="talk")


def _manager(ws, outlet):
    return db().one("select * from people where ws=? and outlet=? and role='manager'", ws, outlet)


def _call(ws, p, lines, words, at, seconds, who, **more):
    """One finished call of the sample, with names in the script of the person who was on it."""
    own = {k: SPELT.get(v, {}).get(p["lang"], v) for k, v in words.items()}
    own["place"] = place(ws).own.get(p["lang"], place(ws).name)
    log = [{"who": w, "text": a.format(**own), "lang": p["lang"], "en": b.format(**words)} for w, a, b in zip(who, *lines)]
    db().put("calls", id=new_id(), ws=ws, outlet=p["outlet"], person=p["id"], state="done", at=at, answered=at + 6, ended=at + 6 + seconds, log=json.dumps(log, ensure_ascii=False), **more)


# ---------- who can cover, and on what terms ----------

def day_pay(p):
    return round(p["pay"] / 30)


def candidates(ws, s):
    """Everyone at the outlet, sorted into who can be asked and why the others can't."""
    yes, no = [], []
    for p in db().rows("select * from people where ws=? and role='staff' and active=1 and outlet=? order by name", ws, s["outlet"]):
        if s["station"] not in js(p["skills"], []) or p["id"] == s["was"] or any(x["state"] == "absent" for x in shifts(ws, s["day"], s["day"], who=p["id"])):
            continue
        why, name = working(p, s) or over_limit(p, s), {"id": p["id"], "name": p["name"]}
        if why:
            no.append({**name, "why": why})
        else:
            yes.append({**name, "rest": rest(p, s), "extra": extra_lately(p), "cost": 2 * day_pay(p), "idle": not shifts(ws, iso(-3), iso(7), who=p["id"])})
    # Someone with no shifts at all this week goes first: they're rested, and it's the work they're waiting for.
    yes.sort(key=lambda x: (not x["idle"], x["extra"], x["cost"], x["name"]))
    return yes, no


def working(p, s):
    if any(x["state"] in WORKING and x["id"] != s["id"] for x in shifts(p["ws"], s["day"], s["day"], who=p["id"])):
        return "Already working that day"


def over_limit(p, s):
    """Why the owner's limits rule this person out, if they do."""
    r, h, n = rules(p["ws"]), rest(p, s), extra_lately(p)
    if h is not None and h < r["min_rest"]:
        return f"Only {h} hours of rest"
    if n >= r["max_covers"]:
        return f"Already took {n} extra shifts"


def rest(p, s):
    d = date(s["day"])
    gaps = [((begins(s) - ends(x)) if ends(x) <= begins(s) else (begins(x) - ends(s))).total_seconds() / 3600
            for x in shifts(p["ws"], (d - dt.timedelta(days=1)).isoformat(), (d + dt.timedelta(days=1)).isoformat(), who=p["id"]) if x["state"] in WORKING and x["id"] != s["id"]]
    return round(min(gaps)) if gaps else None


def extra_lately(p):
    return db().one("select count(*) n from shifts where ws=? and person=? and was is not null and day>=?", p["ws"], p["id"], iso(-30))["n"]


def free_days(ws, p, s):
    """Days in the next week when this person's own shift can be dropped without leaving the outlet short."""
    r, out = rules(ws), []
    rows = shifts(ws, iso(1), iso(8), p["outlet"])
    for x in rows:
        if x["person"] != p["id"] or x["state"] not in ("planned", "confirmed") or x["day"] == s["day"] or x["was"]:
            continue
        if date(x["day"]).weekday() in r["no_off"]:
            continue
        on = sum(y["station"] == x["station"] and y["day"] == x["day"] and y["person"] is not None and y["state"] in WORKING for y in rows)
        if on - 1 >= hours(ws, p["outlet"], x["station"])["need"]:
            out.append(x)
    return out


def offers(cover, p):
    """What the agent may put on the table. Money below double pay is never offered, because it would be overtime."""
    s, start = shift(cover["ws"], cover["shift"]), 2 * day_pay(p)
    days = free_days(cover["ws"], p, s)
    return {"start": start if start <= cover["cap"] else None, "max": cover["cap"] if start <= cover["cap"] else None, "days": [x["day"] for x in days]}


# ---------- giving up a shift and finding cover ----------

def confirm_shift(actor, sid):
    s = shift(actor["ws"], sid)
    if s["person"] != actor["id"]:
        access.need(actor, "roster.edit", s["outlet"])
    if s["state"] not in ("planned", "confirmed"):
        raise Refuse("That shift can't be confirmed any more.")
    db().run("update shifts set state='confirmed' where id=?", sid)
    hush(sid)
    log(actor["ws"], s["outlet"], actor, f"Confirmed {STATIONS[s['station']][0].lower()} {day_name(s['day'])}")
    bump(actor["ws"])
    return s


def check_in(actor, sid):
    s = shift(actor["ws"], sid)
    if s["person"] != actor["id"]:
        access.need(actor, "roster.edit", s["outlet"])
    if s["day"] != iso() or s["state"] not in ("planned", "confirmed"):
        raise Refuse("You can check in on the day of the shift.")
    if now() < begins(s) - dt.timedelta(minutes=EARLY):
        raise Refuse("It's too early to check in.")
    db().run("update shifts set state='in' where id=?", sid)
    hush(sid)
    log(actor["ws"], s["outlet"], actor, "Checked in")
    bump(actor["ws"])
    return s


def cannot_come(actor, sid, reason=""):
    """The person keeps an absence on their record, and an open shift appears in its place."""
    with db().tx():
        s = shift(actor["ws"], sid)
        if s["person"] != actor["id"]:
            access.need(actor, "roster.edit", s["outlet"])
        if s["state"] not in ("planned", "confirmed", "in") or (s["state"] == "in" and actor["role"] == "staff") or ends(s) < now():
            raise Refuse("That shift can't be given up any more.")
        # Giving back a shift they only took to help isn't an absence, but the deal goes with it.
        db().run("update shifts set state=?, note=? where id=?", "off" if undo_deal(s) else "absent", reason[:120], sid)
        o = _add(s["ws"], s["outlet"], s["day"], s["station"], None, "open", s["person"], s["start"], s["end"])
        log(s["ws"], s["outlet"], actor, f"{person(s['ws'], s['person'])['name']} can't come {day_name(s['day'])}" + (f": {reason[:80]}" if reason else ""))
        hush(sid)
        find_cover(None, s["ws"], o, ring=rules(s["ws"])["auto"])
        bump(s["ws"])
    return shift(s["ws"], o)


def can_return(s):
    """The empty shift someone left behind, if it's still theirs to take back."""
    if s["state"] != "absent" or ends(s) < now():
        return None
    return db().one("select * from shifts where ws=? and outlet=? and day=? and station=? and start=? and person is null and state in ('open','short')", s["ws"], s["outlet"], s["day"], s["station"], s["start"])


def come_back(actor, sid):
    """They can come after all. It's their shift again unless someone has already agreed to cover it."""
    with db().tx():
        s = shift(actor["ws"], sid)
        if s["person"] != actor["id"]:
            access.need(actor, "roster.edit", s["outlet"])
        o = can_return(s)
        if not o:
            raise Refuse("Someone else has already agreed to cover that shift. Ask the manager.")
        for c in db().rows("select * from covers where shift=? and state in ('calling','manager')", o["id"]):
            _stop(c)
        db().run("update shifts set state='off' where id=?", o["id"])
        db().run("update shifts set state='confirmed', note=null where id=?", sid)
        name = person(s["ws"], s["person"])["name"]
        log(s["ws"], s["outlet"], actor, f"{name} can come {day_name(s['day'])} after all")
        push.leads(s["ws"], s["outlet"], f"{name} can come after all", about(s))
        bump(s["ws"])
    return shift(s["ws"], sid)


def about(s):
    d = day_name(s["day"])
    return f"{STATIONS[s['station']][0]}, {d}, {when(s)}"


def undo_deal(s):
    """The person who covered this shift no longer will, so what they were promised for it is taken back."""
    c = db().one("select * from covers where shift=? and state='covered' and person=?", s["id"], s["person"])
    if not c:
        return False
    db().run("update covers set state='dropped' where id=?", c["id"])
    db().run("update ledger set state='void' where person=? and call in (select id from calls where cover=?)", s["person"], c["id"])
    deal = js(c["deal"], {})
    if deal.get("day") and deal["day"] >= iso():
        db().run("update shifts set state='planned', note=null where person=? and day=? and state='off'", s["person"], deal["day"])
    return True


def no_show(s):
    """Nobody checked in. The search starts again and the manager sees why."""
    p = person(s["ws"], s["person"])
    lead = db().one("select * from people where ws=? and role='owner' and active=1", s["ws"])
    note({**p, "outlet": s["outlet"]}, f"{p['name']} hasn't checked in for {STATIONS[s['station']][0].lower()} {day_name(s['day'])}.")
    return cannot_come(lead, s["id"], "Didn't check in")


def find_cover(actor, ws, sid, cap=None, ring=True):
    """Lines people up for an empty shift and starts calling. With ring off, it waits for the manager to say so."""
    with db().tx():
        s = shift(ws, sid)
        if actor:
            access.need(actor, "cover.run", s["outlet"])
        if s["person"] or s["state"] not in ("open", "short"):
            raise Refuse("That shift already has someone.")
        if ends(s) < now():
            raise Refuse("That shift is already over.")
        if db().one("select 1 from covers where shift=? and state='calling'", sid):
            raise Refuse("I'm already calling people for that shift.")
        # A clear no that more money wouldn't change is respected: that person isn't called about this shift again.
        firm = {x["id"]: x.get("said") for c in db().rows("select c.people from covers c join shifts s on s.id=c.shift where s.ws=? and s.outlet=? and s.day=? and s.station=? order by c.at", ws, s["outlet"], s["day"], s["station"]) for x in js(c["people"], []) if x.get("firm")}
        yes, no = candidates(ws, s)
        if cap and not [x for x in yes if x["id"] not in firm]:
            raise Refuse("Nobody is left to call: they all said no for reasons other than money. Pick someone, or run short.")
        ppl = [{**p, "state": "waiting"} for p in yes if p["id"] not in firm] + [{**p, "state": "no", "firm": True, "said": firm[p["id"]]} for p in yes if p["id"] in firm] + [{**p, "state": "skipped"} for p in no]
        db().run("update covers set state='stopped' where shift=? and state='manager'", sid)
        db().run("update shifts set state='open' where id=?", sid)
        c = new_id()
        db().put("covers", id=c, ws=ws, outlet=s["outlet"], shift=sid, state="calling" if ring else "manager", cap=cap or rules(ws)["max_extra"], people=json.dumps(ppl), by=actor["id"] if actor else None, at=time.time(), asked_at=time.time())
        if ring:
            log(ws, s["outlet"], actor, f"Looking for cover: {STATIONS[s['station']][0].lower()} {day_name(s['day'])}")
            ring_next(c)
        else:
            push.leads(ws, s["outlet"], "A shift is empty", about(s))
        bump(ws)
    return db().one("select * from covers where id=?", c)


def _mark(cid, pid, state, said=None, **more):
    ppl = js(db().one("select people from covers where id=?", cid)["people"], [])
    for p in ppl:
        if p["id"] == pid:
            p.update(state=state, **more)
            if said:
                p["said"] = said[:160]
    db().run("update covers set people=? where id=?", json.dumps(ppl), cid)


def busy(pid):
    return db().one("select 1 from calls where person=? and state in ('ringing','live')", pid) is not None


def ring(pid, ws, outlet, kind, sid, cover=None, by=None):
    i = new_id()
    db().put("calls", id=i, ws=ws, outlet=outlet, person=pid, kind=kind, cover=cover, shift=sid, state="ringing", at=time.time(), by=by)
    push.call(i)
    return i


def sleeping(ws, s):
    """At night nobody is rung about a shift that can wait for the morning."""
    n, (a, b) = now(), QUIET
    if not rules(ws)["quiet"] or b <= n.hour < a:
        return False
    up = dt.datetime.combine(n.date() + dt.timedelta(days=n.hour >= a), dt.time(b), IST)
    return begins(s) >= up + dt.timedelta(hours=4)


def ring_next(cid):
    """One phone at a time: first everyone who hasn't been asked, then once more those who didn't answer."""
    c = db().one("select * from covers where id=?", cid)
    if c["state"] != "calling" or db().one("select 1 from calls where cover=? and state in ('ringing','live')", cid):
        return
    s, wait, t = shift(c["ws"], c["shift"]), False, time.time()
    if sleeping(c["ws"], s):
        return
    if now() < ends(s) - dt.timedelta(minutes=TOO_LATE):
        ppl = js(c["people"], [])
        for p in [x for x in ppl if x["state"] == "waiting"] + [x for x in ppl if x["state"] in ("no_answer", "later") and x.get("tries", 0) < 2]:
            if c["pick"] and p["id"] != c["pick"]:
                continue
            x = db().one("select * from people where id=? and active=1", p["id"])
            why = (working(x, s) or (None if c["pick"] else over_limit(x, s))) if x else "Left the team"  # things may have changed since the list was made
            if why:
                _mark(cid, p["id"], "skipped", why=why)
            elif busy(p["id"]) or t < p.get("next", 0):
                wait = True
            else:
                _mark(cid, p["id"], "ringing", tries=p.get("tries", 0) + 1)
                ring(p["id"], c["ws"], c["outlet"], "cover", c["shift"], cid, c["by"])
                return bump(c["ws"])
    if wait:
        return  # the clock comes back to it
    db().run("update covers set state='manager', asked_at=? where id=?", t, cid)
    log(c["ws"], c["outlet"], None, "Nobody could cover. Asked the manager.")
    push.leads(c["ws"], c["outlet"], "Nobody could cover a shift", about(s) + ". Your decision is needed.")
    bump(c["ws"])


def call_back(p, cid):
    """Someone who missed the call, or changed their mind, asks to be rung about it now."""
    with db().tx():
        c = db().one("select * from covers where id=? and ws=?", cid, p["ws"])
        if not c or p["id"] not in [x["id"] for x in js(c["people"], []) if x["state"] != "skipped"]:
            raise Refuse("I can't find that shift.")
        s = shift(c["ws"], c["shift"])
        if c["state"] not in ("calling", "manager") or s["person"] or ends(s) < now():
            raise Refuse("That shift has been taken care of. Thank you.")
        if busy(p["id"]):
            raise Refuse("You're already on a call.")
        db().run("update covers set state='calling', pick=case when pick is null then null else ? end where id=?", p["id"], cid)
        _mark(cid, p["id"], "ringing", tries=2, firm=False)
        ring(p["id"], c["ws"], c["outlet"], "cover", c["shift"], cid, c["by"])
        bump(c["ws"])


def later(call, p, minutes):
    """They asked to be called again in a bit. Others may be asked in the meantime."""
    s = shift(p["ws"], call["shift"])
    m = max(2, min(int(minutes or 10), 60, max(2, int((begins(s) - now()).total_seconds() / 60 / 6))))
    db().run("update calls set outcome='later' where id=?", call["id"])
    _mark(call["cover"], p["id"], "later", f"Call back in {m} minutes", next=time.time() + m * 60, tries=1)
    bump(call["ws"])
    return m


def take(call, p, kind, rupees=None, day=None):
    """The first clear yes gets the shift. Checked again here, whatever was said on the call."""
    with db().tx():
        c = db().one("select * from covers where id=?", call["cover"])
        s = shift(c["ws"], c["shift"])
        if c["state"] != "calling" or s["person"]:
            raise Refuse("Someone else has already taken this shift." if s["person"] else "Nobody is needed for this shift any more.")
        why = working(p, s) or (None if c["pick"] else over_limit(p, s))
        if why:
            raise Refuse(f"It can't be given to them: {why.lower()}.")
        person(p["ws"], p["id"])  # they may have left the team since the call began
        o = offers(c, p)
        if kind == "day_off":
            if day not in o["days"]:
                raise Refuse("That day isn't available. Available: " + (", ".join(day_name(x) for x in o["days"]) or "none") + ".")
            own = next(x for x in shifts(c["ws"], day, day, who=p["id"]) if x["state"] in ("planned", "confirmed"))
            db().run("update shifts set state='off', note='Swapped for a covered shift' where id=?", own["id"])
            hush(own["id"])
            rupees = 0
        elif kind == "extra":
            if o["max"] is None:
                raise Refuse("Extra pay isn't possible for this shift. Only a day off.")
            rupees = int(rupees or 0)
            if not o["start"] <= rupees <= o["max"]:
                raise Refuse(f"Extra pay has to be between {o['start']} and {o['max']} rupees.")
            day = None
        else:
            raise Refuse("The deal has to be extra pay or a day off.")
        deal = {"kind": kind, "rupees": rupees, "day": day}
        db().run("update shifts set person=?, state='confirmed' where id=?", p["id"], s["id"])
        db().run("update covers set state='covered', person=?, deal=?, done_at=? where id=?", p["id"], json.dumps(deal), time.time(), c["id"])
        _mark(c["id"], p["id"], "yes")
        db().put("ledger", id=new_id(), ws=c["ws"], outlet=c["outlet"], person=p["id"], kind=kind, amount=rupees, day=day or s["day"], note=f"Covering {STATIONS[s['station']][0].lower()} {date(s['day']).day} {date(s['day']):%b}", state="agreed", call=call["id"], by=p["name"], at=time.time())
        db().run("update calls set outcome='yes' where id=?", call["id"])
        log(c["ws"], c["outlet"], p, f"Took {STATIONS[s['station']][0].lower()} {day_name(s['day'])} for " + (f"₹{rupees:,}" if kind == "extra" else f"{day_name(day)} off"))
        for x in db().rows("select id from calls where cover=? and id!=? and state='ringing'", c["id"], call["id"]):
            db().run("update calls set state='done', ended=?, outcome='stopped' where id=?", time.time(), x["id"])
        push.leads(c["ws"], c["outlet"], f"{p['name']} is covering", about(s))
        if s["was"]:
            push.staff(s["was"], "covered", s)
        bump(c["ws"])
    return deal


def decline(call, p, reason="", firm=False):
    db().run("update calls set outcome='no', said=? where id=?", reason[:160], call["id"])
    if call["cover"]:
        _mark(call["cover"], p["id"], "no", reason, firm=bool(firm))
    bump(call["ws"])


def decide(actor, cid, how, rupees=None, pid=None, agreed=False):
    """What a manager can do when nobody said yes."""
    with db().tx():
        c = db().one("select * from covers where id=? and ws=?", cid, actor["ws"])
        if not c:
            raise Refuse("I can't find that.")
        access.need(actor, "cover.run", c["outlet"])
        if c["state"] not in ("manager", "calling"):
            raise Refuse("That's already settled.")
        if how == "raise":
            rupees = int(rupees or 0)
            if not c["cap"] < rupees <= 2 * rules(c["ws"])["max_extra"]:
                raise Refuse(f"Give a one-off limit between ₹{c['cap'] + 1:,} and ₹{2 * rules(c['ws'])['max_extra']:,}.")
            _stop(c)
            return find_cover(actor, c["ws"], c["shift"], rupees)
        if how == "assign":
            return pick(actor, c["shift"], pid, rupees, agreed)
        if how != "short":
            raise Refuse("I don't know that choice.")
        _stop(c)
        db().run("update shifts set state='short' where id=?", c["shift"])
        log(c["ws"], c["outlet"], actor, "Chose to run short")
        bump(c["ws"])
    return db().one("select * from covers where id=?", cid)


def _stop(c):
    db().run("update covers set state='stopped', done_at=? where id=?", time.time(), c["id"])
    for x in db().rows("select id from calls where cover=? and state='ringing'", c["id"]):
        db().run("update calls set state='done', ended=?, outcome='stopped' where id=?", time.time(), x["id"])
        push.call(x["id"])


def pick(actor, sid, pid, rupees=None, agreed=False):
    """A manager chooses who should take an empty shift. That person is phoned and can still say no, unless they've already agreed face to face."""
    with db().tx():
        s = shift(actor["ws"], sid)
        access.need(actor, "roster.edit", s["outlet"])
        p, top = person(actor["ws"], pid), 2 * rules(actor["ws"])["max_extra"]
        if s["person"] or s["state"] not in ("open", "short") or ends(s) < now():
            raise Refuse("That shift can't be filled any more.")
        if p["outlet"] != s["outlet"] or p["role"] != "staff":
            raise Refuse(f"{p['name']} works at the other outlet.")
        why = working(p, s) or (over_limit(p, s) if actor["role"] != "owner" else None)
        if why:
            raise Refuse(f"{p['name']} can't take it: {why.lower()}.")
        rupees = int(rupees or 2 * day_pay(p))
        if not 2 * day_pay(p) <= rupees <= max(top, 2 * day_pay(p)):
            raise Refuse(f"{p['name']}'s extra pay has to be between ₹{2 * day_pay(p):,}, which is double a normal day, and ₹{max(top, 2 * day_pay(p)):,}.")
        was = db().one("select people from covers where shift=? order by at desc", sid)
        for c in db().rows("select * from covers where shift=? and state in ('calling','manager')", sid):
            _stop(c)
        i = new_id()
        ppl = [x for x in js(was["people"], []) if x["id"] != pid and x["state"] not in ("waiting", "ringing", "talking")] if was else []
        db().run("update shifts set state='open' where id=?", sid)
        db().put("covers", id=i, ws=s["ws"], outlet=s["outlet"], shift=sid, state="calling", cap=rupees, people=json.dumps([{"id": pid, "name": p["name"], "state": "waiting"}] + ppl), by=actor["id"], at=time.time(), asked_at=time.time(), pick=pid)
        log(s["ws"], s["outlet"], actor, f"Picked {p['name']} for {STATIONS[s['station']][0].lower()} {day_name(s['day'])}")
        if agreed:
            k, t = new_id(), time.time()
            db().put("calls", id=k, ws=s["ws"], outlet=s["outlet"], person=pid, kind="cover", cover=i, shift=sid, state="done", at=t, ended=t, said=f"Agreed in person with {actor['name']}")
            take(db().one("select * from calls where id=?", k), p, "extra", rupees)
            push.staff(pid, "new", s)
        else:
            ring_next(i)
        bump(s["ws"])
    return db().one("select * from covers where id=?", i)


def good_hours(start, end):
    if not 5 * 60 <= start < 24 * 60 or not start < end <= 24 * 60:
        raise Refuse("A shift has to start after 5 in the morning and end by midnight, on the same day.")
    if not 120 <= end - start <= 12 * 60:
        raise Refuse(f"That's {(end - start) / 60:g} hours. A shift can be 2 to 12 hours long.")


def set_shift(actor, d):
    """Add a shift, or change or remove one."""
    with db().tx():
        if d.get("id"):
            s = shift(actor["ws"], d["id"])
            access.need(actor, "roster.edit", s["outlet"])
            if d.get("remove"):
                if s["state"] in ("in", "done", "absent"):
                    raise Refuse("That shift is part of someone's pay record.")
                for c in db().rows("select * from covers where shift=? and state in ('calling','manager')", s["id"]):
                    _stop(c)
                undo_deal(s)
                hush(s["id"])
                db().run("delete from shifts where id=?", s["id"])
                if s["person"]:
                    push.staff(s["person"], "removed", s)
                log(s["ws"], s["outlet"], actor, f"Removed {STATIONS[s['station']][0].lower()} {day_name(s['day'])}")
                return bump(s["ws"])
        p = person(actor["ws"], d.get("person"))
        access.need(actor, "roster.edit", p["outlet"])
        day, st = date(d.get("day")).isoformat(), d.get("station")
        if st not in js(p["skills"], []):
            raise Refuse(f"{p['name']} doesn't work that station.")
        if day < iso():
            raise Refuse("That day has already passed.")
        if any(x["state"] in WORKING and x["id"] != d.get("id") for x in shifts(p["ws"], day, day, who=p["id"])):
            raise Refuse(f"{p['name']} is already working {day_name(day)}.")
        if d.get("id") and s["state"] not in ("planned", "confirmed"):
            raise Refuse("That shift can't be changed any more.")
        usual = s if d.get("id") and s["station"] == st else hours(p["ws"], p["outlet"], st)
        new = {"id": d.get("id"), "day": day, "start": usual["start"] if d.get("start") is None else int(d["start"]), "end": usual["end"] if d.get("end") is None else int(d["end"])}
        good_hours(new["start"], new["end"])
        if ends(new) < now():
            raise Refuse("That shift is already over for today.")
        h = rest(p, new)
        if h is not None and h < rules(p["ws"])["min_rest"] and actor["role"] != "owner":
            raise Refuse(f"{p['name']} would get only {h} hours of rest. The owner's limit is {rules(p['ws'])['min_rest']}.")
        if d.get("id"):
            hush(d["id"])
            # A yes to the old shift isn't a yes to the new one.
            db().run("update shifts set station=?, start=?, end=?, day=?, state='planned', note='changed' where id=?", st, new["start"], new["end"], day, d["id"])
        else:
            d["id"] = _add(p["ws"], p["outlet"], day, st, p["id"], start=new["start"], end=new["end"])
            db().run("update shifts set note='new' where id=?", d["id"])
        x = shift(p["ws"], d["id"])
        push.staff(p["id"], x["note"], x)
        if day <= iso(1):
            queue_check(x, by=actor)
        log(p["ws"], p["outlet"], actor, f"{p['name']}: {STATIONS[st][0].lower()} {day_name(day)}")
        bump(p["ws"])


# ---------- the evening check ----------

def start_check(actor, ws, outlet=None, day=None):
    """Ring everyone who hasn't confirmed. Returns how many are being called."""
    n, day = 0, day or iso(1)
    for o in place(ws).outlets if not outlet or outlet == "all" else [outlet]:
        if actor:
            access.need(actor, "cover.run", o)
        with db().tx():
            k = sum(queue_check(s, by=actor) for s in shifts(ws, day, day, o) if s["state"] == "planned" and s["person"])
            if k:
                log(ws, o, actor, f"Checked who's coming {day_name(day)}")
            n += k
    if n:
        bump(ws)
    return n


def queue_check(s, kind="check", at=None, by=None):
    """Puts one check call in line. It rings now if the person's phone is free, or as soon as it is."""
    if db().one("select 1 from calls where shift=? and person=? and state in ('queued','ringing','live')", s["id"], s["person"]):
        return False
    if at is None and not busy(s["person"]) and not sleeping(s["ws"], s):
        ring(s["person"], s["ws"], s["outlet"], kind, s["id"], by=by and by["id"])
    else:
        db().put("calls", id=new_id(), ws=s["ws"], outlet=s["outlet"], person=s["person"], kind=kind, shift=s["id"], state="queued", at=at or time.time(), by=by and by["id"])
    bump(s["ws"])
    return True


def check_one(actor, sid):
    s = shift(actor["ws"], sid)
    access.need(actor, "cover.run", s["outlet"])
    if s["state"] not in ("planned", "confirmed") or not s["person"]:
        raise Refuse("There's nobody to call about that shift.")
    if not queue_check(s, by=actor):
        raise Refuse("They're already being called.")


def hush(sid):
    """What a check call was going to ask is settled, so it stops ringing."""
    db().run("delete from calls where shift=? and state='queued'", sid)
    for c in db().rows("select id from calls where shift=? and kind in ('check','late') and state='ringing'", sid):
        db().run("update calls set state='done', ended=?, outcome='stopped' where id=?", time.time(), c["id"])
        push.call(c["id"])


def tries(s):
    return db().one("select count(*) n from calls where shift=? and person=? and kind='check' and outcome is null and state in ('missed','declined','done')", s["id"], s["person"])["n"]


def unreached(ws, outlets):
    """People who were called twice about today or tomorrow and never gave an answer."""
    return [s for o in outlets for s in shifts(ws, iso(), iso(1), o) if s["state"] == "planned" and s["person"] and ends(s) > now() and tries(s) >= 2
            and not db().one("select 1 from calls where shift=? and state in ('queued','ringing','live')", s["id"])]


# ---------- calls ----------

def answer(p, cid):
    with db().tx():
        c = db().one("select * from calls where id=? and ws=? and person=?", cid, p["ws"], p["id"])
        if not c or c["state"] != "ringing":
            raise Refuse("That call has ended.")
        db().run("update calls set state='live', answered=? where id=?", time.time(), cid)
        if c["cover"]:
            _mark(c["cover"], p["id"], "talking")
        bump(p["ws"])
    return db().one("select * from calls where id=?", cid)


def open_talk(p):
    c = new_id()
    db().put("calls", id=c, ws=p["ws"], outlet=p["outlet"], person=p["id"], kind="talk", state="live", at=time.time(), answered=time.time())
    return db().one("select * from calls where id=?", c)


def line(cid, who, text, lang="en-IN"):
    """Adds to the call record. Returns the line's place, so its English can be filled in when it's ready."""
    with db().tx():
        c = db().one("select ws,log from calls where id=?", cid)
        if not c or not text:
            return None
        rows = js(c["log"], []) + [{"who": who, "text": text, "lang": lang}]
        db().run("update calls set log=? where id=?", json.dumps(rows, ensure_ascii=False), cid)
        bump(c["ws"])
        return len(rows) - 1


def lines(cid):
    return js((db().one("select log from calls where id=?", cid) or {}).get("log"), [])


def line_en(cid, i, text):
    if not text:
        return
    with db().tx():
        c = db().one("select ws,log from calls where id=?", cid)
        rows = js(c["log"], []) if c else []
        if i < len(rows):
            rows[i]["en"] = text
            db().run("update calls set log=? where id=?", json.dumps(rows, ensure_ascii=False), cid)
            bump(c["ws"])


def end(cid, state="done"):
    """A call is over. If it was about cover and nobody said yes, the next person is tried."""
    with db().tx():
        c = db().one("select * from calls where id=?", cid)
        if not c or c["state"] in ("done", "missed", "declined"):
            return
        db().run("update calls set state=?, ended=? where id=?", state, time.time(), cid)
        if c["kind"] == "talk" and len(js(c["log"], [])) < 2:
            db().run("delete from calls where id=?", cid)
        if c["run"]:
            flows.ended(c, state)
        elif c["cover"]:
            if c["outcome"] is None:
                _mark(c["cover"], c["person"], "no" if state == "declined" else "no_answer", {"declined": "Declined the call", "missed": "No answer"}.get(state, "Hung up without deciding"), next=time.time() + AGAIN)
            ring_next(c["cover"])
        elif c["kind"] == "check" and c["outcome"] is None:
            s = db().one("select * from shifts where id=?", c["shift"])
            if s and s["state"] == "planned" and s["person"] == c["person"] and ends(s) > now():
                n = tries(s)
                if n < 2:
                    queue_check(s, at=time.time() + CHECK_AGAIN)
                elif n == 2:
                    push.leads(c["ws"], c["outlet"], f"Is {person(c['ws'], c['person'])['name']} coming?", about(s) + ". Called twice, no clear answer.")
        if c["state"] == "ringing":
            push.call(cid)
        bump(c["ws"])


def hang_up(p, cid):
    c = db().one("select * from calls where id=? and ws=? and person=?", cid, p["ws"], p["id"])
    if c:
        end(cid, "declined" if c["state"] == "ringing" else "done")


def asked_by(c):
    """Who a call goes out for: the person who started it, or else the outlet's manager, whose job the search is. True if they started it."""
    x = c["by"] and db().one("select * from people where id=?", c["by"])
    if x:
        return x, True
    return db().one("select * from people where ws=? and active=1 and role!='staff' and (outlet=? or outlet is null) order by outlet is null", c["ws"], c["outlet"]), False


def readers(c):
    """Everyone but the caller themselves who can read this call."""
    return [x["name"] for x in db().rows("select * from people where ws=? and active=1 and role!='staff' and id!=? order by role", c["ws"], c["person"]) if access.reads_call(x, c)]


# ---------- pay ----------

def month_of(day=None):
    return (day or iso())[:7]


def hisaab(ws, ppl, month=None):
    """What each person is owed for a month, and every entry behind it."""
    month, r = month or month_of(), rules(ws)
    a = f"{month}-01"
    last = (dt.date.fromisoformat(a).replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    upto = min(last, today())
    rows, led = shifts(ws, a, last.isoformat()), db().rows("select * from ledger where ws=? and state!='void' and day>=? and day<=? order by day desc, at desc", ws, a, last.isoformat())
    out = {}
    for p in ppl:
        mine = [s for s in rows if s["person"] == p["id"]]
        absent = sum(s["state"] == "absent" and s["day"] <= upto.isoformat() for s in mine)
        unpaid = max(0, absent - r["paid_leaves"])
        days = max(0, (upto - dt.date.fromisoformat(max(a, p.get("since") or a))).days + 1)  # pay starts on the day they joined
        base = p["pay"] if days >= last.day and not unpaid else max(0, min(p["pay"], day_pay(p) * days) - day_pay(p) * unpaid)
        mine_l = [x for x in led if x["person"] == p["id"]]
        extra = sum(x["amount"] for x in mine_l if x["kind"] == "extra" and x["state"] == "agreed")
        adv = sum(x["amount"] for x in mine_l if x["kind"] == "advance" and x["state"] == "agreed")
        out[p["id"]] = {"month": month, "monthly": p["pay"], "worked": sum(s["state"] in ("in", "done") for s in mine), "absent": absent, "unpaid": unpaid, "base": base, "extra": extra, "advance": adv, "total": base + extra - adv,
                        "entries": [{k: x[k] for k in ("id", "kind", "amount", "day", "note", "state", "call")} for x in mine_l]}
    return out


def ask_advance(p, amount):
    access.need(p, "own.advance")
    amount = int(amount or 0)
    if not 100 <= amount <= max(100, p["pay"] // 2):
        raise Refuse(f"An advance can be between 100 and {p['pay'] // 2} rupees.")
    if db().one("select 1 from ledger where person=? and kind='advance' and state='pending'", p["id"]):
        raise Refuse("There's already an advance waiting for the manager.")
    db().put("ledger", id=new_id(), ws=p["ws"], outlet=p["outlet"], person=p["id"], kind="advance", amount=amount, day=iso(), note="Advance", state="pending", at=time.time())
    log(p["ws"], p["outlet"], p, f"Asked for ₹{amount:,} in advance")
    push.leads(p["ws"], p["outlet"], f"{p['name']} wants an advance", f"₹{amount:,}")
    bump(p["ws"])


def give_advance(actor, pid, amount):
    p = person(actor["ws"], pid)
    if not access.sees_pay(actor, p) or p["id"] == actor["id"]:
        raise access.Denied("pay.approve")
    amount = int(amount or 0)
    if not 100 <= amount <= max(100, p["pay"]):
        raise Refuse(f"An advance for {p['name']} can be between ₹100 and ₹{p['pay']:,}.")
    db().put("ledger", id=new_id(), ws=p["ws"], outlet=p["outlet"], person=pid, kind="advance", amount=amount, day=iso(), note="Advance", state="agreed", by=actor["name"], at=time.time())
    log(p["ws"], p["outlet"], actor, f"Gave {p['name']} ₹{amount:,} in advance")
    bump(p["ws"])


def settle(actor, lid, yes):
    x = db().one("select * from ledger where id=? and ws=? and state='pending'", lid, actor["ws"])
    if not x:
        raise Refuse("That's already settled.")
    p = person(actor["ws"], x["person"])
    if not access.can(actor, "pay.approve", x["outlet"]) or not access.sees_pay(actor, p) or p["id"] == actor["id"]:
        raise access.Denied("pay.approve")
    db().run("update ledger set state=?, by=?, day=? where id=?", "agreed" if yes else "refused", actor["name"], iso(), lid)
    push.staff(p["id"], "yes" if yes else "no", body=f"₹{x['amount']:,}")
    log(x["ws"], x["outlet"], actor, f"{'Approved' if yes else 'Refused'} {p['name']}'s ₹{x['amount']:,} advance")
    bump(x["ws"])


def approve_pay(actor, outlet, month=None):
    access.need(actor, "pay.approve", outlet)
    if outlet not in place(actor["ws"]).outlets:
        raise Refuse("Pick one outlet first.")
    month = month or month_of()
    if db().one("select 1 from payruns where ws=? and outlet=? and month=?", actor["ws"], outlet, month):
        raise Refuse("This pay list is already approved.")
    ppl = db().rows("select * from people where ws=? and outlet=? and role='staff' and active=1", actor["ws"], outlet)
    total = sum(h["total"] for h in hisaab(actor["ws"], ppl, month).values())
    db().put("payruns", ws=actor["ws"], outlet=outlet, month=month, by=actor["name"], at=time.time(), total=total)
    log(actor["ws"], outlet, actor, f"Approved the {month} pay list, ₹{total:,}")
    bump(actor["ws"])


# ---------- questions for the manager, and limits ----------

def note(p, text):
    text = " ".join(str(text or "").split())[:240]
    if not text:
        raise Refuse("What should I pass on?")
    db().put("notes", id=new_id(), ws=p["ws"], outlet=p["outlet"], person=p["id"], text=text, at=time.time())
    push.leads(p["ws"], p["outlet"], f"Message from {p['name']}", text)
    bump(p["ws"])


def reply(actor, nid, text):
    n = db().one("select * from notes where id=? and ws=? and replied_at is null", nid, actor["ws"])
    if not n:
        raise Refuse("That's already answered.")
    access.need(actor, "roster.edit", n["outlet"])
    push.staff(n["person"], "reply", body=" ".join(str(text or "OK").split())[:120])
    db().run("update notes set reply=?, replied_by=?, replied_at=? where id=?", " ".join(str(text or "OK").split())[:240], actor["name"], time.time(), nid)
    bump(actor["ws"])


LIMITS = {"max_extra": (0, 5000), "min_rest": (8, 16), "max_covers": (1, 10), "paid_leaves": (0, 6), "check_at": (12, 22)}


def limit_text(key, value):
    """One limit in words, the same wherever it's shown or read out."""
    if key == "stations":
        return f"{STATIONS[value['station']][0]} at {OUTLETS[value['outlet']]}: {hour(value['start'])} to {hour(value['end'])}, at least {value['need']} {'person' if value['need'] == 1 else 'people'} a day"
    if key == "no_off":
        return "no day off in exchange on " + (", ".join(DAYS[i] for i in value) or "no particular day, so any day is fine")
    return {"max_extra": lambda v: f"at most ₹{v:,} extra pay for one shift", "min_rest": lambda v: f"at least {v} hours of rest between two shifts", "max_covers": lambda v: f"at most {v} extra shifts a person in 30 days",
            "paid_leaves": lambda v: f"{v} missed shifts a month still paid", "check_at": lambda v: f"check the next day's team every evening at {hour(v * 60)}",
            "auto": lambda v: "start calling as soon as someone can't come" if v else "wait for the manager before calling anyone",
            "quiet": lambda v: "no calls from 10 pm to 7 am, unless the shift starts early" if v else "calls can go out at night too"}[key](value)


def clean_limit(ws, key, value):
    """The value in the shape it's stored, or a clear reason why it can't be used."""
    if key in LIMITS:
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise Refuse("That needs a number.")
        lo, hi = LIMITS[key]
        if not lo <= value <= hi:
            f = (lambda x: f"₹{x:,}") if key == "max_extra" else (lambda x: hour(x * 60)) if key == "check_at" else str
            raise Refuse(f"That has to be between {f(lo)} and {f(hi)}.")
        return value
    if key == "no_off":
        if not isinstance(value, list):
            raise Refuse("Pick the days.")
        value = sorted({int(x) for x in value if str(x).isdigit() and int(x) < 7})
        if len(value) == 7:
            raise Refuse("At least one day has to stay open, or nobody can ever be offered a day off.")
        return value
    if key in ("auto", "quiet"):
        return bool(value)
    if key == "stations" and isinstance(value, dict):
        o, st = value.get("outlet"), value.get("station")
        if o not in place(ws).outlets or st not in NEED[o]:
            raise Refuse(f"{OUTLETS.get(o, 'That outlet')} doesn't run that station.")
        h = hours(ws, o, st)
        try:
            new = {k: h[k] if value.get(k) is None else int(value[k]) for k in ("start", "end", "need")}
        except (TypeError, ValueError):
            raise Refuse("That needs a time or a number.")
        good_hours(new["start"], new["end"])
        if not 0 <= new["need"] <= 6:
            raise Refuse("A station can need 0 to 6 people.")
        return {"outlet": o, "station": st, **new}
    raise Refuse("I don't know that limit.")


def effect(ws, key, value):
    """What a new limit would mean for the people and shifts there are now, so it's changed knowingly."""
    team = db().rows("select * from people where ws=? and role='staff' and active=1", ws)
    if key == "max_extra":
        out = [p["name"] for p in team if 2 * day_pay(p) > value]
        return "Everyone on the team can still be offered extra pay." if not out else f"Extra pay starts at double a normal day, so {len(out)} of {len(team)} staff could then be offered only a day off, not money."
    if key == "min_rest":
        n = sum(h is not None and h < value for p in team for s in shifts(ws, iso(1), iso(7), who=p["id"]) if s["state"] in ("planned", "confirmed") for h in [rest(p, s)])
        return f"{n} shifts in the next week already have less rest than that. They stay, but new ones won't be allowed." if n else "Every shift in the next week already has that much rest."
    if key == "max_covers":
        full = [p["name"] for p in team if extra_lately(p) >= value]
        return f"{', '.join(full)} {'has' if len(full) == 1 else 'have'} already reached that, so they won't be called." if full else "Nobody has reached that yet."
    if key == "paid_leaves":
        n = sum(sum(s["state"] == "absent" for s in shifts(ws, iso()[:8] + "01", iso(), who=p["id"])) > value for p in team)
        return f"This month {n} {'person has' if n == 1 else 'people have'} missed more than that, so their pay is cut for the rest." if n else "Nobody's pay is cut this month with that."
    if key == "stations":
        n = len(_moved(ws, value))
        return f"{n} coming shifts move to the new time, and those people are asked to confirm again." if n else ""
    return ""


def _moved(ws, v):
    """Coming shifts still at the station's old hours. A shift someone timed by hand is left alone."""
    h = hours(ws, v["outlet"], v["station"])
    if (h["start"], h["end"]) == (v["start"], v["end"]):
        return []
    return [s for s in shifts(ws, iso(1), iso(60), v["outlet"]) if s["station"] == v["station"] and s["state"] in ("planned", "confirmed", "open") and (s["start"], s["end"]) == (h["start"], h["end"])]


def change_rule(actor, key, value):
    """Returns what the change means, in a sentence."""
    access.need(actor, "rules.change")
    ws = actor["ws"]
    with db().tx():
        value = clean_limit(ws, key, value)
        means, r = effect(ws, key, value), js(db().one("select rules from ws where id=?", ws)["rules"], {})
        if key == "stations":
            move, short = _moved(ws, value), rules(ws)["min_rest"]
            was = {s["id"]: rest(person(ws, s["person"]), s) for s in move if s["person"]}
            at = r.setdefault("stations", {}).setdefault(value["outlet"], {})
            at[value["station"]] = {k: value[k] for k in ("start", "end", "need")}
            db().run("update ws set rules=? where id=?", json.dumps(r), ws)
            told = set()
            for s in move:
                db().run("update shifts set start=?, end=?, state=?, note=? where id=?", value["start"], value["end"], "planned" if s["person"] else s["state"], "changed" if s["person"] else s["note"], s["id"])
            for s in (shift(ws, s["id"]) for s in move if s["person"]):
                p = person(ws, s["person"])
                h = rest(p, s)
                if h is not None and h < short and (was[s["id"]] is None or was[s["id"]] >= short):
                    raise Refuse(f"{p['name']} would get only {h} hours of rest around {day_name(s['day'])}, and the limit is {short}. Pick another time, or lower the rest limit first.")
                hush(s["id"])
                if p["id"] not in told:
                    told.add(p["id"])
                    push.staff(p["id"], "changed", s)
                if s["day"] <= iso(1):
                    queue_check(s, by=actor)
        else:
            db().run("update ws set rules=? where id=?", json.dumps({**r, key: value}), ws)
        log(ws, None, actor, f"New limit: {limit_text(key, value)}")
        bump(ws)
    return means


def ask_limit(actor, key, value):
    """A manager wants a limit changed. It's checked now, and the owner decides."""
    access.need(actor, "roster.edit")
    ws = actor["ws"]
    if key == "stations" and isinstance(value, dict) and not access.can(actor, "roster.edit", value.get("outlet")):
        raise access.Denied("roster.edit", "That belongs to the other outlet.")
    value = clean_limit(ws, key, value)
    with db().tx():
        db().run("update asks set state='replaced' where ws=? and person=? and key=? and state='pending'", ws, actor["id"], key)
        db().put("asks", id=new_id(), ws=ws, outlet=actor["outlet"], person=actor["id"], key=key, value=json.dumps(value), state="pending", at=time.time())
        log(ws, actor["outlet"], actor, f"Asked the owner for: {limit_text(key, value)}")
        push.leads(ws, actor["outlet"], f"{actor['name']} asks for a new limit", limit_text(key, value), ("owner",))
        bump(ws)
    return effect(ws, key, value)


def settle_ask(actor, aid, yes):
    access.need(actor, "rules.change")
    with db().tx():
        x = db().one("select * from asks where id=? and ws=? and state='pending'", aid, actor["ws"])
        if not x:
            raise Refuse("That's already settled.")
        key, value = x["key"], js(x["value"])
        if yes:
            change_rule(actor, key, value)
        db().run("update asks set state=?, by=? where id=?", "agreed" if yes else "refused", actor["name"], aid)
        push.staff(x["person"], "reply", body=f"{'Yes' if yes else 'No'}: {limit_text(key, value)}")
        log(x["ws"], x["outlet"], actor, f"{'Agreed to' if yes else 'Refused'} {person(x['ws'], x['person'])['name']}'s request: {limit_text(key, value)}")
        bump(x["ws"])


# ---------- the team ----------

PAY = (3000, 200000)  # rupees a month that can be right for one person


def add_person(actor, name, role, outlet=None, lang=None, pay=0, skills=(), own=None):
    """One way in, for the form and for the voice. Returns the new person's row."""
    access.need(actor, "team.manage")
    name = " ".join(str(name or "").split())[:40]
    outlet = None if role == "owner" else (actor["outlet"] or outlet)
    if not any(c.isalpha() for c in name) or role not in access.ROLES or (role != "owner" and outlet not in place(actor["ws"]).outlets):
        raise Refuse("Give a name, a role and an outlet.")
    if not access.can_manage(actor, role, outlet):
        raise access.Denied("team.manage", "Only the owner can add a manager or an owner.")
    skills = [k for k in dict.fromkeys(skills or ()) if k in NEED[outlet]] if role == "staff" else []
    if role == "staff" and not skills:
        raise Refuse(f"Pick at least one station that {OUTLETS[outlet]} runs.")
    pay = int(pay or 0)
    if role != "owner" and not PAY[0] <= pay <= PAY[1]:
        raise Refuse(f"The monthly pay has to be between ₹{PAY[0]:,} and ₹{PAY[1]:,}.")
    with db().tx():
        ppl = db().rows("select name from people where ws=? and active=1", actor["ws"])
        if name.lower() in {x["name"].lower() for x in ppl}:
            raise Refuse(f"There's already a {name} here. Add an initial, like {name} K, so calls reach the right person.")
        if len(ppl) >= 40:
            raise Refuse("This demo is limited to 40 people.")
        pid = new_id()
        db().put("people", id=pid, ws=actor["ws"], name=name, role=role, outlet=outlet, lang=lang if lang in LANGS else place(actor["ws"]).lang, pay=pay, skills=json.dumps(skills), invited_by=actor["id"], own=own, since=iso())
        p = db().one("select * from people where id=?", pid)
        log(actor["ws"], outlet, actor, f"Added {name}, {title(p).lower()}")
        bump(actor["ws"])
    return p


def usual_pay(actor, outlet, station):
    """What others at the same station earn, lowest and highest. Only for someone who may see it."""
    got = [x["pay"] for x in db().rows("select * from people where ws=? and outlet=? and role='staff' and active=1", actor["ws"], outlet) if js(x["skills"], [None])[0] == station and access.sees_pay(actor, x)]
    return (min(got), max(got)) if got else None


# ---------- the clock ----------

def late(s, n):
    """The shift has begun and they haven't checked in. They're phoned first, and replaced only if that doesn't settle it."""
    c = db().one("select * from calls where shift=? and person=? and kind='late' order by at desc", s["id"], s["person"])
    if not c:
        return queue_check(s, "late")
    grace = ON_THE_WAY if c["outcome"] == "yes" else LATE
    if c["state"] != "live" and begins(s) + dt.timedelta(minutes=grace) < n:
        no_show(s)


def tick(ws):
    t = time.time()
    for c in db().rows("select id from calls where ws=? and state='ringing' and at<?", ws, t - RING):
        end(c["id"], "missed")
    for c in db().rows("select id from calls where ws=? and state='live' and answered<?", ws, t - 420):
        end(c["id"])  # the server restarted in the middle of it
    w, n = db().one("select * from ws where id=?", ws), now()
    done, r = js(w["checked"], {}), rules(ws)
    if n.hour >= r["check_at"] and done.get("check") != iso():
        done["check"] = iso()
        db().run("update ws set checked=? where id=?", json.dumps(done), ws)
        if t - w["created"] > 600:  # a sample restaurant opened in the evening starts quiet
            start_check(None, ws)
            for s in shifts(ws, iso(), iso(1)):
                if s["state"] == "open" and ends(s) > n and not db().one("select 1 from covers where shift=? and state in ('calling','manager')", s["id"]):
                    find_cover(None, ws, s["id"], ring=r["auto"])
    for c in db().rows("select * from calls where ws=? and run is null and state='queued' and at<=? order by at", ws, t):
        s = db().one("select * from shifts where id=?", c["shift"])
        if not s or s["person"] != c["person"] or s["state"] not in ("planned", "confirmed") or ends(s) < n:
            db().run("delete from calls where id=?", c["id"])
        elif not busy(c["person"]) and not sleeping(ws, s):
            db().run("update calls set state='ringing', at=? where id=?", t, c["id"])
            push.call(c["id"])
            bump(ws)
    flows.tick(ws, w["created"])
    for c in db().rows("select * from covers where ws=? and state in ('calling','manager')", ws):
        s = shift(ws, c["shift"])
        if ends(s) < n:
            _stop(c)
            db().run("update shifts set state='short' where id=? and person is null", s["id"])
            bump(ws)
        elif c["state"] == "calling":
            with db().tx():
                ring_next(c["id"])
        elif not c["urged"] and t - (c["asked_at"] or c["at"]) > OWNER_AFTER:
            db().run("update covers set urged=1 where id=?", c["id"])
            push.leads(ws, c["outlet"], "A shift is still empty", about(s) + ". Nobody has decided yet.", ("owner",))
    if done.get("day") != iso():
        done["day"] = iso()
        db().run("update ws set checked=? where id=?", json.dumps(done), ws)
        _extend(ws)
    for s in shifts(ws, iso(-1), iso()):
        if s["state"] in ("planned", "confirmed") and w["demo"] and begins(s) < n:
            db().run("update shifts set state='in' where id=?", s["id"])  # nobody is really at the sample restaurant to check in
            bump(ws)
        elif s["state"] in ("planned", "confirmed") and s["person"] and begins(s) + dt.timedelta(minutes=ASK_LATE) < n < ends(s):
            late(s, n)
        elif s["state"] == "in" and ends(s) < n:
            db().run("update shifts set state='done' where id=?", s["id"])
            bump(ws)
        elif s["state"] == "open" and ends(s) < n:
            db().run("update shifts set state='short' where id=?", s["id"])
            bump(ws)


def _extend(ws):
    """Next week repeats this week until someone changes it."""
    top = db().one("select max(day) d from shifts where ws=?", ws)["d"]
    while top and top < iso(13):
        top = (date(top) + dt.timedelta(days=1)).isoformat()
        for s in shifts(ws, *[(date(top) - dt.timedelta(days=7)).isoformat()] * 2):
            who = s["was"] if s["was"] else s["person"]
            if who and not db().one("select 1 from people where id=? and active=1", who):
                if not db().one("select 1 from shifts where ws=? and day=? and outlet=? and station=? and was=?", ws, top, s["outlet"], s["station"], who):
                    _add(ws, s["outlet"], top, s["station"], None, "open", who)
            elif who and not (s["was"] and s["person"] is None and s["state"] not in ("open", "short")) and not db().one("select 1 from shifts where ws=? and day=? and person=?", ws, top, who):
                _add(ws, s["outlet"], top, s["station"], who)
    bump(ws)


def may_remove(actor, x):
    access.need(actor, "team.manage")
    if x["id"] == actor["id"] or not access.can_manage(actor, x["role"], x["outlet"]):
        raise access.Denied("team.manage", "You can't remove that person.")


def remove_person(actor, pid):
    """One way out, for the page and for the voice."""
    x = db().one("select * from people where id=? and ws=? and active=1", pid, actor["ws"])
    if not x:
        raise Refuse("They're not on the team any more.")
    may_remove(actor, x)
    with db().tx():
        db().run("update people set active=0 where id=?", x["id"])
        db().run("delete from sessions where person=?", x["id"])
        log(actor["ws"], x["outlet"], actor, f"Removed {x['name']}")
        leave_team(actor["ws"], x["id"])
        bump(actor["ws"])


def leave_team(ws, pid):
    """Someone was removed. Their coming shifts are empty now, and the ones that can't wait get cover."""
    for s in shifts(ws, iso(), iso(60), who=pid):
        if s["state"] in ("planned", "confirmed") and begins(s) > now():
            undo_deal(s)
            db().run("update shifts set person=null, was=?, state='open' where id=?", pid, s["id"])
            if s["day"] <= iso(1):
                find_cover(None, ws, s["id"], ring=rules(ws)["auto"])
    db().run("delete from calls where person=? and state='queued'", pid)
    db().run("delete from push where person=?", pid)
    for c in db().rows("select id from calls where person=? and state='ringing'", pid):
        end(c["id"], "declined")


from . import flows  # noqa: E402  the calls that do a whole job are built on everything above

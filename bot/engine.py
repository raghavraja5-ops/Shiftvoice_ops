"""Shifts, cover and hisaab. The agent talks; everything it can promise or save is decided here."""
import datetime as dt
import json
import time

from . import access
from .config import NEED, OUTLETS, PEOPLE, RING, RULES, STATIONS
from .store import bump, db, js, new_id

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
EARLY = 90  # minutes before the start when check-in opens
LATE = 20  # minutes after the start before someone who hasn't checked in is replaced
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


def rules(ws):
    return {**RULES, **js(db().one("select rules from ws where id=?", ws)["rules"], {})}


def log(ws, outlet, p, what, ok=True):
    db().put("log", ws=ws, outlet=outlet, person=p["name"] if p else "ShiftVoice", what=what, allowed=int(ok), at=time.time())


# ---------- the sample restaurant ----------

def create_demo():
    ws = new_id()
    with db().tx():
        db().put("ws", id=ws, created=time.time(), seen=time.time(), rules="{}", checked="{}")
        for k, name, role, outlet, lang, pay, skills, _ in PEOPLE:
            db().put("people", id=f"{ws}.{k}", ws=ws, name=name, role=role, outlet=outlet, lang=lang, pay=pay, skills=json.dumps(skills))
        first = min((today().replace(day=1) - today()).days, -12)
        for off in range(first, 14):
            for s in _plan(off):
                state = "done" if off < 0 else "confirmed" if off < 2 and s[0] != "ramesh" else "planned"
                if off == 0:
                    state = "in" if STATIONS[s[2]][1] <= now().hour * 60 else "confirmed"
                    state = "done" if STATIONS[s[2]][2] <= now().hour * 60 else state
                _add(ws, s[1], iso(off), s[2], f"{ws}.{s[0]}", state)
        for who, by, off, kind, rs in (("ramesh", "imran", -9, "extra", 1400), ("farhan", "lakshmi", -7, "day_off", 0), ("prakash", "yusuf", -5, "extra", 1350), ("geeta", "imran", -4, "extra", 1400)):
            _past(ws, who, by, off, kind, rs)
        s = db().one("select * from shifts where ws=? and person=? and day<? order by day desc", ws, f"{ws}.kiran", iso(-2))
        if s:
            db().run("update shifts set state='absent' where id=?", s["id"])
            db().put("shifts", id=new_id(), ws=ws, outlet=s["outlet"], day=s["day"], start=s["start"], end=s["end"], station=s["station"], person=None, state="short", was=s["person"])
        for who, rs, off, state in (("murugan", 3000, -8, "agreed"), ("ramesh", 2000, -6, "agreed"), ("chitra", 2500, -3, "agreed"), ("lakshmi", 2000, 0, "pending")):
            db().put("ledger", id=new_id(), ws=ws, outlet=_outlet(who), person=f"{ws}.{who}", kind="advance", amount=rs, day=iso(off), note="Advance", state=state, by="Karthik" if state == "agreed" else None, at=time.time() + off * 86400)
    return ws


def _outlet(key):
    return next(p[3] for p in PEOPLE if p[0] == key)


def _plan(off):
    """Everyone at their main station, then people with a second skill fill what's still short."""
    out = []
    for o in OUTLETS:
        on = {p[0]: p[6][0] for p in PEOPLE if p[2] == "staff" and p[3] == o and (off - p[7]) % 7}
        for st, n in NEED[o].items():
            for p in PEOPLE:
                if list(on.values()).count(st) >= n:
                    break
                if p[0] in on and st in p[6] and on[p[0]] != st and list(on.values()).count(on[p[0]]) > NEED[o][on[p[0]]]:
                    on[p[0]] = st
        out += [(k, o, st) for k, st in on.items()]
    return out


def _add(ws, outlet, day, station, who, state="planned", was=None, start=None, end=None):
    i, (_, a, b) = new_id(), STATIONS[station]
    db().put("shifts", id=i, ws=ws, outlet=outlet, day=day, start=a if start is None else start, end=b if end is None else end, station=station, person=who, state=state, was=was)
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


# ---------- who can cover, and on what terms ----------

def day_pay(p):
    return round(p["pay"] / 30)


def candidates(ws, s):
    """Everyone at the outlet, sorted into who can be asked and why the others can't."""
    r, yes, no = rules(ws), [], []
    d = date(s["day"])
    around = shifts(ws, (d - dt.timedelta(days=1)).isoformat(), (d + dt.timedelta(days=1)).isoformat())
    since = (today() - dt.timedelta(days=30)).isoformat()
    took = {}
    for x in db().rows("select person from shifts where ws=? and was is not null and person is not null and day>=?", ws, since):
        took[x["person"]] = took.get(x["person"], 0) + 1
    for p in db().rows("select * from people where ws=? and role='staff' and active=1 and outlet=? order by name", ws, s["outlet"]):
        mine = [x for x in around if x["person"] == p["id"]]
        name = {"id": p["id"], "name": p["name"]}
        if s["station"] not in js(p["skills"], []):
            continue
        if p["id"] == s["was"] or any(x["day"] == s["day"] and x["state"] == "absent" for x in mine):
            continue
        if any(x["day"] == s["day"] and x["state"] in WORKING for x in mine):
            no.append({**name, "why": "Already working that day"})
            continue
        gaps = [abs((begins(s) - ends(x)).total_seconds()) / 3600 if ends(x) <= begins(s) else (begins(x) - ends(s)).total_seconds() / 3600 for x in mine if x["state"] in WORKING]
        rest = round(min(gaps)) if gaps else None
        if rest is not None and rest < r["min_rest"]:
            no.append({**name, "why": f"Only {rest} hours of rest"})
            continue
        n = took.get(p["id"], 0)
        if n >= r["max_covers"]:
            no.append({**name, "why": f"Already took {n} extra shifts"})
            continue
        yes.append({**name, "rest": rest, "extra": n, "cost": 2 * day_pay(p)})
    yes.sort(key=lambda x: (x["extra"], x["cost"], x["name"]))
    return yes, no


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
        if on - 1 >= NEED[p["outlet"]].get(x["station"], 0):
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
        if rules(s["ws"])["auto"]:
            find_cover(None, s["ws"], o)
        bump(s["ws"])
    return shift(s["ws"], o)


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
    return cannot_come(lead, s["id"], f"No check-in {LATE} minutes after the start")


def find_cover(actor, ws, sid, cap=None):
    with db().tx():
        s = shift(ws, sid)
        if actor:
            access.need(actor, "cover.run", s["outlet"])
        if s["person"] or s["state"] not in ("open", "short"):
            raise Refuse("That shift already has someone.")
        if db().one("select 1 from covers where shift=? and state='calling'", sid):
            raise Refuse("I'm already calling people for that shift.")
        yes, no = candidates(ws, s)
        ppl = [{**p, "state": "waiting"} for p in yes] + [{**p, "state": "skipped"} for p in no]
        db().run("update covers set state='stopped' where shift=? and state='manager'", sid)
        db().run("update shifts set state='open' where id=?", sid)
        c = new_id()
        db().put("covers", id=c, ws=ws, outlet=s["outlet"], shift=sid, state="calling", cap=cap or rules(ws)["max_extra"], people=json.dumps(ppl), by=actor["id"] if actor else None, at=time.time())
        log(ws, s["outlet"], actor, f"Looking for cover: {STATIONS[s['station']][0].lower()} {day_name(s['day'])}")
        ring_next(c)
        bump(ws)
    return db().one("select * from covers where id=?", c)


def _mark(cover, pid, state, said=None):
    ppl = js(cover["people"], [])
    for p in ppl:
        if p["id"] == pid:
            p["state"] = state
            if said:
                p["said"] = said[:160]
    cover["people"] = json.dumps(ppl)
    db().run("update covers set people=? where id=?", cover["people"], cover["id"])


def ring_next(cid):
    c = db().one("select * from covers where id=?", cid)
    if c["state"] != "calling" or db().one("select 1 from calls where cover=? and state in ('ringing','live')", cid):
        return
    for p in js(c["people"], []):
        if p["state"] == "waiting":
            _mark(c, p["id"], "ringing")
            db().put("calls", id=new_id(), ws=c["ws"], outlet=c["outlet"], person=p["id"], kind="cover", cover=cid, shift=c["shift"], state="ringing", at=time.time())
            return bump(c["ws"])
    db().run("update covers set state='manager' where id=?", cid)
    log(c["ws"], c["outlet"], None, "Nobody could cover. Asked the manager.")
    bump(c["ws"])


def take(call, p, kind, rupees=None, day=None):
    """The first clear yes gets the shift. Checked again here, whatever was said on the call."""
    with db().tx():
        c = db().one("select * from covers where id=?", call["cover"])
        s = shift(c["ws"], c["shift"])
        if c["state"] != "calling" or s["person"]:
            raise Refuse("Someone else has already taken this shift.")
        o = offers(c, p)
        if kind == "day_off":
            if day not in o["days"]:
                raise Refuse("That day isn't available. Available: " + (", ".join(day_name(x) for x in o["days"]) or "none") + ".")
            own = next(x for x in shifts(c["ws"], day, day, who=p["id"]) if x["state"] in ("planned", "confirmed"))
            db().run("update shifts set state='off', note='Swapped for a covered shift' where id=?", own["id"])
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
        _mark(c, p["id"], "yes")
        db().put("ledger", id=new_id(), ws=c["ws"], outlet=c["outlet"], person=p["id"], kind=kind, amount=rupees, day=day or s["day"], note=f"Covering {STATIONS[s['station']][0].lower()} {date(s['day']).day} {date(s['day']):%b}", state="agreed", call=call["id"], by=p["name"], at=time.time())
        db().run("update calls set outcome='yes' where id=?", call["id"])
        log(c["ws"], c["outlet"], p, f"Took {STATIONS[s['station']][0].lower()} {day_name(s['day'])} for " + (f"₹{rupees:,}" if kind == "extra" else f"{day_name(day)} off"))
        bump(c["ws"])
    return deal


def decline(call, p, reason=""):
    db().run("update calls set outcome='no', said=? where id=?", reason[:160], call["id"])
    if call["cover"]:
        _mark(db().one("select * from covers where id=?", call["cover"]), p["id"], "no", reason)
    bump(call["ws"])


def decide(actor, cid, how, rupees=None, pid=None):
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
            assign(actor, c["shift"], pid)
        elif how == "short":
            _stop(c)
            db().run("update shifts set state='short' where id=?", c["shift"])
            log(c["ws"], c["outlet"], actor, "Chose to run short")
        else:
            raise Refuse("I don't know that choice.")
        bump(c["ws"])
    return db().one("select * from covers where id=?", cid)


def _stop(c):
    db().run("update covers set state='stopped', done_at=? where id=?", time.time(), c["id"])
    db().run("update calls set state='done', ended=?, outcome=coalesce(outcome,'stopped') where cover=? and state='ringing'", time.time(), c["id"])


def assign(actor, sid, pid):
    """A manager puts someone on a shift directly."""
    with db().tx():
        s = shift(actor["ws"], sid)
        access.need(actor, "roster.edit", s["outlet"])
        p = person(actor["ws"], pid)
        if p["outlet"] != s["outlet"]:
            raise Refuse(f"{p['name']} works at the other outlet.")
        if any(x["state"] in WORKING and x["id"] != sid for x in shifts(s["ws"], s["day"], s["day"], who=pid)):
            raise Refuse(f"{p['name']} is already working {day_name(s['day'])}.")
        for c in db().rows("select * from covers where shift=? and state in ('calling','manager')", sid):
            _stop(c)
        db().run("update shifts set person=?, state='planned' where id=?", pid, sid)
        log(s["ws"], s["outlet"], actor, f"Put {p['name']} on {STATIONS[s['station']][0].lower()} {day_name(s['day'])}")
        bump(s["ws"])
    return shift(s["ws"], sid)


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
                db().run("delete from shifts where id=?", s["id"])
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
        if d.get("id"):
            if s["state"] not in ("planned", "confirmed"):
                raise Refuse("That shift can't be changed any more.")
            db().run("update shifts set station=?, start=?, end=?, day=? where id=?", st, STATIONS[st][1], STATIONS[st][2], day, d["id"])
        else:
            _add(p["ws"], p["outlet"], day, st, p["id"])
        log(p["ws"], p["outlet"], actor, f"{p['name']}: {STATIONS[st][0].lower()} {day_name(day)}")
        bump(p["ws"])


# ---------- the evening check ----------

def start_check(actor, ws, outlet=None, day=None):
    """Ring everyone who hasn't confirmed. Returns how many phones are ringing."""
    n, day = 0, day or iso(1)
    for o in OUTLETS if not outlet or outlet == "all" else [outlet]:
        if actor:
            access.need(actor, "cover.run", o)
        with db().tx():
            for s in shifts(ws, day, day, o):
                if s["state"] != "planned" or not s["person"] or db().one("select 1 from calls where shift=? and person=? and state in ('ringing','live')", s["id"], s["person"]):
                    continue
                db().put("calls", id=new_id(), ws=ws, outlet=o, person=s["person"], kind="check", shift=s["id"], state="ringing", at=time.time())
                n += 1
            if n:
                log(ws, o, actor, f"Checked who's coming {day_name(day)}")
    if n:
        bump(ws)
    return n


# ---------- calls ----------

def answer(p, cid):
    with db().tx():
        c = db().one("select * from calls where id=? and ws=? and person=?", cid, p["ws"], p["id"])
        if not c or c["state"] != "ringing":
            raise Refuse("That call has ended.")
        db().run("update calls set state='live', answered=? where id=?", time.time(), cid)
        if c["cover"]:
            _mark(db().one("select * from covers where id=?", c["cover"]), p["id"], "talking")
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
        if c["cover"]:
            k = db().one("select * from covers where id=?", c["cover"])
            if c["outcome"] is None:
                _mark(k, c["person"], {"missed": "no_answer", "declined": "no"}.get(state, "no_answer"), {"declined": "Declined the call", "missed": "No answer"}.get(state, "Hung up without deciding"))
            ring_next(c["cover"])
        bump(c["ws"])


def hang_up(p, cid):
    c = db().one("select * from calls where id=? and ws=? and person=?", cid, p["ws"], p["id"])
    if c:
        end(cid, "declined" if c["state"] == "ringing" else "done")


# ---------- hisaab ----------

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
        days = max(0, (upto - dt.date.fromisoformat(a)).days + 1)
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
    log(x["ws"], x["outlet"], actor, f"{'Approved' if yes else 'Refused'} {p['name']}'s ₹{x['amount']:,} advance")
    bump(x["ws"])


def approve_pay(actor, outlet, month=None):
    access.need(actor, "pay.approve", outlet)
    if outlet not in OUTLETS:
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
    bump(p["ws"])


def reply(actor, nid, text):
    n = db().one("select * from notes where id=? and ws=? and replied_at is null", nid, actor["ws"])
    if not n:
        raise Refuse("That's already answered.")
    access.need(actor, "roster.edit", n["outlet"])
    db().run("update notes set reply=?, replied_by=?, replied_at=? where id=?", " ".join(str(text or "OK").split())[:240], actor["name"], time.time(), nid)
    bump(actor["ws"])


LIMITS = {"max_extra": (0, 5000), "min_rest": (8, 16), "max_covers": (1, 10), "paid_leaves": (0, 6), "check_at": (12, 22)}


def change_rule(actor, key, value):
    access.need(actor, "rules.change")
    if key in LIMITS:
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise Refuse("That needs a number.")
        if not LIMITS[key][0] <= value <= LIMITS[key][1]:
            raise Refuse(f"That has to be between {LIMITS[key][0]} and {LIMITS[key][1]}.")
    elif key == "no_off":
        value = sorted({int(x) for x in value if str(x).isdigit() and int(x) < 7}) if isinstance(value, list) else None
        if value is None:
            raise Refuse("Pick the days.")
    elif key == "auto":
        value = bool(value)
    else:
        raise Refuse("I don't know that limit.")
    with db().tx():
        r = js(db().one("select rules from ws where id=?", actor["ws"])["rules"], {})
        db().run("update ws set rules=? where id=?", json.dumps({**r, key: value}), actor["ws"])
        log(actor["ws"], None, actor, f"Changed a limit: {key.replace('_', ' ')}")
        bump(actor["ws"])


# ---------- the clock ----------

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
    if done.get("day") != iso():
        done["day"] = iso()
        db().run("update ws set checked=? where id=?", json.dumps(done), ws)
        _extend(ws)
    for s in shifts(ws, iso(-1), iso()):
        if s["state"] in ("planned", "confirmed") and w["demo"] and begins(s) < n:
            db().run("update shifts set state='in' where id=?", s["id"])  # nobody is really at the sample restaurant to check in
            bump(ws)
        elif s["state"] in ("planned", "confirmed") and s["person"] and begins(s) + dt.timedelta(minutes=LATE) < n < ends(s):
            no_show(s)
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
            if who and not (s["was"] and s["person"] is None and s["state"] not in ("open", "short")) and not db().one("select 1 from shifts where ws=? and day=? and person=?", ws, top, who):
                _add(ws, s["outlet"], top, s["station"], who)
    bump(ws)

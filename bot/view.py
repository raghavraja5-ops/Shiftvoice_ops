"""Builds the screen data for one person. Anything their role can't see is left out here, on the server."""
import datetime as dt
import time

from . import access, accounts, engine, flows, kitchen, studio
from .agent import month
from .config import LANGS, NEED, OUTLETS, STATIONS
from .engine import iso, js
from .store import db


def shift(s, names=None):
    return {"id": s["id"], "day": s["day"], "label": engine.day_name(s["day"]), "start": s["start"], "end": s["end"], "time": engine.when(s), "station": s["station"], "name": STATIONS[s["station"]][0], "person": s["person"], "state": s["state"], "outlet": s["outlet"],
            **({"was": names.get(s["was"])} if names and s["was"] else {})}


def call(c, full=False):
    s = db().one("select * from shifts where id=?", c["shift"]) if c["shift"] else None
    run = c["run"] and db().one("select * from runs where id=?", c["run"])
    out = {"id": c["id"], "kind": c["kind"], "state": c["state"], "at": c["at"], "person": c["person"], "outcome": c["outcome"], "said": c["said"],
           "title": f"{STATIONS[s['station']][0]}, {engine.day_name(s['day'])}" if s else flows.REGULAR[run["flow"]]["name"] if run and run["flow"] in flows.REGULAR else "Message to the team" if run else None, "time": engine.when(s) if s else None, "cover": c["cover"],
           "seconds": round(c["ended"] - c["answered"]) if c["ended"] and c["answered"] else None}
    by = engine.asked_by(c)[0] if c["kind"] not in access.PRIVATE else None
    if by:
        out["by"] = by["name"]
    else:  # a call someone started is known by the first thing they said
        out["about"] = next((x.get("en") or x["text"] for x in js(c["log"], []) if x["who"] == "them"), None)
    if s:
        out["shift"] = shift(s)
    if full:
        out["log"] = js(c["log"], [])
    return out


def state(p, outlet, start=None):
    d, ws, can = db(), p["ws"], [k for k in access.PERMS if access.can(p, k)]
    ring = d.one("select * from calls where ws=? and person=? and state='ringing' order by at desc", ws, p["id"])
    out = {"rev": d.one("select rev from ws where id=?", ws)["rev"], "now": time.time(), "today": iso(), "tomorrow": iso(1), "restaurant": engine.place(ws).name,
           "owner": (d.one("select name from people where ws=? and role='owner' and active=1 order by rowid", ws) or {}).get("name"),
           "me": {"id": p["id"], "name": p["name"], "role": p["role"], "role_name": access.ROLES[p["role"]], "lang": p["lang"], "outlet": p["outlet"], "sign_in": (accounts.of(p) or {}).get("name"), "pin": bool((accounts.of(p) or {}).get("pin")), "sample": p["ws"].startswith("sample-")},
           "can": can, "langs": {k: v[1] for k, v in LANGS.items()}, "ring": call(ring) if ring else None}
    return {**out, **(mine(p) if p["role"] == "staff" else lead(p, outlet, start))}


def mine(p):
    ws = p["ws"]
    return {"shifts": [{**shift(s), **({"back": engine.can_return(s) is not None} if s["state"] == "absent" and engine.ends(s) > engine.now() else {})} for s in engine.shifts(ws, iso(), iso(8), who=p["id"])], "missed": missed(p), "news": flows.news(p), "briefs": studio.feed(p), "hisaab": engine.hisaab(ws, [p])[p["id"]],
            "notes": [{k: n[k] for k in ("id", "text", "at", "reply", "replied_by")} for n in db().rows("select * from notes where ws=? and person=? order by at desc limit 5", ws, p["id"])]}


def missed(p):
    """Shifts this person was called about and can still take, if they ring back."""
    out = []
    for c in db().rows("select * from covers where ws=? and outlet=? and state in ('calling','manager') order by at desc", p["ws"], p["outlet"]):
        x = next((x for x in js(c["people"], []) if x["id"] == p["id"]), None)
        s = engine.shift(c["ws"], c["shift"])
        if x and x["state"] in ("no_answer", "later", "no") and not x.get("firm") and not s["person"] and engine.ends(s) > engine.now() and not engine.working(p, s):
            out.append({"id": c["id"], "shift": shift(s)})
    return out


def cover(c, names):
    s = engine.shift(c["ws"], c["shift"])
    live = db().one("select * from calls where cover=? and state in ('ringing','live')", c["id"])
    deal = js(c["deal"], None)
    if deal and deal.get("day"):
        deal["label"] = engine.day_name(deal["day"])
    return {"id": c["id"], "state": c["state"], "cap": c["cap"], "at": c["at"], "done_at": c["done_at"], "by": names.get(c["person"]), "deal": deal, "shift": shift(s, names),
            "people": js(c["people"], []), "asleep": c["state"] == "calling" and engine.sleeping(c["ws"], s), "call": call(live, True) if live else None}


def lead(p, outlet, start):
    d, ws = db(), p["ws"]
    outs = [p["outlet"]] if p["outlet"] else engine.place(ws).outlets
    outlet = outlet if outlet in outs else "all" if len(outs) > 1 else outs[0]
    here = outs if outlet == "all" else [outlet]
    everyone = d.rows("select * from people where ws=? order by rowid", ws)
    phones = {x["person"] for x in d.rows("select person from invites where ws=? and used is not null", ws)}
    names = {x["id"]: x["name"] for x in everyone}
    try:
        a = dt.date.fromisoformat(start) if start else engine.today()
    except ValueError:
        a = engine.today()
    a = max(engine.today() - dt.timedelta(days=60), min(a, engine.today() + dt.timedelta(days=60)))
    week = [(a + dt.timedelta(days=i)).isoformat() for i in range(7)]
    rows = [s for o in here for s in engine.shifts(ws, week[0], week[-1], o)]
    q = ",".join("?" * len(here))

    def day(x):
        rs = [s for o in here for s in engine.shifts(ws, x, x, o) if s["state"] not in ("absent", "off")]
        return {"total": len(rs), "covered": sum(bool(s["person"]) for s in rs), "confirmed": sum(s["state"] in ("confirmed", "in", "done") and bool(s["person"]) for s in rs)}
    team = [x for x in everyone if x["active"] and (x["outlet"] in here or x["outlet"] is None)]
    paid = [x for x in team if x["role"] != "owner" and access.sees_pay(p, x) and x["id"] != p["id"]]
    his, m = engine.hisaab(ws, paid), engine.month_of()
    r = engine.rules(ws)
    return {
        "outlet": outlet, "outlets": [{"id": o, "name": OUTLETS[o]} for o in outs], "week": week, "stations": {k: {"name": v[0], "title": v[3]} for k in engine.place(ws).stations for v in [STATIONS[k]]},
        "hours": {o: {k: {**h, "time": engine.when(h)} for k in NEED[o] for h in [engine.hours(ws, o, k)]} for o in outs},
        "shifts": [shift(s, names) for s in rows if s["state"] != "off"], "days": {iso(): day(iso()), iso(1): day(iso(1))},
        "people": [{"id": x["id"], "name": x["name"], "role": x["role"], "role_name": access.ROLES[x["role"]], "title": engine.title(x), "outlet": x["outlet"], "outlet_name": OUTLETS.get(x["outlet"], "All outlets"), "lang": LANGS[x["lang"]][0], "joined": x["id"] in phones, "sign_in": (accounts.of(x) or {}).get("name"), "skills": js(x["skills"], []),
                    "can": x["id"] != p["id"] and access.can_manage(p, x["role"], x["outlet"])} for x in team],
        "covers": [cover(c, names) for c in d.rows(f"select * from covers where ws=? and outlet in ({q}) and state in ('calling','manager','covered') order by state='manager' desc, state='calling' desc, at desc limit 12", ws, *here)],
        "unreached": [{**shift(s), "name_of": names.get(s["person"])} for s in engine.unreached(ws, here)],
        "advances": [{"id": x["id"], "person": names.get(x["person"]), "amount": x["amount"], "at": x["at"]} for x in d.rows(f"select * from ledger where ws=? and outlet in ({q}) and state='pending' order by at", ws, *here)],
        "notes": [{"id": x["id"], "person": names.get(x["person"]), "text": x["text"], "at": x["at"]} for x in d.rows(f"select * from notes where ws=? and outlet in ({q}) and replied_at is null order by at", ws, *here)],
        "asks": [{"id": x["id"], "person": names.get(x["person"]), "text": engine.limit_text(x["key"], js(x["value"])), "means": engine.effect(ws, x["key"], js(x["value"])), "at": x["at"]} for x in d.rows("select * from asks where ws=? and state='pending' and (?=1 or person=?) order by at", ws, int(p["role"] == "owner"), p["id"])],
        "calls": [call(c) for c in d.rows(f"select * from calls where ws=? and (outlet in ({q}) or outlet is null) and state!='queued' order by at desc limit 80", ws, *here) if access.reads_call(p, c) and (c["kind"] != "talk" or c["state"] != "live")][:40],
        "pay": [{"id": x["id"], "name": x["name"], "outlet_name": OUTLETS[x["outlet"]], "role": x["role"], **his[x["id"]]} for x in paid],
        "month": {"id": m, "name": f"{engine.today():%B}", "approved": {x["outlet"]: {"by": x["by"], "at": x["at"], "total": x["total"]} for x in d.rows("select * from payruns where ws=? and month=?", ws, m)}},
        "kitchen": [{k: v for k, v in kitchen.brief(ws, o).items() if k in ("outlet", "out", "low", "claim", "supplier")} for o in here],
        "stats": [{"outlet": OUTLETS[o], **month(ws, o)} for o in here],
        "limits": {k: r[k] for k in ("max_extra", "min_rest", "no_off", "max_covers", "paid_leaves", "check_at", "auto", "quiet")},
        "flows": flows.look(p, outs), "matrix": access.matrix(), "roles": access.ROLES, "may_add": [k for k in access.ROLES if access.can_manage(p, k, p["outlet"] or outs[0])],
        "log": [{"id": x["id"], "at": x["at"], "who": x["person"], "what": x["what"], "ok": bool(x["allowed"])} for x in d.rows("select * from log where ws=? order by id desc limit 100", ws) if x["outlet"] in here or (x["outlet"] is None and p["outlet"] is None)][:40],
    }

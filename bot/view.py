"""Builds the screen data for one person. Anything their role can't see is left out here, on the server."""
from . import access, booking, engine
from .config import CHANNELS, COURSES, DISHES, ITEMS, LANGS, NAME, OUTLETS, SUPPLIERS
from .store import db, js


def stop(p, s, who, tasks):
    """A dish or ingredient that is finished, low or broken, and who has been told."""
    limit = engine.rules(p["ws"])["low_off"]
    off = s["mode"] == "off" or s["left_n"] <= limit
    mine = s["by"] == p["id"] and not s["counted"]
    return {"id": s["id"], "item": s["item"], "name": engine.label(s["item"]), "mode": s["mode"], "left": s["left_n"], "at": s["at"], "until": s["until"], "nudged": bool(s["nudged"]),
            "by": who.get(s["by"]), "outlet": s["outlet"], "counted": bool(s["counted"]), "equipment": ITEMS.get(s["item"], {}).get("kind") == "equipment",
            "dishes": [engine.label(x) for x in DISHES if x == s["item"] or s["item"] in DISHES[x]["needs"]],
            "undo_until": s["at"] + engine.UNDO_SECONDS if mine else None,
            "told": [{"to": "Waiters and bookings", "done": s["at"]}] + ([{"to": CHANNELS["online"]["name"], "done": s["at"]}] if off else []) +
                    [{"to": CHANNELS[t["channel"]]["name"], "done": t["done"], "since": t["created"]} for t in tasks if t["stop"] == s["id"]]}


def task(x, who, r):
    return {"kind": "task", "id": x["id"], "outlet": x["outlet"], "app": CHANNELS[x["channel"]]["name"], "want": bool(x["want"]), "dishes": [engine.label(y) for y in js(x["dishes"])],
            "at": x["created"], "late": bool(x["alerted"]), "remind": r["remind_min"] * 60}


def order(p, x, who):
    """An order as staff see it. Amounts only for roles that may see money."""
    lines, out = js(x["lines"]), engine.gone(p["ws"], x["outlet"])
    money = access.can(p, "money.view")
    open_ = bool(x["flagged"]) and x["state"] == "new"
    o = {"kind": "order", "id": x["id"], "outlet": x["outlet"], "code": x["code"], "guest": x["guest"], "channel": x["channel"], "at": x["at"], "state": x["state"], "level": x["level"] or 0,
         "lines": [{"name": engine.label(y), "n": n, "bad": open_ and y in out} for y, n in lines], "open": open_, "since": x["flagged"], "resolved": x["resolved"],
         "by": x["guest"] if x["resolved_by"] == "guest" else who.get(x["resolved_by"]), "self": bool(x["track"]),
         "can": access.can(p, "order.table" if x["channel"] == "table" else "order.delivery", x["outlet"])}
    if money:
        o["total"] = engine.value(lines)
    if open_:
        bad, fits = engine.choices(p["ws"], x)
        o["swaps"], o["keep"] = [], len(lines) > 1
        if bad:
            o["bad"] = engine.label(bad[0])
            o["swaps"] = [{"id": y, "name": engine.label(y), **({"diff": (DISHES[y]["price"] - DISHES[bad[0]]["price"]) * bad[1]} if money else {})} for y in fits]
    return o


def draft(p, x, who):
    limit = engine.rules(p["ws"])["spend_limit"]
    return {"kind": "draft", "id": x["id"], "outlet": x["outlet"], "supplier": SUPPLIERS[x["supplier"]]["name"], "total": x["total"], "state": x["state"], "by": who.get(x["by"]), "at": x["created"],
            "lines": [{"name": engine.label(l["item"]), "qty": f"{l['qty']} {l['unit']}", "cost": l["cost"]} for l in js(x["lines"])], "text": engine.draft_text(x),
            "over": x["total"] > limit and p["role"] != "owner", "limit": limit}


def todo(p, outs, who, r):
    """What this person should do next. The nearest person is asked first; bosses are asked only when something is stuck."""
    d, ws, out = db(), p["ws"], []
    first = {"manager": 1, "owner": 2}.get(p["role"], 0)
    for o in outs:
        if access.can(p, "stock.report", o):
            out += [{"kind": "check", "id": x["id"], "outlet": o, "name": engine.label(x["item"]), "by": who.get(x["asked_by"]), "at": x["at"]}
                    for x in d.rows("select * from checks where ws=? and outlet=? and state='open'", ws, o)]
        if access.can(p, "task.done", o):
            out += [task(x, who, r) for x in d.rows("select * from tasks where ws=? and outlet=? and done is null and cancelled is null order by created", ws, o) if p["role"] == "counter" or x["alerted"]]
        out += [order(p, x, who) for x in d.rows("select * from orders where ws=? and outlet=? and flagged is not null and state='new' order by flagged", ws, o)
                if (x["level"] or 0) >= first and access.can(p, "order.table" if x["channel"] == "table" else "order.delivery", o)]
        if access.can(p, "supplier.approve", o):
            out += [draft(p, x, who) for x in d.rows("select * from drafts where ws=? and outlet=? and state='open'", ws, o) if (x["total"] > r["spend_limit"]) == (p["role"] == "owner")]
    return out


def chat(p, who):
    d, ws, out = db(), p["ws"], []
    pend = d.one("select data from pending where ws=? and person=?", ws, p["id"])
    live = [str(o["id"]) for o in js(pend["data"])["options"]] if pend else None
    for m in d.rows("select * from (select * from messages where ws=? and thread=? order by id desc limit 40) order by id", ws, p["id"]):
        c = js(m["card"]) if m["card"] else None
        if c and c["kind"] == "ask":
            c = {**c, "open": [str(o["id"]) for o in c["options"]] == live}
            live = None if c["open"] else live
        elif c and c["kind"] == "rule":
            x = d.one("select * from rule_drafts where id=? and ws=?", c["id"], ws)
            c = {"kind": "rule", "id": x["id"], "text": x["readback"], "state": x["state"]}
        out.append({"id": m["id"], "me": m["who"] == "person", "text": m["text"], "at": m["at"], "card": c})
    return out


def dishes(ws, outlet, money=True):
    return [{"id": k, "name": v["name"], "course": DISHES[k]["course"], "veg": v["veg"], "sell": v["sell"], "deliver": v["deliver"], "left": v["left"], "since": v["since"] if not v["sell"] else None,
             "why": engine.label(v["why"]) if v["why"] and v["why"] != k else None, **({"price": v["price"]} if money else {})} for k, v in engine.menu(ws, outlet).items()]


def state(p, outlet):
    d, ws = db(), p["ws"]
    outs = [p["outlet"]] if p["outlet"] else list(OUTLETS)
    if outlet not in outs:
        outlet = "all" if len(outs) > 1 else outs[0]
    here = outs if outlet == "all" else [outlet]
    w, who, r = d.one("select * from ws where id=?", ws), {x["id"]: x["name"] for x in d.rows("select id,name from people where ws=?", ws)}, engine.rules(ws)
    can, money = [k for k in access.PERMS if access.can(p, k)], access.can(p, "money.view")
    marks = ",".join("?" * len(here))
    tasks = d.rows(f"select * from tasks where ws=? and outlet in ({marks}) and want=0 and cancelled is null", ws, *here)
    out = {"rev": w["rev"], "now": engine.now(), "restaurant": NAME, "me": {"id": p["id"], "name": p["name"], "role": p["role"], "role_name": access.ROLES[p["role"]], "lang": p["lang"], "outlet": p["outlet"]},
           "outlet": outlet, "outlets": [{"id": o, "name": OUTLETS[o]["name"]} for o in outs], "can": can, "langs": LANGS, "courses": COURSES, "todo": todo(p, here, who, r),
           "stops": [stop(p, s, who, tasks) for o in here for s in reversed(engine.stops(ws, o))], "menu": {o: dishes(ws, o, money) for o in here}, "chat": chat(p, who)}
    chans = [c for c, k in (("table", "order.table"), ("other", "order.delivery")) if k in can]
    if chans:
        out["orders"] = [order(p, x, who) for x in d.rows(f"select * from orders where ws=? and outlet in ({marks}) and at>? order by coalesce(flagged,0) desc, at desc limit 60", ws, *here, engine.now() - 57600)
                         if ("table" if x["channel"] == "table" else "other") in chans]
        out["public"] = w["public"]
    if "booking.view" in can:
        out["bookings"] = [{"id": x["id"], "name": x["name"], "phone": x["phone"], "party": x["party"], "table": x["tbl"], "when": booking.nice(x["starts"]) if x["starts"] else None, "call": x["state"] == "call", "note": x["note"]}
                           for x in d.rows(f"select * from bookings where ws=? and outlet in ({marks}) and (state='call' or starts>?) order by state='call' desc, starts limit 40", ws, *here, engine.now() - 7200)]
    if "report.view" in can:
        out["tonight"] = [{**engine.tonight(ws, o), "name": OUTLETS[o]["name"]} for o in here]
        out["slip"] = engine.slip_text(ws, here)
        out["sent"] = [draft(p, x, who) for x in d.rows(f"select * from drafts where ws=? and outlet in ({marks}) and state='approved' order by at desc limit 10", ws, *here)]
    if "team.manage" in can:
        out["team"] = [{"id": x["id"], "name": x["name"], "role": x["role"], "role_name": access.ROLES[x["role"]], "outlet": OUTLETS[x["outlet"]]["name"] if x["outlet"] else "All outlets",
                        "can": x["id"] != p["id"] and access.can_manage(p, x["role"], x["outlet"])}
                       for x in d.rows("select * from people where ws=? and active=1 order by rowid", ws) if p["outlet"] in (None, x["outlet"]) or x["outlet"] is None]
        out["matrix"], out["roles"] = access.matrix(), access.ROLES
        out["may_add"] = [k for k in access.ROLES if access.can_manage(p, k, p["outlet"] or next(iter(OUTLETS)))]
    if "log.view" in can:
        out["log"] = [{"id": x["id"], "at": x["at"], "who": who.get(x["person"], "ShiftVoice"), "what": x["what"], "ok": bool(x["allowed"]), "outlet": OUTLETS[x["outlet"]]["name"] if x["outlet"] in OUTLETS else None}
                      for x in d.rows("select * from log where ws=? order by id desc limit 120", ws) if x["outlet"] in here or (x["outlet"] is None and p["outlet"] is None)][:60]
        out["rules"] = {k: r[k] for k in ("low_off", "remind_min", "alert_min", "spend_limit")}
        out["swaps"] = [{"dish": engine.label(a), "to": engine.label(b)} for a, b in r["swaps"].items()]
    return out


def public_menu(ws, outlet):
    return {"restaurant": NAME, "outlet": outlet, "outlets": [{"id": k, "name": v["name"]} for k, v in OUTLETS.items()], "courses": COURSES, "items": dishes(ws, outlet)}


def tracked(x):
    """An order as its customer sees it."""
    lines, out = js(x["lines"]), engine.gone(x["ws"], x["outlet"])
    open_ = bool(x["flagged"]) and x["state"] == "new"
    o = {"restaurant": NAME, "outlet": x["outlet"], "outlet_name": OUTLETS[x["outlet"]]["name"], "code": x["code"], "guest": x["guest"], "table": x["channel"] == "table", "at": x["at"], "state": x["state"],
         "lines": [{"id": y, "name": engine.label(y), "veg": DISHES[y]["veg"], "n": n, "price": DISHES[y]["price"], "bad": open_ and y in out} for y, n in lines],
         "total": engine.value(lines), "was": x["was"], "open": open_, "resolved": x["resolved"], "mine": x["resolved_by"] == "guest", "resolved_at": x["resolved_at"]}
    if open_:
        bad, fits = engine.choices(x["ws"], x)
        if bad:
            o["bad"] = {"id": bad[0], "name": engine.label(bad[0]), "n": bad[1], "price": DISHES[bad[0]]["price"], "veg": DISHES[bad[0]]["veg"]}
            o["swaps"] = [{"id": y, "name": engine.label(y), "veg": DISHES[y]["veg"], "price": DISHES[y]["price"], "diff": (DISHES[y]["price"] - DISHES[bad[0]]["price"]) * bad[1]} for y in fits]
            o["keep"] = len(lines) > 1
    return o

"""Builds the screen data for one person. Anything their role can't see is left out here, on the server."""
import json

from . import access, engine
from .config import CHANNELS, DISHES, ITEMS, LANGS, OUTLETS, SUPPLIERS
from .store import db, js


def names(ws):
    return {p["id"]: p["name"] for p in db().rows("select id,name from people where ws=?", ws)}


def card(p, c, who, menus):
    """Fill a stored card with the live state, so an old message never shows a stale button."""
    d, ws, k = db(), p["ws"], c["kind"]
    if k == "ask":
        pend = d.one("select data from pending where ws=? and person=?", ws, c.get("for"))
        return {**c, "open": bool(pend) and c.get("for") == p["id"] and [str(o["id"]) for o in js(pend["data"])["options"]] == [str(o["id"]) for o in c["options"]]}
    if k == "back":
        return {"kind": "back", "item": engine.label(c["item"]), "dishes": [engine.label(x) for x in c["dishes"]]}
    if k in ("stop", "isback"):
        s = d.one("select * from stops where id=? and ws=?", c["id"], ws)
        hit = [x for x in DISHES if x == s["item"] or s["item"] in DISHES[x]["needs"]]
        tasks = d.rows("select channel,done,cancelled,created from tasks where ws=? and stop=? and want=0", ws, s["id"])
        limit = engine.rules(ws)["low_off"]
        off = s["mode"] == "off" or s["left_n"] <= limit
        mine = s["by"] == p["id"]
        return {"kind": k, "id": s["id"], "item": engine.label(s["item"]), "mode": s["mode"], "left": s["left_n"], "at": s["at"], "until": s["until"], "by": who.get(s["by"]),
                "heard": s["heard"], "dishes": [engine.label(x) for x in hit], "open": s["ended"] is None, "undone": bool(s["undone"]), "ended": s["ended"],
                "equipment": s["item"] in ITEMS and ITEMS[s["item"]]["kind"] == "equipment",
                "undo_until": s["at"] + engine.UNDO_SECONDS if mine and p["role"] == "cook" else None, "can_undo": access.can(p, "stock.report", s["outlet"]) and (mine or p["role"] != "cook"),
                "told": ([{"to": "Waiters and bookings", "at": s["at"]}] + ([{"to": CHANNELS["test"]["name"], "at": s["at"]}] if off else []) +
                         [{"to": CHANNELS[t["channel"]]["name"], "at": t["done"], "since": t["created"]} for t in tasks if not t["cancelled"]])}
    if k == "check":
        x = d.one("select * from checks where id=? and ws=?", c["id"], ws)
        return {"kind": k, "id": x["id"], "item": engine.label(x["item"]), "by": who.get(x["asked_by"]), "open": x["state"] == "open", "state": x["state"], "can": access.can(p, "stock.report", x["outlet"])}
    if k in ("task", "late"):
        x = d.one("select * from tasks where id=? and ws=?", c["id"], ws)
        r = engine.rules(ws)
        return {"kind": k, "id": x["id"], "app": CHANNELS[x["channel"]]["name"], "want": x["want"], "dishes": [engine.label(y) for y in js(x["dishes"])], "created": x["created"],
                "done": x["done"], "done_by": who.get(x["done_by"]), "cancelled": bool(x["cancelled"]), "alerted": x["alerted"], "remind": r["remind_min"] * 60, "alert": r["alert_min"] * 60,
                "can": access.can(p, "task.done", x["outlet"])}
    if k == "order":
        x = d.one("select * from orders where id=? and ws=?", c["id"], ws)
        return order(p, x, who, menus)
    if k == "draft":
        x = d.one("select * from drafts where id=? and ws=?", c["id"], ws)
        limit = engine.rules(ws)["spend_limit"]
        return {"kind": k, "id": x["id"], "supplier": SUPPLIERS[x["supplier"]]["name"], "outlet": OUTLETS[x["outlet"]]["name"], "total": x["total"], "state": x["state"], "by": who.get(x["by"]),
                "lines": [{"item": engine.label(l["item"]), "qty": f"{l['qty']} {l['unit']}", "cost": l["cost"]} for l in js(x["lines"])], "text": engine.draft_text(x),
                "over": x["total"] > limit and p["role"] != "owner", "limit": limit}
    if k == "rule":
        x = d.one("select * from rule_drafts where id=? and ws=?", c["id"], ws)
        return {"kind": k, "id": x["id"], "text": x["readback"], "state": x["state"]}
    if k == "booking":
        x = d.one("select * from bookings where id=? and ws=?", c["id"], ws)
        from .booking import nice
        return {"kind": k, "id": x["id"], "name": x["name"], "phone": x["phone"], "party": x["party"], "when": nice(x["starts"]), "table": x["tbl"], "note": x["note"]}
    return c


def order(p, x, who, menus):
    m = menus(x["outlet"])
    lines = js(x["lines"])
    bad = [y for y, _ in lines if not m[y]["sell"]]
    perm = "order.table" if x["channel"] == "table" else "order.delivery"
    out = {"kind": "order", "id": x["id"], "code": x["code"], "guest": x["guest"], "app": x["channel"], "at": x["at"], "state": x["state"],
           "lines": [{"name": engine.label(y), "n": n, "bad": y in bad and x["state"] == "new"} for y, n in lines],
           "open": bool(x["flagged"]) and x["state"] == "new", "resolved": x["resolved"], "by": who.get(x["resolved_by"]), "can": access.can(p, perm, x["outlet"]),
           "needs": "a waiter or manager" if x["channel"] == "table" else "the counter or a manager", "swaps": []}
    if out["open"] and bad:
        out["bad"] = engine.label(bad[0])
        out["swaps"] = [{"id": y, "name": engine.label(y)} for y in engine.swaps(p["ws"], x["outlet"], bad[0], False) if y not in [q for q, _ in lines] or len(lines) == 1][:3]
        if access.can(p, "money.view"):
            for s in out["swaps"]:
                s["diff"] = DISHES[s["id"]]["price"] - DISHES[bad[0]]["price"]
    return out


def needs(p, outs, who, menus):
    """What this person should do next. The nearest person is asked first; the boss only sees what is stuck."""
    d, ws, out = db(), p["ws"], []
    for o in outs:
        if access.can(p, "stock.report", o):
            out += [("kitchen", o, {"kind": "check", "id": x["id"]}) for x in d.rows("select id from checks where ws=? and outlet=? and state='open'", ws, o)]
        if p["role"] == "counter":
            out += [("counter", o, {"kind": "task", "id": x["id"]}) for x in d.rows("select id from tasks where ws=? and outlet=? and done is null and cancelled is null order by created", ws, o)]
        elif access.can(p, "task.done", o):
            out += [("counter", o, {"kind": "late", "id": x["id"]}) for x in d.rows("select id from tasks where ws=? and outlet=? and done is null and cancelled is null and alerted is not null", ws, o)]
        for x in d.rows("select id,channel,level from orders where ws=? and outlet=? and flagged is not null and resolved is null and state='new'", ws, o):
            first = {"manager": 1, "owner": 2}.get(p["role"], 0)  # floor staff first, then the manager, then the owner
            if (x["level"] or 0) >= first and access.can(p, "order.table" if x["channel"] == "table" else "order.delivery", o):
                out.append(("orders", o, {"kind": "order", "id": x["id"]}))
        if access.can(p, "supplier.approve", o):
            limit = engine.rules(ws)["spend_limit"]
            out += [("stores", o, {"kind": "draft", "id": x["id"]}) for x in d.rows("select id,total from drafts where ws=? and outlet=? and state='open'", ws, o)
                    if (x["total"] > limit) == (p["role"] == "owner")]
    return [{"bot": b, "outlet": o, "card": card(p, c, who, menus)} for b, o, c in out]


def state(p, outlet):
    d, ws = db(), p["ws"]
    outs = [p["outlet"]] if p["outlet"] else list(OUTLETS)
    if outlet not in outs:
        outlet = "all" if p["outlet"] is None and outlet == "all" else outs[0]
    here = outs if outlet == "all" else [outlet]
    w = d.one("select * from ws where id=?", ws)
    who, cache = names(ws), {}
    menus = lambda o: cache.setdefault(o, engine.menu(ws, o))
    bots = []
    for b in access.bots_for(p):
        ths = [engine.thread(b, o, p) for o in here] if b != "munshi" else [engine.thread(b, None, p)]
        q = ",".join("?" * len(ths))
        msgs = d.rows(f"select * from (select * from messages where ws=? and thread in ({q}) order by id desc limit 40) order by id", ws, *ths)
        out = []
        for m in msgs:
            c = card(p, js(m["card"]), who, menus) if m["card"] else None
            if c and c["kind"] == "late" and (c["done"] or c["cancelled"]) and not m["text"]:
                continue
            out.append({"id": m["id"], "who": m["who"], "me": m["person"] == p["id"] and m["who"] == "person", "name": who.get(m["person"]), "text": m["text"], "at": m["at"],
                        "card": c, "outlet": OUTLETS[m["outlet"]]["name"] if outlet == "all" and m["outlet"] in OUTLETS else None})
        bots.append({"id": b, "name": access.BOTS[b]["name"], "job": access.BOTS[b]["job"], "messages": out})
    need = needs(p, outs, who, menus)
    money = access.can(p, "money.view")
    out = {"rev": w["rev"], "now": engine.now(), "me": {"id": p["id"], "name": p["name"], "role": p["role"], "role_name": access.ROLES[p["role"]], "lang": p["lang"], "outlet": p["outlet"]},
           "outlet": outlet, "outlets": [{"id": o, "name": OUTLETS[o]["name"]} for o in outs], "bots": bots, "needs": need, "public": w["public"],
           "can": [k for k in access.PERMS if access.can(p, k)], "langs": LANGS,
           "menu": {o: [{"id": k, "name": v["name"], "sell": v["sell"], "deliver": v["deliver"], "left": v["left"], "why": engine.label(v["why"]) if v["why"] else None, "veg": v["veg"],
                         **({"price": v["price"]} if money else {})} for k, v in menus(o).items()] for o in here},
           "off": [{"id": s["id"], "item": s["item"], "name": engine.label(s["item"]), "mode": s["mode"], "left": s["left_n"], "at": s["at"], "outlet": o} for o in here for s in engine.stops(ws, o)]}
    if access.can(p, "report.view"):
        out["tonight"] = [{**engine.tonight(ws, o), "name": OUTLETS[o]["name"]} for o in outs]
        out["slip"] = engine.slip_text(ws, outs)
    if access.can(p, "team.manage"):
        ppl = d.rows("select * from people where ws=? and active=1 order by rowid", ws)
        out["team"] = [{"id": x["id"], "name": x["name"], "role": x["role"], "role_name": access.ROLES[x["role"]], "outlet": OUTLETS[x["outlet"]]["name"] if x["outlet"] else "All outlets",
                        "can": x["id"] != p["id"] and access.can_manage(p, x["role"], x["outlet"])} for x in ppl if p["outlet"] in (None, x["outlet"]) or x["outlet"] is None]
        out["matrix"], out["roles"] = access.matrix(), access.ROLES
        out["may_add"] = [r for r in access.ROLES if access.can_manage(p, r, p["outlet"] or "indiranagar")]
    if access.can(p, "log.view"):
        q = d.rows("select * from log where ws=? order by id desc limit 120", ws)
        out["log"] = [{"at": x["at"], "who": who.get(x["person"], "The bot"), "what": x["what"], "ok": bool(x["allowed"]), "outlet": OUTLETS[x["outlet"]]["name"] if x["outlet"] in OUTLETS else None}
                      for x in q if p["outlet"] is None or x["outlet"] == p["outlet"]][:60]
        r = engine.rules(ws)
        out["rules"] = [{"kind": k, "text": engine.rule_text({"kind": k, "value": r[k]})} for k in ("low_off", "remind_min", "alert_min", "spend_limit")] + \
                       [{"kind": "swap", "text": engine.rule_text({"kind": "swap", "dish": a, "to": b})} for a, b in r["swaps"].items()]
    return out


def shop(ws, outlet):
    """The practice delivery page. It reads its own listing, the way a real delivery app would."""
    m = engine.menu(ws, outlet)
    on = {r["dish"]: r for r in db().rows("select * from listings where ws=? and outlet=? and channel='test'", ws, outlet)}
    out = []
    for k, v in DISHES.items():
        s = db().one("select at from stops where id=?", m[k]["stop"]) if m[k]["stop"] else None
        out.append({"id": k, "name": v["name"], "price": v["price"], "veg": v["veg"], "on": bool(on[k]["is_on"]), "took": round(on[k]["changed"] - s["at"], 1) if s and not on[k]["is_on"] else None})
    return out

"""What happens when someone says a dish is finished. Plain rules, no AI in this file."""
import json
import secrets
import time

from . import access
from .config import AMBIGUOUS, CHANNELS, DISHES, ITEMS, NAME, ORDERS, OUTLETS, PEOPLE, RULES, SUPPLIERS
from .store import bump, db, js, new_id

UNDO_SECONDS = 60


class Ask(Exception):
    """The engine needs one more answer before it can act."""

    def __init__(self, text, options, then, key=None):
        self.text, self.options, self.then, self.key = text, options, then, key
        super().__init__(text)


class Refuse(Exception):
    pass


def now():
    return time.time()


def label(item):
    return (DISHES.get(item) or ITEMS.get(item))["name"]


def value(lines):
    return sum(DISHES[x]["price"] * n for x, n in lines)


# ---------- setting up ----------

def create_demo():
    d, t = db(), now()
    ws = new_id()
    with d.tx():
        d.put("ws", id=ws, created=t, seen=t, rules=json.dumps(RULES), public=secrets.token_urlsafe(6), demo=1)
        for key, name, role, outlet, lang in PEOPLE:
            d.put("people", id=f"{ws}.{key}", ws=ws, name=name, role=role, outlet=outlet, lang=lang)
        for o in OUTLETS:
            for ch in CHANNELS:
                for dish in DISHES:
                    d.put("listings", ws=ws, outlet=o, channel=ch, dish=dish, is_on=1, changed=t)
        for o, ch, code, guest, lines, ago, state in ORDERS:
            d.put("orders", id=new_id(), ws=ws, outlet=o, channel=ch, code=code, guest=guest, lines=json.dumps(lines), at=t - ago * 60, state=state,
                  track=secrets.token_urlsafe(12) if ch == "table" else None)
    return ws


def rules(ws):
    r = dict(RULES)
    r.update(js(db().one("select rules from ws where id=?", ws)["rules"], {}))
    return r


def say(person, outlet, text, card=None, who="bot", lang="en-IN", rid=None):
    """One private conversation per person."""
    return db().put("messages", ws=person["ws"], thread=person["id"], outlet=outlet, who=who, person=person["id"], text=text,
                    card=json.dumps(card) if card else None, lang=lang, at=now(), rid=rid)


def log(ws, outlet, person, what, allowed=True):
    db().put("log", ws=ws, outlet=outlet, person=person["id"] if person else None, what=what, allowed=int(allowed), at=now())


# ---------- what can be sold right now ----------

def stops(ws, outlet):
    return db().rows("select * from stops where ws=? and outlet=? and ended is null order by at", ws, outlet)


def menu(ws, outlet):
    """The one answer to 'can we sell this?', used by waiters, bookings, delivery and the kitchen."""
    limit = rules(ws)["low_off"]
    active = stops(ws, outlet)
    out = {}
    for d, v in DISHES.items():
        hits = [s for s in active if s["item"] == d or s["item"] in v["needs"]]
        off = next((s for s in hits if s["mode"] == "off"), None)
        low = min((s for s in hits if s["mode"] == "low"), key=lambda s: s["left_n"], default=None)
        out[d] = {"id": d, "name": v["name"], "price": v["price"], "veg": v["veg"],
                  "sell": off is None, "deliver": off is None and not (low and low["left_n"] <= limit),
                  "left": low["left_n"] if low and not off else None, "stop": (off or low or {}).get("id"),
                  "why": (off or low or {}).get("item"), "since": (off or low or {}).get("at")}
    return out


def swaps(ws, outlet, dish, delivery):
    m = menu(ws, outlet)
    first = rules(ws)["swaps"].get(dish)
    picks = [first] if first else []
    picks += [x for x in DISHES[dish]["swap"] if x not in picks]
    picks += [x for x in DISHES if DISHES[x]["veg"] == DISHES[dish]["veg"] and x not in picks and x != dish]
    return [x for x in picks if suits(dish, x) and m[x]["deliver" if delivery else "sell"]][:3]


def suits(dish, to):
    """A vegetarian dish is only ever replaced by another vegetarian dish."""
    return to != dish and (DISHES[to]["veg"] or not DISHES[dish]["veg"])


# ---------- the chain reaction ----------

def report(person, outlet, action, item, left=None, minutes=None, heard=None):
    """action: finished, low, back, broken. Returns facts for the reply."""
    ws = person["ws"]
    access.need(person, "stock.report", outlet)
    if item in AMBIGUOUS:
        raise Ask("Which one?", [{"id": o, "label": label(o)} for o in AMBIGUOUS[item]["options"]],
                  {"do": "report", "action": action, "left": left, "minutes": minutes, "outlet": outlet}, "which")
    with db().tx():
        t, before = now(), menu(ws, outlet)
        mine = [s for s in stops(ws, outlet) if s["item"] == item]
        if action == "low" and left is None:
            raise Ask("How many plates are left?", [{"id": n, "label": str(n)} for n in (1, 2, 3, 5)],
                      {"do": "report", "action": "low", "item": item, "outlet": outlet}, "howmany")
        if action == "low" and left <= 0:
            action = "finished"
        if action == "back":
            return _back(person, outlet, item, mine, before, t)
        mode = "low" if action == "low" else "off"
        same = next((s for s in mine if s["mode"] == mode and not s["counted"] and s["left_n"] == (left if mode == "low" else None)), None)
        if same:
            return {"kind": "already", "item": item, "since": same["at"], "stop": same["id"], "stopped": [], "low": []}
        for s in mine:
            db().run("update stops set ended=?, ended_by=? where id=?", t, "replaced", s["id"])
        sid = new_id()
        db().put("stops", id=sid, ws=ws, outlet=outlet, item=item, mode=mode, left_n=left if mode == "low" else None,
                 until=t + minutes * 60 if minutes else None, by=person["id"], at=t, heard=heard)
        after = menu(ws, outlet)
        stopped = [d for d in DISHES if before[d]["sell"] and not after[d]["sell"]]
        off_delivery = [d for d in DISHES if before[d]["deliver"] and not after[d]["deliver"]]
        log(ws, outlet, person, f"{label(item)} {'finished' if mode == 'off' else f'low, {left} left'}")
        tasks = settle(ws, outlet, sid)
        flagged = settle_orders(ws, outlet, sid)
        draft = add_to_draft(ws, outlet, item) if mode == "off" else None
        bump(ws)
        return {"kind": "broken" if item in ITEMS and ITEMS[item]["kind"] == "equipment" else mode, "item": item, "left": left, "minutes": minutes,
                "stop": sid, "stopped": stopped, "off_delivery": off_delivery, "tasks": len(tasks), "orders": len(flagged), "draft": bool(draft)}


def _back(person, outlet, item, mine, before, t):
    ws = person["ws"]
    if not mine:
        if item in DISHES and not before[item]["sell"]:
            why = before[item]["why"]
            raise Ask(f"{label(why)} is still marked finished. Is it back?", [{"id": why, "label": f"Yes, {label(why)} is back"}, {"id": "no", "label": "No"}],
                      {"do": "report", "action": "back", "outlet": outlet}, "stillout")
        return {"kind": "wasnt", "item": item, "stopped": [], "low": []}
    for s in mine:
        db().run("update stops set ended=?, ended_by=? where id=?", t, person["id"], s["id"])
    after = menu(ws, outlet)
    again = [d for d in DISHES if after[d]["deliver"] and not before[d]["deliver"] or after[d]["sell"] and not before[d]["sell"]]
    log(ws, outlet, person, f"{label(item)} back")
    tasks = settle(ws, outlet, mine[-1]["id"])
    settle_orders(ws, outlet, None)
    clean_drafts(ws, outlet)
    bump(ws)
    return {"kind": "back", "item": item, "again": again, "tasks": len(tasks), "stopped": []}


def undo(person, stop_id):
    ws = person["ws"]
    s = db().one("select * from stops where id=? and ws=?", stop_id, ws)
    if not s:
        raise Refuse("I can't find that one.")
    access.need(person, "stock.report", s["outlet"])
    if s["ended"]:
        raise Refuse("That's already changed.")
    if person["role"] == "cook" and (s["by"] != person["id"] or now() - s["at"] > UNDO_SECONDS):
        raise Refuse(f"Undo is only for the first minute. Say “{label(s['item'])} is back” instead.")
    with db().tx():
        t = now()
        db().run("update stops set ended=?, ended_by=?, undone=1 where id=?", t, person["id"], stop_id)
        db().run("update stops set ended=null, ended_by=null where ws=? and outlet=? and item=? and ended_by='replaced' and ended=?", ws, s["outlet"], s["item"], s["at"])
        db().run("update orders set was=null where stop=? and state<>'cancelled'", stop_id)  # a mistake didn't put those sales at risk
        log(ws, s["outlet"], person, f"Undid: {label(s['item'])} finished")
        settle(ws, s["outlet"], stop_id)
        settle_orders(ws, s["outlet"], None)
        clean_drafts(ws, s["outlet"])
        bump(ws)
    return {"kind": "undone", "item": s["item"]}


def settle(ws, outlet, stop_id):
    """Make each delivery app match the kitchen: flip the connected one, give a person a task for the others."""
    d, t, m, made = db(), now(), menu(ws, outlet), []
    for ch, info in CHANNELS.items():
        on = {r["dish"]: r["is_on"] for r in d.rows("select dish,is_on from listings where ws=? and outlet=? and channel=?", ws, outlet, ch)}
        want = {x: int(m[x]["deliver"]) for x in DISHES}
        if info["auto"]:
            for x in DISHES:
                if on[x] != want[x]:
                    d.run("update listings set is_on=?, changed=? where ws=? and outlet=? and channel=? and dish=?", want[x], t, ws, outlet, ch, x)
            continue
        covered = set()
        for task in d.rows("select * from tasks where ws=? and outlet=? and channel=? and done is null and cancelled is null", ws, outlet, ch):
            keep = [x for x in js(task["dishes"]) if want[x] == task["want"] and on[x] != want[x]]
            if not keep:
                d.run("update tasks set cancelled=? where id=?", t, task["id"])
            else:
                if keep != js(task["dishes"]):
                    d.run("update tasks set dishes=? where id=?", json.dumps(keep), task["id"])
                covered |= set(keep)
        for w in (0, 1):
            todo = [x for x in DISHES if want[x] == w and on[x] != w and x not in covered]
            if todo:
                tid = new_id()
                d.put("tasks", id=tid, ws=ws, outlet=outlet, channel=ch, want=w, dishes=json.dumps(todo), stop=stop_id, created=t)
                made.append(tid)
    return made


def gone(ws, outlet):
    """Dishes the kitchen can't make. A dish that sold out by count is not here: its last plates belong to orders already placed."""
    off = {s["item"] for s in stops(ws, outlet) if s["mode"] == "off" and not s["counted"]}
    return {x for x, v in DISHES.items() if x in off or off & set(v["needs"])}


def settle_orders(ws, outlet, stop_id):
    """Flag every waiting order that now contains a dish the kitchen can't make."""
    d, t, out, new = db(), now(), gone(ws, outlet), []
    for o in d.rows("select * from orders where ws=? and outlet=? and state='new'", ws, outlet):
        bad = any(x in out for x, _ in js(o["lines"]))
        if bad and not o["flagged"]:
            d.run("update orders set flagged=?, level=0, stop=?, resolved=null, resolved_at=null, resolved_by=null, was=coalesce(was,?) where id=?", t, stop_id, value(js(o["lines"])), o["id"])
            new.append(o["id"])
        elif not bad and o["flagged"]:
            d.run("update orders set flagged=null, stop=null, was=null where id=?", o["id"])
    return new


# ---------- orders and the plates they use ----------

def take(ws, outlet, lines):
    """Count plates down as they are sold. Raises before changing anything if there aren't enough."""
    d, active, need = db(), stops(ws, outlet), {}
    for dish, n in lines:
        for s in active:
            if s["mode"] == "low" and (s["item"] == dish or s["item"] in DISHES[dish]["needs"]):
                need[s["id"]] = need.get(s["id"], 0) + n
    for s in active:
        if s["id"] in need and s["left_n"] < need[s["id"]]:
            raise Refuse(f"Only {s['left_n']} plate{'s' if s['left_n'] != 1 else ''} of {label(s['item'])} left.")
    for s in active:
        if s["id"] in need:
            left = s["left_n"] - need[s["id"]]
            d.run("update stops set left_n=? where id=?", left, s["id"])
            if not left:
                t = now()
                d.run("update stops set ended=?, ended_by='count' where id=?", t, s["id"])
                d.put("stops", id=new_id(), ws=ws, outlet=outlet, item=s["item"], mode="off", at=t, counted=1)
                log(ws, outlet, None, f"{label(s['item'])} sold out: the last plate was ordered")
    return [[k, n] for k, n in need.items()]


def give_back(ws, outlet, held):
    """A cancelled order returns its plates, but only while the cook's count is still the latest word."""
    d = db()
    for sid, n in held or []:
        s = d.one("select * from stops where id=? and ws=?", sid, ws)
        if s and s["ended"] is None:
            d.run("update stops set left_n=left_n+? where id=?", n, sid)
        elif s and s["ended_by"] == "count":
            off = d.one("select id from stops where ws=? and outlet=? and item=? and counted=1 and ended is null", ws, outlet, s["item"])
            if off:
                d.run("delete from stops where id=?", off["id"])
                d.run("update stops set ended=null, ended_by=null, left_n=? where id=?", n, sid)


def place_order(ws, outlet, channel, code, guest, lines):
    with db().tx():
        m = menu(ws, outlet)
        for x, _ in lines:
            if not m[x]["sell" if channel == "table" else "deliver"]:
                raise Refuse(f"{label(x)} just sold out. Please pick something else.")
        held, track = take(ws, outlet, lines), secrets.token_urlsafe(12)
        db().put("orders", id=new_id(), ws=ws, outlet=outlet, channel=channel, code=code, guest=guest, lines=json.dumps(lines), at=now(), state="new", track=track, held=json.dumps(held))
        settle(ws, outlet, None)
        bump(ws)
    return track


def choices(ws, o):
    """What can replace the first finished dish in this order."""
    out, lines, m = gone(ws, o["outlet"]), js(o["lines"]), menu(ws, o["outlet"])
    bad = next(([x, n] for x, n in lines if x in out), None)
    if not bad:
        return None, []
    fits = [x for x in swaps(ws, o["outlet"], bad[0], o["channel"] != "table") if m[x]["left"] is None or m[x]["left"] >= bad[1]]
    return bad, fits


def change_order(ws, o, how, to, by, who):
    """how: swap one finished dish, drop it and keep the rest, or cancel. Call inside a transaction."""
    if not o["flagged"] or o["resolved"] or o["state"] != "new":
        raise Refuse("That order is already sorted.")
    (bad, _), lines, t = choices(ws, o), js(o["lines"]), now()
    if not bad:
        raise Refuse("That order is already sorted.")
    name, held, state = label(bad[0]), js(o["held"], []), "new"
    if how == "drop" and len(lines) > 1:
        lines = [l for l in lines if l[0] != bad[0]]
        note = f"{name} removed"
    elif how == "swap":
        m = menu(ws, o["outlet"])
        if to not in DISHES or not suits(bad[0], to) or not m[to]["sell" if o["channel"] == "table" else "deliver"]:
            raise Refuse("That dish can't replace this one. Pick another.")
        held += take(ws, o["outlet"], [[to, bad[1]]])
        new = {}
        for x, n in lines:
            k = to if x == bad[0] else x
            new[k] = new.get(k, 0) + n
        lines, note = [[k, n] for k, n in new.items()], f"{name} swapped for {label(to)}"
    elif how in ("cancel", "drop"):
        give_back(ws, o["outlet"], held)
        held, state, note = [], "cancelled", "Cancelled before cooking"
    else:
        raise Refuse("Pick a dish, remove it or cancel.")
    more = state == "new" and any(x in gone(ws, o["outlet"]) for x, _ in lines)
    db().run("update orders set lines=?, held=?, state=?, resolved=?, resolved_at=?, resolved_by=?, flagged=? where id=?", json.dumps(lines), json.dumps(held), state,
             None if more else note, None if more else t, by, o["flagged"] if more else None, o["id"])
    log(ws, o["outlet"], who, f"{o['code']}: {note}" + (f", chosen by {o['guest']}" if not who else ""))
    settle(ws, o["outlet"], None)
    bump(ws)
    return {"kind": "order", "note": note, "more": more}


def asked(ws, outlet, dish, who, source):
    """Someone wanted a dish that's finished. Counted once per person per dish."""
    if dish not in DISHES or menu(ws, outlet)[dish]["sell"]:
        return False
    with db().tx():
        new = db().run("insert or ignore into asks(id,ws,outlet,dish,who,source,at) values(?,?,?,?,?,?,?)", new_id(), ws, outlet, dish, who, source, now()).rowcount
        if new:
            bump(ws)
    return bool(new)


def add_to_draft(ws, outlet, item):
    """One open draft per supplier per outlet. A finished dish orders its main ingredient."""
    if item in DISHES:
        return None
    v = ITEMS[item]
    if v["kind"] != "ingredient":
        return None
    d = db()
    old = d.one("select * from drafts where ws=? and outlet=? and supplier=? and state='open'", ws, outlet, v["supplier"])
    lines = js(old["lines"]) if old else []
    if any(x["item"] == item for x in lines):
        return old["id"]
    lines.append({"item": item, "qty": v["order"], "unit": v["unit"], "cost": v["order"] * v["rate"]})
    total = sum(x["cost"] for x in lines)
    if old:
        d.run("update drafts set lines=?, total=? where id=?", json.dumps(lines), total, old["id"])
        return old["id"]
    did = new_id()
    d.put("drafts", id=did, ws=ws, outlet=outlet, supplier=v["supplier"], lines=json.dumps(lines), total=total, created=now(), state="open")
    return did


def clean_drafts(ws, outlet):
    out = {s["item"] for s in stops(ws, outlet) if s["mode"] == "off"}
    for x in db().rows("select * from drafts where ws=? and outlet=? and state='open'", ws, outlet):
        keep = [l for l in js(x["lines"]) if l["item"] in out]
        if not keep:
            db().run("update drafts set state='dropped' where id=?", x["id"])
        elif len(keep) != len(js(x["lines"])):
            db().run("update drafts set lines=?, total=? where id=?", json.dumps(keep), sum(l["cost"] for l in keep), x["id"])


# ---------- people's taps ----------

def task_done(person, task_id):
    ws = person["ws"]
    with db().tx():
        k = db().one("select * from tasks where id=? and ws=?", task_id, ws)
        if not k:
            raise Refuse("I can't find that task.")
        access.need(person, "task.done", k["outlet"])
        if k["done"] or k["cancelled"]:
            raise Refuse("That one is already closed.")
        t = now()
        db().run("update tasks set done=?, done_by=? where id=?", t, person["id"], task_id)
        for x in js(k["dishes"]):
            db().run("update listings set is_on=?, changed=? where ws=? and outlet=? and channel=? and dish=?", k["want"], t, ws, k["outlet"], k["channel"], x)
        log(ws, k["outlet"], person, f"{CHANNELS[k['channel']]['name']}: {', '.join(label(x) for x in js(k['dishes']))} {'back on' if k['want'] else 'off'}")
        settle(ws, k["outlet"], k["stop"])
        bump(ws)
        return {"kind": "taskdone", "channel": k["channel"], "seconds": int(t - k["created"]), "want": k["want"]}


def order_fix(person, order_id, how, swap_to=None):
    ws = person["ws"]
    with db().tx():
        o = db().one("select * from orders where id=? and ws=?", order_id, ws)
        if not o:
            raise Refuse("I can't find that order.")
        access.need(person, "order.table" if o["channel"] == "table" else "order.delivery", o["outlet"])
        return change_order(ws, o, how, swap_to, person["id"], person)


def guest_fix(track, how, swap_to=None):
    """The customer's own choice, from the private link to their order."""
    with db().tx():
        o = db().one("select * from orders where track=?", track)
        if not o:
            raise Refuse("I can't find that order.")
        return change_order(o["ws"], o, how, swap_to, "guest", None)


def draft_act(person, draft_id, how):
    ws = person["ws"]
    with db().tx():
        x = db().one("select * from drafts where id=? and ws=?", draft_id, ws)
        if not x:
            raise Refuse("I can't find that order.")
        access.need(person, "supplier.approve", x["outlet"])
        if x["state"] != "open":
            raise Refuse("That one is already decided.")
        limit = rules(ws)["spend_limit"]
        if how == "approve" and person["role"] != "owner" and x["total"] > limit:
            log(ws, x["outlet"], person, f"Tried to approve ₹{x['total']:,} (limit ₹{limit:,})", False)
            raise access.Denied("supplier.approve", f"Orders over ₹{limit:,} need the owner.")
        db().run("update drafts set state=?, by=?, at=? where id=?", "approved" if how == "approve" else "dropped", person["id"], now(), draft_id)
        log(ws, x["outlet"], person, f"{'Approved' if how == 'approve' else 'Dropped'} {SUPPLIERS[x['supplier']]['name']} order, ₹{x['total']:,}")
        bump(ws)
        return {"kind": "draft", "state": how}


def draft_text(x):
    lines = "\n".join(f"• {label(l['item'])}: {l['qty']} {l['unit']}" for l in js(x["lines"]))
    return f"Hello {SUPPLIERS[x['supplier']]['contact']}, {NAME} {OUTLETS[x['outlet']]['name']} needs, for tomorrow morning:\n{lines}\nPlease confirm the time."


def ask_kitchen(person, outlet, item):
    access.need(person, "stock.ask", outlet)
    ws = person["ws"]
    if item in AMBIGUOUS:
        raise Ask("Which one?", [{"id": o, "label": label(o)} for o in AMBIGUOUS[item]["options"]], {"do": "ask_kitchen", "outlet": outlet}, "which")
    with db().tx():
        old = db().one("select id from checks where ws=? and outlet=? and item=? and state='open'", ws, outlet, item)
        if not old:
            cid = new_id()
            db().put("checks", id=cid, ws=ws, outlet=outlet, item=item, asked_by=person["id"], at=now(), state="open")
            log(ws, outlet, person, f"Asked the kitchen about {label(item)}")
            bump(ws)
    return {"kind": "asked", "item": item}


def check_answer(person, check_id, finished):
    c = db().one("select * from checks where id=? and ws=?", check_id, person["ws"])
    if not c:
        raise Refuse("I can't find that question.")
    access.need(person, "stock.report", c["outlet"])
    if c["state"] != "open":
        raise Refuse("Already answered.")
    with db().tx():
        db().run("update checks set state=?, by=? where id=?", "finished" if finished else "have", person["id"], check_id)
        bump(person["ws"])
        if finished:
            return report(person, c["outlet"], "finished", c["item"])
        log(person["ws"], c["outlet"], person, f"Said there is still {label(c['item'])}")
    return {"kind": "have", "item": c["item"]}


# ---------- rules the owner sets by talking ----------

def rule_text(c):
    k, v = c["kind"], c.get("value")
    if k == "low_off":
        return f"When {v} plate{'s are' if v != 1 else ' is'} left, take the dish off delivery and keep it for tables."
    if k == "remind_min":
        return f"If a dish is still on Swiggy or Zomato after {v} minute{'s' if v != 1 else ''}, remind the counter."
    if k == "alert_min":
        return f"If a dish is still on Swiggy or Zomato after {v} minute{'s' if v != 1 else ''}, tell the manager."
    if k == "spend_limit":
        return f"Managers can approve supplier orders up to ₹{v:,}. Above that, ask me."
    if k == "swap":
        return f"When {label(c['dish'])} finishes, offer {label(c['to'])} first."
    raise Refuse("I can't set that kind of rule yet.")


RANGES = {"low_off": (0, 20), "remind_min": (1, 30), "alert_min": (1, 60), "spend_limit": (0, 500000)}


def propose_rule(person, change, heard):
    access.need(person, "rules.change")
    k = change.get("kind")
    if k in RANGES:
        v, (lo, hi) = change.get("value"), RANGES[k]
        if not isinstance(v, (int, float)) or not lo <= v <= hi:
            raise Refuse(f"I need a number between {lo} and {hi:,} for that.")
        change = {"kind": k, "value": int(v)}
    elif k == "swap":
        if change.get("dish") not in DISHES or change.get("to") not in DISHES or change["dish"] == change["to"]:
            raise Refuse("Tell me both dishes, like “if mutton biryani finishes, offer chicken biryani”.")
        if not suits(change["dish"], change["to"]):
            raise Refuse(f"{label(change['dish'])} is vegetarian, so I can only offer another vegetarian dish.")
        change = {"kind": k, "dish": change["dish"], "to": change["to"]}
    text, rid = rule_text(change), new_id()
    db().put("rule_drafts", id=rid, ws=person["ws"], by=person["id"], heard=heard, change=json.dumps(change), readback=text, at=now(), state="open")
    return rid, text


def rule_act(person, rule_id, on):
    access.need(person, "rules.change")
    ws = person["ws"]
    with db().tx():
        r = db().one("select * from rule_drafts where id=? and ws=? and state='open'", rule_id, ws)
        if not r:
            raise Refuse("That rule is already decided.")
        db().run("update rule_drafts set state=? where id=?", "on" if on else "dropped", rule_id)
        if on:
            c, cur = js(r["change"]), rules(ws)
            if c["kind"] == "swap":
                cur["swaps"][c["dish"]] = c["to"]
            else:
                cur[c["kind"]] = c["value"]
                if c["kind"] == "remind_min":
                    cur["alert_min"] = max(cur["alert_min"], c["value"] + 1)
                if c["kind"] == "alert_min":
                    cur["remind_min"] = min(cur["remind_min"], max(1, c["value"] - 1))
            db().run("update ws set rules=? where id=?", json.dumps(cur), ws)
            log(ws, None, person, "New rule: " + r["readback"])
            for o in OUTLETS:
                settle(ws, o, None)
        bump(ws)
    return {"kind": "rule", "on": on, "text": r["readback"]}


# ---------- the clock ----------

def tick(ws):
    """Reminders and alerts. Safe to run any number of times."""
    d, t, r = db(), now(), rules(ws)
    late = d.rows("select * from tasks where ws=? and done is null and cancelled is null and want=0 and alerted is null and created<?", ws, t - r["remind_min"] * 60)
    late = [k for k in late if not k["reminded"] or t - k["created"] >= r["alert_min"] * 60]
    due = d.rows("select * from stops where ws=? and ended is null and until is not null and until<? and nudged is null", ws, t)
    waiting = [(o, 2 if t - o["flagged"] >= r["alert_min"] * 60 else 1) for o in
               d.rows("select id,flagged,level from orders where ws=? and flagged is not null and state='new' and flagged<?", ws, t - r["remind_min"] * 60)]
    waiting = [(o, n) for o, n in waiting if n > (o["level"] or 0)]
    if not late and not due and not waiting:
        return
    with d.tx():
        for o, n in waiting:  # 1 = the manager is asked too, 2 = so is the owner
            d.run("update orders set level=? where id=?", n, o["id"])
        for k in late:
            names, app = ", ".join(label(x) for x in js(k["dishes"])), CHANNELS[k["channel"]]["name"]
            if t - k["created"] >= r["alert_min"] * 60:
                d.run("update tasks set alerted=?, reminded=coalesce(reminded,?) where id=?", t, t, k["id"])
                log(ws, k["outlet"], None, f"Told the manager: {names} still on {app}")
            else:
                d.run("update tasks set reminded=? where id=?", t, k["id"])
                log(ws, k["outlet"], None, f"Reminded the counter: {names} still on {app}")
        for s in due:
            d.run("update stops set nudged=? where id=?", t, s["id"])
        bump(ws)


# ---------- numbers ----------

def money(orders):
    """Sales only, from orders that hit a finished dish. Kept means the customer stayed. It is not profit."""
    kept = [o for o in orders if o["was"] is not None and o["state"] != "cancelled" and not o["flagged"]]
    gone_ = [o for o in orders if o["was"] is not None and o["state"] == "cancelled"]
    risk = [o for o in orders if o["flagged"] and o["state"] == "new"]
    now_ = lambda o: value(js(o["lines"]))
    return {"kept": sum(now_(o) for o in kept), "kept_n": len(kept),
            "lost": sum(o["was"] for o in gone_) + sum(max(0, o["was"] - now_(o)) for o in kept), "lost_n": len(gone_),
            "risk": sum(now_(o) for o in risk), "risk_n": len(risk)}


def tonight(ws, outlet, t=None):
    """Counted facts only. Anything not finished is reported as still open, never averaged away."""
    d, t = db(), t or now()
    start = t - 16 * 3600
    st = d.rows("select * from stops where ws=? and outlet=? and at>? and undone=0 and mode='off' order by at desc", ws, outlet, start)
    ks = d.rows("select * from tasks where ws=? and outlet=? and created>? and want=0 and cancelled is null", ws, outlet, start)
    os_ = d.rows("select * from orders where ws=? and outlet=? and at>?", ws, outlet, start)
    asks = d.rows("select dish,at from asks where ws=? and outlet=? and at>?", ws, outlet, start)
    done, ran, seen = [k for k in ks if k["done"]], [], set()
    for s in st:
        if s["item"] in seen:
            continue  # it ran out twice tonight: one line, newest first
        seen.add(s["item"])
        hit = [x for x in DISHES if x == s["item"] or s["item"] in DISHES[x]["needs"]]
        n = {x: sum(1 for a in asks if a["dish"] == x and a["at"] >= s["at"] and (not s["ended"] or a["at"] <= s["ended"])) for x in hit}
        ran.append({"item": label(s["item"]), "at": s["at"], "back": s["ended"], "dishes": [label(x) for x in hit], "asked": sum(n.values()),
                    "asked_for": [{"name": label(x), "n": c} for x, c in sorted(n.items(), key=lambda z: -z[1]) if c], **money([o for o in os_ if o["stop"] == s["id"]])})
    secs = [k["done"] - k["created"] for k in done]
    return {
        "outlet": outlet, **money(os_), "asked": len(asks), "ran_out": ran,
        "finished_now": [label(s["item"]) for s in stops(ws, outlet) if s["mode"] == "off"],
        "off_seconds": int(sum(secs) / len(secs)) if secs else None,
        "still_on_sale": [{"app": CHANNELS[k["channel"]]["name"], "dishes": [label(x) for x in js(k["dishes"])], "since": k["created"]} for k in ks if not k["done"]],
        "orders_open": sum(1 for o in os_ if o["state"] == "new"),
        "bookings": d.one("select count(*) n, coalesce(sum(party),0) p from bookings where ws=? and outlet=? and state='booked' and at>?", ws, outlet, start),
        "supplier_waiting": d.one("select count(*) n from drafts where ws=? and outlet=? and state='open'", ws, outlet)["n"],
    }


def clock(ts):
    t = time.gmtime(ts + 19800)
    return f"{(t.tm_hour % 12) or 12}:{t.tm_min:02d} {'AM' if t.tm_hour < 12 else 'PM'}"


def took(s):
    s = int(s)
    return f"{s} second{'s' if s != 1 else ''}" if s < 90 else f"{s // 60} min {s % 60} sec"


def plural(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"


def slip_text(ws, outlets):
    out = []
    for o in outlets:
        f = tonight(ws, o)
        L = [f"*{OUTLETS[o]['name']}*"]
        if not f["ran_out"]:
            L.append("Nothing ran out tonight.")
        for r in f["ran_out"]:
            L.append(f"{r['item']} ran out at {clock(r['at'])}" + (f", back at {clock(r['back'])}" if r["back"] else "") + (f". {plural(r['asked'], 'request')} after that." if r["asked"] else "."))
        if f["kept_n"] or f["lost"]:
            L.append(f"Sales kept: ₹{f['kept']:,} ({plural(f['kept_n'], 'order')}). Lost: ₹{f['lost']:,}.")
        if f["risk_n"]:
            L.append(f"Still waiting for an answer: {plural(f['risk_n'], 'order')}, ₹{f['risk']:,}.")
        if f["off_seconds"] is not None:
            L.append(f"Off Swiggy and Zomato in {took(f['off_seconds'])} on average.")
        for k in f["still_on_sale"]:
            L.append(f"Still on {k['app']}: {', '.join(k['dishes'])}.")
        if f["bookings"]["n"]:
            L.append(f"New bookings: {f['bookings']['n']} ({plural(f['bookings']['p'], 'guest')}).")
        if f["supplier_waiting"]:
            L.append(f"Supplier orders to approve: {f['supplier_waiting']}.")
        out.append("\n".join(L))
    return "\n\n".join(out)

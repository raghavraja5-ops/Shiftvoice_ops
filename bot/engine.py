"""What happens when someone says a dish is finished. Plain rules, no AI in this file."""
import json
import secrets
import time

from . import access
from .config import AMBIGUOUS, CHANNELS, DISHES, ITEMS, ORDERS, OUTLETS, PEOPLE, RULES, SUPPLIERS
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
            d.put("orders", id=new_id(), ws=ws, outlet=o, channel=ch, code=code, guest=guest, lines=json.dumps(lines), at=t - ago * 60, state=state)
        hello = {"kitchen": "Hold the button and tell me when something finishes. I'll tell everyone else.",
                 "counter": "When a dish finishes, I'll give you one task per app. Tap Done when it's off.",
                 "orders": "I watch open orders. If one can't be cooked, it shows up here with a swap to offer.",
                 "bookings": "I answer guests, book tables and never promise a dish that's finished.",
                 "stores": "When something runs out, I write the supplier order. Nothing goes out until you approve it."}
        for o in OUTLETS:
            for b, text in hello.items():
                post(ws, b, o, text)
    return ws


def rules(ws):
    r = dict(RULES)
    r.update(js(db().one("select rules from ws where id=?", ws)["rules"], {}))
    return r


def thread(bot, outlet, person=None):
    return f"munshi:{person['id']}" if bot == "munshi" else f"{bot}@{outlet}"


def post(ws, bot, outlet, text, card=None, person=None, who="bot", lang="en-IN", rid=None):
    mid = db().put("messages", ws=ws, thread=thread(bot, outlet, person), outlet=outlet, bot=bot, who=who,
                   person=person["id"] if person else None, text=text, card=json.dumps(card) if card else None, lang=lang, at=now(), rid=rid)
    return mid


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
    return [x for x in picks if m[x]["deliver" if delivery else "sell"]][:3]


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
        same = next((s for s in mine if s["mode"] == mode and s["left_n"] == (left if mode == "low" else None)), None)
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
        post(ws, "kitchen", outlet, "", {"kind": "stop", "id": sid})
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
    post(ws, "kitchen", outlet, "", {"kind": "back", "item": item, "dishes": again})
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
                post(ws, "counter", outlet, "", {"kind": "task", "id": tid})
                made.append(tid)
    return made


def settle_orders(ws, outlet, stop_id):
    d, t, m, new = db(), now(), menu(ws, outlet), []
    for o in d.rows("select * from orders where ws=? and outlet=? and state='new'", ws, outlet):
        bad = any(not m[x]["sell"] for x, _ in js(o["lines"]))
        if bad and not o["flagged"]:
            d.run("update orders set flagged=?, level=0, stop=? where id=?", t, stop_id, o["id"])
            post(ws, "orders", outlet, "", {"kind": "order", "id": o["id"]})
            new.append(o["id"])
        elif not bad and o["flagged"]:
            d.run("update orders set flagged=null, stop=null where id=?", o["id"])
    return new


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
    post(ws, "stores", outlet, "", {"kind": "draft", "id": did})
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
        if not o["flagged"] or o["resolved"]:
            raise Refuse("That order is already sorted.")
        m, lines, t = menu(ws, o["outlet"]), js(o["lines"]), now()
        bad = [x for x, _ in lines if not m[x]["sell"]]
        if how == "swap":
            if swap_to not in DISHES or not m[swap_to]["sell"]:
                raise Refuse("That dish isn't available either. Pick another.")
            fixed = {}
            for x, n in lines:
                k = swap_to if bad and x == bad[0] else x
                fixed[k] = fixed.get(k, 0) + n
            lines = [[k, n] for k, n in fixed.items()]
            note = f"{label(bad[0])} swapped for {label(swap_to)}" if bad else "swapped"
            still = any(not m[x]["sell"] for x, _ in lines)
            db().run("update orders set lines=?, resolved=?, resolved_at=?, resolved_by=?, state=? where id=?", json.dumps(lines),
                     None if still else note, None if still else t, person["id"], "new", order_id)
            if not still:
                db().run("update orders set flagged=null where id=?", order_id)
        elif how == "cancel":
            note = "Cancelled before cooking"
            db().run("update orders set state='cancelled', resolved=?, resolved_at=?, resolved_by=? where id=?", note, t, person["id"], order_id)
        else:
            raise Refuse("Pick swap or cancel.")
        log(ws, o["outlet"], person, f"{o['code']}: {note}")
        bump(ws)
        return {"kind": "order", "note": note}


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
    return f"Hello {SUPPLIERS[x['supplier']]['contact']}, Spice Courtyard {OUTLETS[x['outlet']]['name']} needs, for tomorrow morning:\n{lines}\nPlease confirm the time."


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
            post(ws, "kitchen", outlet, "", {"kind": "check", "id": cid})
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
    due = d.rows("select * from stops where ws=? and ended is null and until is not null and until<? and nudged is null", ws, t)
    waiting = [(o, 2 if t - o["flagged"] >= r["alert_min"] * 60 else 1) for o in
               d.rows("select id,flagged,level from orders where ws=? and flagged is not null and resolved is null and state='new' and flagged<?", ws, t - r["remind_min"] * 60)]
    waiting = [(o, n) for o, n in waiting if n > (o["level"] or 0)]
    if not late and not due and not waiting:
        return
    with d.tx():
        for o, n in waiting:  # 1 = the manager sees it too, 2 = so does the owner
            d.run("update orders set level=? where id=?", n, o["id"])
        for k in late:
            names, app = ", ".join(label(x) for x in js(k["dishes"])), CHANNELS[k["channel"]]["name"]
            if t - k["created"] >= r["alert_min"] * 60:
                if d.run("update tasks set alerted=? where id=? and alerted is null", t, k["id"]).rowcount:
                    post(ws, "counter", k["outlet"], f"{app} is still selling {names}. I've told the manager.", {"kind": "late", "id": k["id"]})
                    log(ws, k["outlet"], None, f"Alerted the manager: {names} still on {app}")
            elif not k["reminded"]:
                d.run("update tasks set reminded=? where id=?", t, k["id"])
                post(ws, "counter", k["outlet"], f"{app} is still selling {names}.", {"kind": "late", "id": k["id"]})
        for s in due:
            d.run("update stops set nudged=? where id=?", t, s["id"])
            post(ws, "kitchen", s["outlet"], f"Time's up on {label(s['item'])}. Is it working again?", {"kind": "isback", "id": s["id"]})
        bump(ws)


# ---------- numbers ----------

def tonight(ws, outlet, t=None):
    """Counted facts only. Anything not finished is reported as still open, never averaged away."""
    d, t = db(), t or now()
    start = t - 16 * 3600
    st = d.rows("select * from stops where ws=? and outlet=? and at>? and undone=0 and mode='off'", ws, outlet, start)
    ks = d.rows("select * from tasks where ws=? and outlet=? and created>? and want=0 and cancelled is null", ws, outlet, start)
    done = [k for k in ks if k["done"]]
    os_ = d.rows("select * from orders where ws=? and outlet=? and at>?", ws, outlet, start)
    secs = sorted(k["done"] - k["created"] for k in done)
    slow = max(done, key=lambda k: k["done"] - k["created"], default=None)
    return {
        "outlet": outlet,
        "stopped": [{"item": label(s["item"]), "at": s["at"], "back": s["ended"], "said": s["heard"]} for s in st],
        "finished_now": [label(s["item"]) for s in stops(ws, outlet) if s["mode"] == "off"],
        "low_now": [{"item": label(s["item"]), "left": s["left_n"]} for s in stops(ws, outlet) if s["mode"] == "low"],
        "off_seconds": int(sum(secs) / len(secs)) if secs else None,
        "slowest": {"app": CHANNELS[slow["channel"]]["name"], "seconds": int(slow["done"] - slow["created"]),
                    "dishes": [label(x) for x in js(slow["dishes"])]} if slow else None,
        "still_on_sale": [{"app": CHANNELS[k["channel"]]["name"], "dishes": [label(x) for x in js(k["dishes"])], "since": k["created"]} for k in ks if not k["done"]],
        "orders_saved": sum(1 for o in os_ if o["resolved"] and "swapped" in o["resolved"]),
        "orders_cancelled": sum(1 for o in os_ if o["state"] == "cancelled"),
        "orders_waiting": sum(1 for o in os_ if o["flagged"] and not o["resolved"] and o["state"] == "new"),
        "orders_open": sum(1 for o in os_ if o["state"] == "new"),
        "bookings": d.one("select count(*) n, coalesce(sum(party),0) p from bookings where ws=? and outlet=? and state='booked' and at>?", ws, outlet, start),
        "supplier_waiting": sum(1 for _ in d.rows("select id from drafts where ws=? and outlet=? and state='open'", ws, outlet)),
    }


def clock(ts):
    t = time.gmtime(ts + 19800)
    return f"{(t.tm_hour % 12) or 12}:{t.tm_min:02d} {'AM' if t.tm_hour < 12 else 'PM'}"


def took(s):
    s = int(s)
    return f"{s} second{'s' if s != 1 else ''}" if s < 90 else f"{s // 60} min {s % 60} sec"


def slip_text(ws, outlets):
    out = []
    for o in outlets:
        f = tonight(ws, o)
        L = [f"*{OUTLETS[o]['name']}*"]
        L.append("Nothing finished tonight." if not f["stopped"] else
                 "Finished: " + ", ".join(f"{s['item']} ({clock(s['at'])}{', back ' + clock(s['back']) if s['back'] else ''})" for s in f["stopped"]))
        if f["off_seconds"] is not None:
            L.append(f"Off Swiggy and Zomato in {took(f['off_seconds'])} on average.")
            if f["slowest"]["seconds"] > 60:
                L.append(f"Slowest: {f['slowest']['app']}, {took(f['slowest']['seconds'])}.")
        for k in f["still_on_sale"]:
            L.append(f"Still on {k['app']}: {', '.join(k['dishes'])}.")
        if f["orders_saved"] or f["orders_cancelled"]:
            L.append(f"Orders swapped: {f['orders_saved']}. Cancelled: {f['orders_cancelled']}.")
        if f["orders_waiting"]:
            L.append(f"Orders still waiting for an answer: {f['orders_waiting']}.")
        if f["bookings"]["n"]:
            L.append(f"New bookings: {f['bookings']['n']} ({f['bookings']['p']} guests).")
        if f["supplier_waiting"]:
            L.append(f"Supplier orders waiting for approval: {f['supplier_waiting']}.")
        out.append("\n".join(L))
    return "\n\n".join(out)

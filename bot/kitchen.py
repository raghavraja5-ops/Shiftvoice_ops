"""What's finished in the kitchen and what the supplier brought.

The counting, restock and delivery rules are the ones in ../shiftvoice, used as they are. Here every outlet gets its own
board, the messages carry the restaurant's own name, and each step is checked against the person's role."""
import collections
import contextlib
import datetime as dt
import hashlib
import json
import os
import sqlite3
import sys
import threading
import time

from . import access, engine, pg, store
from .config import LANGS, OUTLETS, OWN_OUTLET, PLACES
from .engine import Refuse
from .store import bump, db

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "shiftvoice")
if ROOT not in sys.path:
    sys.path.append(ROOT)  # its files import each other by plain name
import correction  # noqa: E402
import dictate  # noqa: E402
import loops  # noqa: E402
import sarvam  # noqa: E402
import state  # noqa: E402
import stockin  # noqa: E402

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")
RAW = ("PAN", "MUT", "RICE")
MENU = {"erode": ("MB", "CB", "C65", "GBR", "MC", "MD", "FC") + RAW, "dhaba": ("MB", "CB", "PT", "BC", "DM") + RAW}
# What to order when a dish runs low: suppliers sell what goes into it.
MADE_OF = {"MB": "kg of mutton", "CB": "kg of chicken", "C65": "kg of chicken", "BC": "kg of chicken", "GBR": "kg of mutton", "MC": "kg of fish", "PT": "kg of paneer", "DM": "kg of black dal", "MD": "kg of dosa rice and urad dal", "FC": "litres of milk"}
STATUS = {"86": "out", "low_below_par": "low", "low": "low"}
OPEN = 60  # boards kept open at once

_at, _boards, _open = threading.local(), collections.OrderedDict(), {}
_shared, _english = state.conn, loops._english_draft


def _conn():
    """The board in use on this thread, or the shared one when the original app runs by itself."""
    return getattr(_at, "conn", None) or _shared()


def _order(sup, item, outlet_id, qty):
    if not getattr(_at, "conn", None):
        return _english(sup, item, outlet_id, qty)
    return f"Hi {sup['contact_person']}, please send {qty} {MADE_OF.get(item['item_id']) or item['unit'] + ' of ' + item['name'].lower()} tomorrow morning. {_at.place.name}, {OUTLETS[_at.outlet]}. Please confirm."


state.conn, loops._english_draft = _conn, _order


def folder():
    return store.PATH + "-kitchen"


@contextlib.contextmanager
def board(ws, outlet):
    """Everything inside works on this outlet's board. Never wait for the network in here: the lock is shared."""
    key, place = f"{ws}-{outlet}", engine.place(ws)
    if outlet not in place.outlets:
        raise Refuse("I don't know that outlet.")
    if store.URL:
        with _hosted(ws, outlet, place) as c:
            yield c
        return
    with state._lock:
        path = os.path.join(folder(), key + ".db")
        c = _boards.pop(path, None)
        fresh = not c and not os.path.exists(path)
        if not c:
            os.makedirs(folder(), exist_ok=True)
            c = sqlite3.connect(path, check_same_thread=False)
            c.row_factory = sqlite3.Row
            c.executescript(state.SCHEMA)
        _boards[path] = c
        while len(_boards) > OPEN:
            _boards.popitem(last=False)[1].close()
        was = getattr(_at, "conn", None), getattr(_at, "place", None), getattr(_at, "outlet", None)
        _at.conn, _at.place, _at.outlet = c, place, outlet
        try:
            if fresh or not state.rows("select 1 from meta where key='ready'"):
                _start(c, ws, outlet, place)
            yield c
        except BaseException:
            c.rollback()
            raise
        finally:
            _at.conn, _at.place, _at.outlet = was


@contextlib.contextmanager
def _hosted(ws, outlet, place):
    """The same board on a host that keeps no files: read from the database, and put back if it changed."""
    key, d = f"{ws}-{outlet}", db()
    with state._lock:
        was = getattr(_at, "conn", None), getattr(_at, "place", None), getattr(_at, "outlet", None)
        if key in _open:  # already being worked on further up, and saved there
            _at.conn, _at.place, _at.outlet = _open[key], place, outlet
            try:
                yield _open[key]
            finally:
                _at.conn, _at.place, _at.outlet = was
            return
        c, v = pg.board(d, key, _boards.pop(key, None), _blank)  # out of the kept ones until it's safely back: a failed change leaves with it
        before = c.total_changes if v else -1
        _open[key] = c
        _at.conn, _at.place, _at.outlet = c, place, outlet
        try:
            if not v or not state.rows("select 1 from meta where key='ready'"):
                _start(c, ws, outlet, place)
            yield c
        finally:
            del _open[key]
            _at.conn, _at.place, _at.outlet = was
        c.commit()
        if c.total_changes != before:
            if not pg.save(d, key, ws, c, v):
                raise Refuse("Someone else changed this at the same moment. Try again.")
            v += 1
        _boards[key] = c, v
        while len(_boards) > OPEN:
            _boards.popitem(last=False)[1][0].close()


def _blank():
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(state.SCHEMA)
    return c


def _start(c, ws, outlet, place):
    """The sample board. The first outlet is mid-shift, with a few things low. The other is fully stocked."""
    state.reset_state()
    menu = MENU[db().one("select place from ws where id=?", ws)["place"] or "erode"]
    c.execute(f"delete from menu_stock where item_id not in ({','.join('?' * len(menu))})", menu)
    if outlet != place.outlets[0]:
        c.execute("update menu_stock set physical_count=max(opening_stock,par_level), status='ok'")
        c.execute("update mock_pos_sales set pos_sold=0, pos_expected_remaining=(select physical_count from menu_stock m where m.item_id=mock_pos_sales.item_id)")
        correction.apply_correction({"received_crates": correction.ORDERED, "damaged_crates": 0}, "seed", "")
        c.execute("update delivery_checks set status='settled'")
    c.execute("insert or replace into meta values('ready','1')")
    c.commit()


def forget(ws):
    if store.URL:
        for o in OUTLETS:
            _boards.pop(f"{ws}-{o}", None)
        db().run("delete from boards where ws=?", ws)
        return
    with state._lock:
        for o in OUTLETS:
            path = os.path.join(folder(), f"{ws}-{o}.db")
            if c := _boards.pop(path, None):
                c.close()
            if os.path.exists(path):
                os.remove(path)


# ---------- looking ----------

def _plain(name):
    return (name or "").replace(" (fictional)", "")


def _time(text):
    try:
        return dt.datetime.strptime(text, "%Y-%m-%d %H:%M:%S IST").replace(tzinfo=state.IST).timestamp()
    except (TypeError, ValueError):
        return None


def _named(text, lang, place, outlet):
    for a, b in (("ஸ்பைஸ் கோர்ட்யார்ட்", place.own.get(lang)), ("இந்திராநகர்", OWN_OUTLET[outlet].get(lang)), ("स्पाइस कोर्टयार्ड", place.own.get(lang)), ("इंदिरानगर", OWN_OUTLET[outlet].get(lang))):
        if b:
            text = text.replace(a, b)
    return text


def _items():
    out = []
    for m in state.rows("select m.*, p.pos_expected_remaining expected from menu_stock m left join mock_pos_sales p on p.item_id=m.item_id order by m.rowid"):
        mine = m["updated_by"] not in ("seed", None)
        gap = (m["expected"] or 0) - m["physical_count"] if mine and m["expected"] is not None else 0
        out.append({"id": m["item_id"], "name": m["name"], "unit": m["unit"], "left": m["physical_count"], "low_at": m["par_level"], "status": STATUS.get(m["status"], "ok"),
                    "by": m["updated_by"] if mine else None, "at": _time(m["updated_at"]) if mine else None, "expected": m["expected"] if gap > 0 else None, "gap": round(gap * m["price_inr"]) if gap > 0 else 0})
    return sorted(out, key=lambda x: ("out", "low", "ok").index(x["status"]))


def _delivery(place, outlet):
    correction.ensure_delivery()
    x = correction.current_delivery()
    return {"supplier": _plain(x["supplier_name"]), "what": x["item_name"], "ordered": x["ordered_crates"], "received": x["received_crates"], "damaged": x["damaged_crates"], "missing": x["shortage_crates"],
            "claim": x["variance_inr"], "open": x["status"] == "open" and x["variance_inr"] > 0,
            "messages": [{"lang": LANGS[y["language"]][0], "text": _named(y["draft_text"], y["language"], place, outlet)} for y in x["dispute_drafts"]]}


def look(p, outlet):
    access.need(p, "kitchen.view", outlet)
    with board(p["ws"], outlet):
        orders = {x["item_id"]: {"to": x["contact_person"], "supplier": _plain(x["supplier_name"]), "lang": LANGS[x["language"]][0], "text": x["draft_text"]}
                  for x in state.rows("select d.*, s.name supplier_name, s.contact_person from restock_drafts d join suppliers s on s.supplier_id=d.supplier_id")}
        return {"outlet": outlet, "name": OUTLETS[outlet], "items": [{**x, "order": orders.get(x["id"])} for x in _items()], "delivery": _delivery(_at.place, outlet)}


def brief(ws, outlet):
    """The few facts Home and a call need."""
    with board(ws, outlet) as c:
        x = _delivery(_at.place, outlet)
        return {"outlet": outlet, "out": [y["name"] for y in _items() if y["status"] == "out"], "low": [f"{y['name']}, {y['left']:g} {y['unit']} left" for y in _items() if y["status"] == "low"],
                "supplier": x["supplier"], "ordered": x["ordered"], "received": x["received"], "damaged": x["damaged"], "claim": x["claim"] if x["open"] else 0, "dishes": [r["name"] for r in c.execute("select name from menu_stock order by rowid")]}


def uncounted(ws, outlet, since):
    """What a closing count still has to ask about: the raw stock first, then whatever is finished or low."""
    with board(ws, outlet):
        rows = [x for x in _items() if not x["at"] or x["at"] < since - 60]
    first = [x for k in RAW for x in rows if x["id"] == k]
    return [{"name": x["name"], "unit": x["unit"]} for x in first + [x for x in rows if x["id"] not in RAW and x["status"] != "ok"]]


# ---------- changing ----------

def count(p, outlet, dish, left=None, undo=False, paid=True):
    """How much of something is left. Nothing left means it's finished."""
    access.need(p, "kitchen.count", outlet)
    with board(p["ws"], outlet) as c:
        m = next((x for x in state.rows("select * from menu_stock") if str(dish).lower() in (x["item_id"].lower(), x["name"].lower())), None)
        if not m:
            raise Refuse("That isn't on this kitchen's list.")
        if undo:
            was = state.rows("select value from meta where key=?", ("was:" + m["item_id"],))
            if not was:
                raise Refuse(f"Nobody has changed {m['name']} today.")
            left = float(was[0]["value"])
        if left is None or not 0 <= float(left) <= 999:
            raise Refuse("Say how much is left, from 0 to 999.")
        left = float(left)
        c.execute("insert or replace into meta values(?,?)", ("was:" + m["item_id"], str(m["physical_count"])))
        loops.apply_updates([{"kind": "stock_count", "item_id": m["item_id"], "physical_count": left, "mark_86": left == 0}], p["name"], m["name"], language="en-IN")
        x = next(y for y in _items() if y["id"] == m["item_id"])
    now = "finished" if left == 0 else f"{left:g} {m['unit']} left"
    engine.log(p["ws"], outlet, p, f"{m['name']}: {now}")
    bump(p["ws"])
    if x["status"] != "ok" and paid:
        threading.Thread(target=translate, args=(p["ws"], outlet), daemon=True).start()
    return {**x, "now": now, "was": m["physical_count"]}


def translate(ws, outlet):
    """Order messages go out in the supplier's language. English stays until that's ready."""
    with board(ws, outlet):
        todo = state.rows("select d.draft_id, d.draft_text, s.preferred_language lang from restock_drafts d join suppliers s on s.supplier_id=d.supplier_id where d.language='en-IN' and s.preferred_language!='en-IN'")
    for x in todo:
        try:
            r = loops.translate_restock_text(x["draft_text"], x["lang"])
        except Exception as e:
            print("order", type(e).__name__, flush=True)
            continue
        if r["model"] in ("source-en", "demo-translate"):
            continue
        with board(ws, outlet) as c:
            c.execute("update restock_drafts set draft_text=?, language=? where draft_id=? and draft_text=?", (r["translated_text"], x["lang"], x["draft_id"], x["draft_text"]))
            c.commit()
        bump(ws)


def delivery(p, outlet, received=None, damaged=None):
    access.need(p, "delivery.count", outlet)
    with board(p["ws"], outlet) as c:
        c.execute("update delivery_checks set status='open'")
        try:
            r = correction.apply_correction({"received_crates": received, "damaged_crates": damaged}, p["name"], "")
        except ValueError as e:
            raise Refuse(str(e)[0].upper() + str(e)[1:] + ".")
        x = _delivery(_at.place, outlet)
    engine.log(p["ws"], outlet, p, f"{x['supplier']} delivery: {x['received']} of {x['ordered']} crates came, {x['damaged']} damaged")
    bump(p["ws"])
    return {**x, "was": r["variance_before_inr"]}


def settle(p, outlet):
    access.need(p, "delivery.settle", outlet)
    with board(p["ws"], outlet) as c:
        x = _delivery(_at.place, outlet)
        if not x["open"]:
            raise Refuse("There's nothing to settle.")
        c.execute("update delivery_checks set status='settled'")
        c.commit()
    engine.log(p["ws"], outlet, p, f"{x['supplier']} delivery settled")
    bump(p["ws"])


def sample(outlet):
    """The slip to try with, made out to the restaurant this outlet belongs to."""
    return next((k for k, x in PLACES.items() if outlet in x.outlets), "erode") + ".png"


def slip(p, outlet, data=None, kind="image/png"):
    """Reads a delivery slip and adds what came to the stock. The same slip counts once."""
    access.need(p, "delivery.settle", outlet)
    if not data:
        with open(os.path.join(SAMPLES, sample(outlet)), "rb") as f:
            data = f.read()
    mark = "slip:" + hashlib.sha256(data).hexdigest()[:24]
    with board(p["ws"], outlet):
        if state.rows("select 1 from meta where key=?", (mark,)):
            raise Refuse("This bill has already been added.")
    try:
        got = sarvam.document_extract(data, filename="slip." + kind.split("/")[-1], content_type=kind)["result"]
    except Exception as e:
        print("slip", type(e).__name__, flush=True)
        raise Refuse("Couldn't read that bill. Try a sharper photo, taken straight on.")
    items = stockin._normalize_extracted(got)
    with board(p["ws"], outlet) as c:
        if state.rows("select 1 from meta where key=?", (mark,)):
            raise Refuse("This bill has already been added.")
        have, add, skipped = {x["item_id"]: x["physical_count"] for x in state.rows("select * from menu_stock")}, {}, []
        for x in items:
            i = stockin._match_item(x["name"])
            if i and 0 < x["quantity"] <= 999:
                add[i] = add.get(i, 0) + x["quantity"]
            else:
                skipped.append(x["name"][:60])
        if not add:
            raise Refuse("None of the items on that bill are in this kitchen's stock.")
        done = stockin.reconcile([{"item_id": i, "quantity": have[i] + n} for i, n in add.items()], source=p["name"])
        c.executemany("delete from restock_drafts where item_id=?", [(x["item_id"],) for x in done if x["status"] == "ok"])
        c.execute("insert into meta values(?,?)", (mark, state.now_ist()))
        c.commit()
    engine.log(p["ws"], outlet, p, "Purchase bill added: " + ", ".join(f"{x['name']} {add[x['item_id']]:g} {x['unit']}" for x in done))
    bump(p["ws"])
    return {"supplier": str(got.get("supplier_name") or "")[:60], "added": [{"name": x["name"], "unit": x["unit"], "came": add[x["item_id"]], "now": x["physical_count"]} for x in done], "skipped": skipped}


# ---------- handover ----------

AUDIO = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/wav": "wav", "audio/mpeg": "mp3"}


def notes(p, outlet):
    access.need(p, "handover.write", outlet)
    with board(p["ws"], outlet):
        got = state.rows("select value from meta where key='handover'")
    return json.loads(got[0]["value"]) if got else []


def handover(p, outlet, audio=None, kind="audio/webm"):
    """A spoken note becomes a few short lines for the next shift. With no recording it's the sample note, which costs nothing."""
    access.need(p, "handover.write", outlet)
    names = [x["name"] for x in store.db().rows("select name from people where ws=? and active=1", p["ws"])]
    was = getattr(_at, "conn", None)
    _at.conn = c = sqlite3.connect(":memory:", check_same_thread=False)  # it's kept on the outlet's board below, once the network is done
    c.row_factory = sqlite3.Row
    c.executescript(state.SCHEMA)
    try:
        r = dictate.live_handover(audio=audio, filename="note." + AUDIO[kind], content_type=kind, names=names) if audio else dictate.sandbox_replay()
    except ValueError:
        raise Refuse("I didn't hear anything. Try again, a little closer to the phone.")
    except Exception as e:
        print("handover", type(e).__name__, flush=True)
        raise Refuse("Couldn't write that down. Try again.")
    finally:
        _at.conn = was
        c.close()
    x = {"id": store.new_id(), "by": p["name"], "at": time.time(), "said": r["transcript"][:1500], "sample": not audio,
         "lines": [n["detail"][:300] if n["item"] == "Handover" else f"{n['item']}: {n['detail'][0].lower()}{n['detail'][1:]}"[:300] for n in r["notes"][:6]]}
    with board(p["ws"], outlet) as c:
        c.execute("insert or replace into meta values('handover',?)", (json.dumps(([x] + notes(p, outlet))[:20], ensure_ascii=False),))
        c.commit()
    engine.log(p["ws"], outlet, p, "Left a handover note")
    bump(p["ws"])
    return x

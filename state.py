"""ShiftVoice OS — shared state engine (SQLite) + dummy POS feed.

Brand: Spice Courtyard — Indiranagar & Koramangala (fictional). Dummy POS data only.
Tables follow the locked spec: outlets, tables, reservations, waitlist, menu_stock,
mock_pos_sales, variance_alerts, restock_drafts, call_telemetry (+ pos_feed, ops_events).
"""
import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
SEED_PATH = os.path.join(HERE, "seed-data.json")
DB_PATH = os.environ.get("SHIFTVOICE_DB", os.path.join(HERE, "data", "shiftvoice.db"))
IST = timezone(timedelta(hours=5, minutes=30))

_lock = threading.RLock()
_conn = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS outlets (
  outlet_id TEXT PRIMARY KEY, name TEXT, neighborhood TEXT, manager_name TEXT,
  manager_language TEXT, group_zone TEXT, avg_spend_per_head_inr INTEGER);
CREATE TABLE IF NOT EXISTS tables (
  table_id TEXT PRIMARY KEY, outlet_id TEXT, zone TEXT, capacity INTEGER);
CREATE TABLE IF NOT EXISTS table_slots (
  table_id TEXT, slot TEXT, status TEXT, updated_by TEXT, updated_at TEXT,
  PRIMARY KEY (table_id, slot));
CREATE TABLE IF NOT EXISTS reservations (
  booking_id TEXT PRIMARY KEY, outlet_id TEXT, table_id TEXT, slot TEXT, pax INTEGER,
  guest_name TEXT, status TEXT, language TEXT, rescued_value_inr INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS waitlist (
  waitlist_id TEXT PRIMARY KEY, name TEXT, phone_fictional TEXT, party_size INTEGER,
  outlet_id TEXT, zone_pref TEXT, requested_slot TEXT, language TEXT, status TEXT, joined_at TEXT);
CREATE TABLE IF NOT EXISTS menu_stock (
  item_id TEXT PRIMARY KEY, name TEXT, cuisine TEXT, unit TEXT, opening_stock REAL,
  par_level REAL, physical_count REAL, price_inr REAL, margin_tier TEXT, status TEXT,
  supplier_id TEXT, updated_by TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS mock_pos_sales (
  outlet_id TEXT, item_id TEXT, pos_sold REAL, pos_expected_remaining REAL, as_of TEXT,
  PRIMARY KEY (outlet_id, item_id));
CREATE TABLE IF NOT EXISTS pos_feed (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, outlet_id TEXT, item_id TEXT, qty REAL,
  kind TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS variance_alerts (
  alert_id INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT, outlet_id TEXT,
  pos_expected_remaining REAL, physical_count REAL, variance_units REAL,
  variance_value_inr REAL, badge TEXT, counted_in_saved INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS restock_drafts (
  draft_id TEXT PRIMARY KEY, outlet_id TEXT, item_id TEXT, supplier_id TEXT, language TEXT,
  channel TEXT, quantity REAL, draft_text TEXT, status TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS suppliers (
  supplier_id TEXT PRIMARY KEY, name TEXT, contact_person TEXT, preferred_language TEXT,
  channel TEXT, supplies_items TEXT);
CREATE TABLE IF NOT EXISTS call_telemetry (
  id INTEGER PRIMARY KEY AUTOINCREMENT, loop TEXT, source TEXT, language TEXT,
  stt_ms INTEGER, llm_ms INTEGER, tts_ms INTEGER, total_ms INTEGER,
  audio_seconds REAL, tts_chars INTEGER, prompt_tokens INTEGER, completion_tokens INTEGER,
  cost_inr REAL, guardrail_violations INTEGER DEFAULT 0, detail TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS ops_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, loop TEXT, source TEXT, transcript TEXT,
  summary TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS freshcrate_checks (
  check_id TEXT PRIMARY KEY, outlet_id TEXT, supplier_id TEXT, supplier_name TEXT,
  ordered INTEGER, received INTEGER, damaged INTEGER, missing INTEGER,
  missing_crate_inr INTEGER, damaged_crate_inr INTEGER, variance_inr INTEGER,
  status TEXT, updated_by TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS dispute_drafts (
  draft_id TEXT PRIMARY KEY, check_id TEXT, outlet_id TEXT, supplier_id TEXT,
  language TEXT, channel TEXT, draft_text TEXT, status TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS telegram_chats (
  chat_id TEXT PRIMARY KEY, title TEXT, username TEXT, status TEXT,
  first_seen TEXT, updated_at TEXT);
"""


def now_ist():
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def load_seed():
    with open(SEED_PATH, encoding="utf-8") as f:
        return json.load(f)


def conn():
    global _conn
    if _conn is None:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
    return _conn


def rows(sql, args=()):
    with _lock:
        return [dict(r) for r in conn().execute(sql, args).fetchall()]


def reset_state():
    """Reload the dummy seed into the shared state DB (demo reset)."""
    seed = load_seed()
    with _lock:
        c = conn()
        for t in ["meta", "outlets", "tables", "table_slots", "reservations", "waitlist",
                  "menu_stock", "mock_pos_sales", "pos_feed", "variance_alerts",
                  "restock_drafts", "suppliers", "call_telemetry", "ops_events",
                  "freshcrate_checks", "dispute_drafts"]:
            c.execute(f"DELETE FROM {t}")
        c.execute("INSERT INTO meta VALUES ('seed', ?)", (json.dumps(seed["meta"]),))
        c.execute("INSERT INTO meta VALUES ('pos_note', ?)", (seed["mock_pos_sales"]["note"],))
        for o in seed["outlets"]:
            c.execute("INSERT INTO outlets VALUES (?,?,?,?,?,?,?)", (
                o["outlet_id"], o["name"], o["neighborhood"], o["manager"]["name"],
                o["manager"]["preferred_language"], o["group_zone"], o["avg_spend_per_head_inr"]))
        for t in seed["tables"]:
            c.execute("INSERT INTO tables VALUES (?,?,?,?)", (t["table_id"], t["outlet_id"], t["zone"], t["capacity"]))
            for slot, st in t["slots"].items():
                c.execute("INSERT INTO table_slots VALUES (?,?,?,?,?)", (t["table_id"], slot, st, "seed", now_ist()))
        for w in seed["waitlist"]:
            c.execute("INSERT INTO waitlist VALUES (?,?,?,?,?,?,?,?,?,?)", (
                w["waitlist_id"], w["name"], w["phone_fictional"], w["party_size"], w["outlet_id"],
                w["zone_pref"], w["requested_slot"], w["language"], w["status"], w["joined_at"]))
        for m in seed["menu_stock"]:
            c.execute("INSERT INTO menu_stock VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                m["item_id"], m["name"], m["cuisine"], m["unit"], m["opening_stock"], m["par_level"],
                m["physical_count_before"], m["price_inr"], m["margin_tier"], m["status_before"],
                m["supplier_id"], "seed", now_ist()))
        pos = seed["mock_pos_sales"]
        for l in pos["lines"]:
            c.execute("INSERT INTO mock_pos_sales VALUES (?,?,?,?,?)", (
                pos["outlet_id"], l["item_id"], l["pos_sold"], l["pos_expected_remaining"], pos["as_of"]))
        for s in seed["suppliers"]:
            c.execute("INSERT INTO suppliers VALUES (?,?,?,?,?,?)", (
                s["supplier_id"], s["name"], s["contact_person"], s["preferred_language"],
                s["channel"], json.dumps(s["supplies_items"])))
        for r in seed.get("reservations", []):
            pass
        fc = seed.get("freshcrate_morning_check") or {}
        if fc:
            c.execute("""INSERT INTO freshcrate_checks (check_id, outlet_id, supplier_id, supplier_name,
                         ordered, received, damaged, missing, missing_crate_inr, damaged_crate_inr,
                         variance_inr, status, updated_by, updated_at)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                fc["check_id"], fc["outlet_id"], fc["supplier_id"], fc["supplier_name"],
                fc["ordered"], fc["received"], fc["damaged"], fc["missing"],
                fc["missing_crate_inr"], fc["damaged_crate_inr"], fc["variance_inr"],
                fc["status"], "seed", now_ist()))
            for lang, text in freshcrate_drafts(fc["damaged"], fc["variance_inr"]).items():
                c.execute("""INSERT INTO dispute_drafts (draft_id, check_id, outlet_id, supplier_id,
                             language, channel, draft_text, status, created_at)
                             VALUES (?,?,?,?,?,?,?,?,?)""", (
                    f"FC-{lang}", fc["check_id"], fc["outlet_id"], fc["supplier_id"],
                    lang, fc.get("channel") or "whatsapp", text,
                    "draft_pending_manager_send", now_ist()))
            badge = (f"FreshCrate morning check: {fc['ordered']} ordered / {fc['received']} received / "
                     f"{fc['damaged']} damaged -> variance ₹{fc['variance_inr']:,}")
            c.execute("""INSERT INTO variance_alerts (item_id, outlet_id, pos_expected_remaining, physical_count,
                         variance_units, variance_value_inr, badge, counted_in_saved, created_at)
                         VALUES (?,?,?,?,?,?,?,?,?)""",
                      ("FRESHCRATE", fc["outlet_id"], fc["ordered"], fc["received"] - fc["damaged"],
                       fc["missing"] + fc["damaged"], fc["variance_inr"], badge, 1, now_ist()))
        c.commit()
    pos_feed_tick(initial=True)
    return snapshot()


def freshcrate_variance(ordered, received, damaged, missing_crate_inr=560, damaged_crate_inr=500):
    missing = max(int(ordered) - int(received), 0)
    return missing * int(missing_crate_inr) + int(damaged) * int(damaged_crate_inr)


def freshcrate_drafts(damaged, variance_inr):
    damaged = int(damaged)
    variance_inr = int(variance_inr)
    return {
        "ta-IN": (f"மீனா, இன்று காலை ஸ்பைஸ் கோர்ட்யார்ட் இந்திராநகர் கிச்சன் செக்: "
                  f"FreshCrate 30 கிரேட் ஆர்டர், 20 வந்தது, {damaged} damaged. "
                  f"Variance ₹{variance_inr:,}. தயவுசெய்து சரிபார்த்து confirm பண்ணுங்க."),
        "hi-IN": (f"मीना जी, आज सुबह स्पाइस कोर्टयार्ड इंदिरानगर किचन चेक: "
                  f"FreshCrate 30 क्रेट ऑर्डर, 20 आए, {damaged} damaged. "
                  f"Variance ₹{variance_inr:,}. कृपया जाँच कर कन्फर्म करें।"),
    }


def freshcrate_snapshot():
    checks = rows("SELECT * FROM freshcrate_checks")
    drafts = rows("SELECT * FROM dispute_drafts ORDER BY language")
    return {"check": checks[0] if checks else None, "dispute_drafts": drafts}


def telegram_chat_allowed(chat_id):
    env_ids = {x.strip() for x in (os.environ.get("TELEGRAM_ALLOWED_CHAT_IDS") or "").split(",") if x.strip()}
    cid = str(chat_id)
    if cid in env_ids:
        return True
    found = rows("SELECT status FROM telegram_chats WHERE chat_id=?", (cid,))
    return bool(found and found[0]["status"] == "approved")


def record_pending_chat(chat_id, title=None, username=None):
    cid = str(chat_id)
    with _lock:
        c = conn()
        existing = rows("SELECT * FROM telegram_chats WHERE chat_id=?", (cid,))
        if existing:
            if existing[0]["status"] != "approved":
                c.execute("UPDATE telegram_chats SET title=?, username=?, status=?, updated_at=? WHERE chat_id=?",
                          (title or existing[0]["title"], username or existing[0]["username"],
                           existing[0]["status"] if existing[0]["status"] == "rejected" else "pending",
                           now_ist(), cid))
        else:
            c.execute("INSERT INTO telegram_chats VALUES (?,?,?,?,?,?)",
                      (cid, title, username, "pending", now_ist(), now_ist()))
        c.commit()
    return rows("SELECT * FROM telegram_chats WHERE chat_id=?", (cid,))[0]


def set_chat_status(chat_id, status):
    cid = str(chat_id)
    with _lock:
        c = conn()
        existing = rows("SELECT * FROM telegram_chats WHERE chat_id=?", (cid,))
        if existing:
            c.execute("UPDATE telegram_chats SET status=?, updated_at=? WHERE chat_id=?",
                      (status, now_ist(), cid))
        else:
            c.execute("INSERT INTO telegram_chats VALUES (?,?,?,?,?,?)",
                      (cid, None, None, status, now_ist(), now_ist()))
        c.commit()
    found = rows("SELECT * FROM telegram_chats WHERE chat_id=?", (cid,))
    return found[0] if found else None


def list_telegram_chats(status=None):
    if status:
        return rows("SELECT * FROM telegram_chats WHERE status=? ORDER BY updated_at DESC", (status,))
    return rows("SELECT * FROM telegram_chats ORDER BY updated_at DESC")


def pos_feed_tick(initial=False):
    """Dummy POS feed: emits the simulated dinner-rush POS lines as feed events.

    The dummy POS is a fixed simulated snapshot (as_of 18:30), so each tick re-publishes
    the current POS view as 'heartbeat' events. Loop 1 reconciles physical counts against
    mock_pos_sales.pos_expected_remaining.
    """
    with _lock:
        c = conn()
        lines = rows("SELECT * FROM mock_pos_sales")
        at = now_ist()
        for l in lines:
            c.execute("INSERT INTO pos_feed (outlet_id, item_id, qty, kind, at) VALUES (?,?,?,?,?)",
                      (l["outlet_id"], l["item_id"], l["pos_sold"], "snapshot" if initial else "heartbeat", at))
        # keep the feed bounded
        c.execute("DELETE FROM pos_feed WHERE seq < (SELECT COALESCE(MAX(seq),0) - 500 FROM pos_feed)")
        c.commit()


def start_pos_feed(interval_s=20):
    def run():
        while True:
            time.sleep(interval_s)
            try:
                pos_feed_tick()
            except Exception:
                pass
    t = threading.Thread(target=run, daemon=True, name="pos-feed")
    t.start()


def log_event(loop, source, transcript, summary):
    with _lock:
        c = conn()
        c.execute("INSERT INTO ops_events (loop, source, transcript, summary, created_at) VALUES (?,?,?,?,?)",
                  (loop, source, transcript, json.dumps(summary, ensure_ascii=False), now_ist()))
        c.commit()


def log_telemetry(rec):
    with _lock:
        c = conn()
        c.execute("""INSERT INTO call_telemetry (loop, source, language, stt_ms, llm_ms, tts_ms, total_ms,
            audio_seconds, tts_chars, prompt_tokens, completion_tokens, cost_inr, guardrail_violations, detail, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            rec.get("loop"), rec.get("source"), rec.get("language"), rec.get("stt_ms"), rec.get("llm_ms"),
            rec.get("tts_ms"), rec.get("total_ms"), rec.get("audio_seconds"), rec.get("tts_chars"),
            rec.get("prompt_tokens"), rec.get("completion_tokens"), rec.get("cost_inr"),
            rec.get("guardrail_violations", 0), json.dumps(rec.get("detail", {}), ensure_ascii=False), now_ist()))
        c.commit()


def _pct(vals, p):
    if not vals:
        return None
    vals = sorted(vals)
    k = max(0, min(len(vals) - 1, int(round((p / 100) * (len(vals) - 1)))))
    return vals[k]


def metrics():
    tel = rows("SELECT * FROM call_telemetry ORDER BY id")
    lat = [t["total_ms"] for t in tel if t["total_ms"] is not None]
    l1 = [t["total_ms"] for t in tel if t["loop"] == "loop1" and t["total_ms"] is not None]
    cost = sum(t["cost_inr"] or 0 for t in tel)
    alerts = rows("SELECT * FROM variance_alerts WHERE counted_in_saved = 1")
    variance_saved = sum(a["variance_value_inr"] or 0 for a in alerts)
    rescued = sum(r["rescued_value_inr"] or 0 for r in rows("SELECT rescued_value_inr FROM reservations WHERE status='confirmed'"))
    violations = sum(t["guardrail_violations"] or 0 for t in tel)
    return {
        "procrastination_tax_saved_inr": round(variance_saved + rescued),
        "variance_caught_inr": round(variance_saved),
        "rescued_bookings_inr": round(rescued),
        "sarvam_voice_cost_inr": round(cost, 4),
        "sarvam_calls": len(tel),
        "p50_latency_ms": _pct(lat, 50),
        "p95_latency_ms": _pct(lat, 95),
        "loop1_p50_latency_ms": _pct(l1, 50),
        "guardrail_violations": violations,
    }


def snapshot():
    seed_meta = json.loads(rows("SELECT value FROM meta WHERE key='seed'")[0]["value"])
    outlets = rows("SELECT * FROM outlets")
    tables = rows("SELECT * FROM tables ORDER BY table_id")
    slots = rows("SELECT * FROM table_slots")
    by_table = {}
    for s in slots:
        by_table.setdefault(s["table_id"], {})[s["slot"]] = s["status"]
    for t in tables:
        t["slots"] = by_table.get(t["table_id"], {})
    stock = rows("""SELECT m.*, p.pos_sold, p.pos_expected_remaining, p.outlet_id AS pos_outlet, s.name AS supplier_name,
                    s.preferred_language AS supplier_language
                    FROM menu_stock m LEFT JOIN mock_pos_sales p ON p.item_id = m.item_id
                    LEFT JOIN suppliers s ON s.supplier_id = m.supplier_id ORDER BY m.rowid""")
    feed = rows("SELECT * FROM pos_feed ORDER BY seq DESC LIMIT 1")
    feed_count = rows("SELECT COUNT(*) AS n FROM pos_feed")[0]["n"]
    return {
        "meta": seed_meta,
        "outlets": outlets,
        "tables": tables,
        "menu_stock": stock,
        "pos_feed": {"last_event": feed[0] if feed else None, "events": feed_count,
                     "note": rows("SELECT value FROM meta WHERE key='pos_note'")[0]["value"]},
        "variance_alerts": rows("SELECT * FROM variance_alerts ORDER BY alert_id"),
        "restock_drafts": rows("SELECT d.*, s.name AS supplier_name, s.contact_person FROM restock_drafts d LEFT JOIN suppliers s ON s.supplier_id=d.supplier_id ORDER BY d.created_at"),
        "reservations": rows("SELECT * FROM reservations"),
        "waitlist": rows("SELECT * FROM waitlist"),
        "events": rows("SELECT * FROM ops_events ORDER BY id DESC LIMIT 12"),
        "telemetry": rows("SELECT id, loop, source, language, stt_ms, llm_ms, tts_ms, total_ms, cost_inr, created_at FROM call_telemetry ORDER BY id DESC LIMIT 12"),
        "freshcrate": freshcrate_snapshot(),
        "telegram_chats": list_telegram_chats(),
        "metrics": metrics(),
    }


def init():
    conn()
    if not rows("SELECT 1 FROM outlets LIMIT 1"):
        reset_state()

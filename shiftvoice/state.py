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
ROOT = os.path.dirname(HERE)
SEED_CANDIDATES = [
    os.environ.get("SHIFTVOICE_SEED"),
    os.path.join(ROOT, "seed-data.json"),
    os.path.join(HERE, "seed-data.json"),
    os.path.join(ROOT, "docs", "seed-data.json"),
]
IST = timezone(timedelta(hours=5, minutes=30))

TABLES = [
    "meta", "outlets", "tables", "table_slots", "reservations", "waitlist",
    "menu_stock", "mock_pos_sales", "pos_feed", "variance_alerts",
    "restock_drafts", "suppliers", "call_telemetry", "ops_events",
    "delivery_checks", "delivery_audit",
    "loop2_sessions", "policy_audit", "escalations", "waitlist_drafts", "causality_events",
    "telegram_approved_chats", "telegram_pending_chats", "telegram_revoked_chats",
]

# Demo reset reloads the kitchen board and leaves Telegram chat approvals in place.
RESET_TABLES = [t for t in TABLES if not t.startswith("telegram_")]

_lock = threading.RLock()
_conn = None
_db_path = None
_last_pos_tick = 0.0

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
  cost_inr REAL, guardrail_violations INTEGER DEFAULT 0, detail TEXT, created_at TEXT, ttfa_ms INTEGER);
CREATE TABLE IF NOT EXISTS ops_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, loop TEXT, source TEXT, transcript TEXT,
  summary TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS delivery_checks (
  delivery_id TEXT PRIMARY KEY, outlet_id TEXT, supplier_name TEXT, item_name TEXT,
  ordered_crates INTEGER, received_crates INTEGER, damaged_crates INTEGER, shortage_crates INTEGER,
  shortage_rate_inr INTEGER, damage_rate_inr INTEGER, shortage_value_inr INTEGER,
  damaged_value_inr INTEGER, variance_inr INTEGER, status TEXT,
  dispute_ta TEXT, dispute_hi TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS delivery_audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, delivery_id TEXT, source TEXT, transcript TEXT,
  entry TEXT, variance_before_inr INTEGER, variance_after_inr INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS loop2_sessions (
  session_id TEXT PRIMARY KEY, language TEXT, off_policy_counters INTEGER,
  context TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS policy_audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, kind TEXT, detail TEXT,
  policy_block INTEGER DEFAULT 0, guardrail_violation INTEGER DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS escalations (
  escalation_id TEXT PRIMARY KEY, session_id TEXT, reason TEXT, brief TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS waitlist_drafts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, waitlist_id TEXT, language TEXT, draft_text TEXT,
  status TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS causality_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, actor TEXT, text TEXT, badge TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS telegram_approved_chats (
  chat_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, source TEXT, approved_at TEXT);
CREATE TABLE IF NOT EXISTS telegram_pending_chats (
  chat_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, requested_at TEXT, last_seen_at TEXT);
CREATE TABLE IF NOT EXISTS telegram_revoked_chats (
  chat_id INTEGER PRIMARY KEY, revoked_at TEXT);
CREATE TABLE IF NOT EXISTS quota_hits (
  id INTEGER PRIMARY KEY AUTOINCREMENT, bucket TEXT, hit_at REAL);
"""


def now_ist():
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def seed_path():
    for path in SEED_CANDIDATES:
        if path and os.path.isfile(path):
            return path
    raise FileNotFoundError("seed-data.json not found")


def load_seed():
    with open(seed_path(), encoding="utf-8") as f:
        return json.load(f)


def _writable_dir(path):
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".write_probe")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.unlink(probe)
        return True
    except OSError:
        return False


def db_path():
    global _db_path
    if _db_path:
        return _db_path
    env = os.environ.get("SHIFTVOICE_DB")
    if env:
        parent = os.path.dirname(os.path.abspath(env)) or "."
        os.makedirs(parent, exist_ok=True)
        _db_path = env
        return _db_path
    local = os.path.join(ROOT, "data")
    if _writable_dir(local):
        _db_path = os.path.join(local, "shiftvoice.db")
        return _db_path
    tmp = os.path.join("/tmp", "shiftvoice")
    os.makedirs(tmp, exist_ok=True)
    _db_path = os.path.join(tmp, "shiftvoice.db")
    return _db_path


def conn():
    global _conn
    if _conn is None:
        path = db_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _conn = sqlite3.connect(path, check_same_thread=False)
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
        for t in RESET_TABLES:
            c.execute(f"DELETE FROM {t}")
        c.execute("INSERT INTO meta VALUES ('seed', ?)", (json.dumps(seed["meta"]),))
        c.execute("INSERT INTO meta VALUES ('pos_note', ?)", (seed["mock_pos_sales"]["note"],))
        c.execute("INSERT INTO meta VALUES ('persist_version', ?)", ("0",))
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
        c.commit()
    pos_feed_tick(initial=True)
    import correction
    correction.seed_delivery()
    return snapshot()


def pos_feed_tick(initial=False):
    """Dummy POS feed: emits the simulated dinner-rush POS lines as feed events.

    The dummy POS is a fixed simulated snapshot (as_of 18:30), so each tick re-publishes
    the current POS view as 'heartbeat' events. Loop 1 reconciles physical counts against
    mock_pos_sales.pos_expected_remaining.
    """
    global _last_pos_tick
    with _lock:
        c = conn()
        lines = rows("SELECT * FROM mock_pos_sales")
        at = now_ist()
        for l in lines:
            c.execute("INSERT INTO pos_feed (outlet_id, item_id, qty, kind, at) VALUES (?,?,?,?,?)",
                      (l["outlet_id"], l["item_id"], l["pos_sold"], "snapshot" if initial else "heartbeat", at))
        c.execute("DELETE FROM pos_feed WHERE seq < (SELECT COALESCE(MAX(seq),0) - 500 FROM pos_feed)")
        c.commit()
        _last_pos_tick = time.time()


def maybe_pos_tick(interval_s=20):
    if time.time() - _last_pos_tick >= interval_s:
        try:
            pos_feed_tick()
        except Exception:
            pass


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


def log_causality(actor, text, detail=None, badge=None):
    with _lock:
        c = conn()
        c.execute(
            "INSERT INTO causality_events (at, actor, text, badge, detail) VALUES (?,?,?,?,?)",
            (now_ist(), actor, text, badge, json.dumps(detail or {}, ensure_ascii=False)),
        )
        c.commit()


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
            audio_seconds, tts_chars, prompt_tokens, completion_tokens, cost_inr, guardrail_violations, detail, created_at, ttfa_ms)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            rec.get("loop"), rec.get("source"), rec.get("language"), rec.get("stt_ms"), rec.get("llm_ms"),
            rec.get("tts_ms"), rec.get("total_ms"), rec.get("audio_seconds"), rec.get("tts_chars"),
            rec.get("prompt_tokens"), rec.get("completion_tokens"), rec.get("cost_inr"),
            rec.get("guardrail_violations", 0), json.dumps(rec.get("detail", {}), ensure_ascii=False), now_ist(),
            rec.get("ttfa_ms")))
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
    ttfa = [t["ttfa_ms"] for t in tel if t.get("ttfa_ms") is not None]
    l1 = [t["total_ms"] for t in tel if t["loop"] == "loop1" and t["total_ms"] is not None]
    cost = sum(t["cost_inr"] or 0 for t in tel)
    alerts = rows("SELECT * FROM variance_alerts WHERE counted_in_saved = 1")
    variance_saved = sum(a["variance_value_inr"] or 0 for a in alerts)
    rescued = sum(r["rescued_value_inr"] or 0 for r in rows("SELECT rescued_value_inr FROM reservations WHERE status='confirmed'"))
    delivery_rows = rows("SELECT variance_inr FROM delivery_checks WHERE status='open'")
    delivery_variance = sum(r["variance_inr"] or 0 for r in delivery_rows)
    violations = sum(t["guardrail_violations"] or 0 for t in tel)
    audit_violations = rows("SELECT COALESCE(SUM(guardrail_violation), 0) AS n FROM policy_audit")
    violations += int(audit_violations[0]["n"] or 0) if audit_violations else 0
    blocks = rows("SELECT COUNT(*) AS n FROM policy_audit WHERE policy_block = 1")
    return {
        "procrastination_tax_saved_inr": round(variance_saved + rescued + delivery_variance),
        "variance_caught_inr": round(variance_saved),
        "delivery_variance_inr": round(delivery_variance),
        "rescued_bookings_inr": round(rescued),
        "sarvam_voice_cost_inr": round(cost, 4),
        "sarvam_calls": len(tel),
        "p50_latency_ms": _pct(lat, 50),
        "p95_latency_ms": _pct(lat, 95),
        "ttfa_ms": _pct(ttfa, 50),
        "ttfa_p50_ms": _pct(ttfa, 50),
        "sarvam_cost_per_shift_inr": round(cost, 4),
        "loop1_p50_latency_ms": _pct(l1, 50),
        "guardrail_violations": violations,
        "policy_blocks_caught": int(blocks[0]["n"] or 0) if blocks else 0,
    }


def snapshot():
    maybe_pos_tick()
    import correction
    correction.ensure_delivery()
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
                    LEFT JOIN suppliers s ON s.supplier_id = m.supplier_id ORDER BY m.item_id""")
    # Keep the Day 1 board order (hero dishes first) rather than alphabetical item_id.
    order = ["MB", "PT", "CB", "BC", "C65", "GBR", "MC", "DM", "MD", "FC"]
    rank = {k: i for i, k in enumerate(order)}
    stock.sort(key=lambda r: rank.get(r["item_id"], 99))
    feed = rows("SELECT * FROM pos_feed ORDER BY seq DESC LIMIT 1")
    feed_count = rows("SELECT COUNT(*) AS n FROM pos_feed")[0]["n"]
    pos_note = rows("SELECT value FROM meta WHERE key='pos_note'")
    return {
        "meta": seed_meta,
        "outlets": outlets,
        "tables": tables,
        "menu_stock": stock,
        "pos_feed": {"last_event": feed[0] if feed else None, "events": feed_count,
                     "note": pos_note[0]["value"] if pos_note else ""},
        "variance_alerts": rows("SELECT * FROM variance_alerts ORDER BY alert_id"),
        "restock_drafts": rows("SELECT d.*, s.name AS supplier_name, s.contact_person FROM restock_drafts d LEFT JOIN suppliers s ON s.supplier_id=d.supplier_id ORDER BY d.created_at"),
        "reservations": rows("SELECT * FROM reservations"),
        "waitlist": [_public_waitlist(row) for row in rows("SELECT * FROM waitlist")],
        "waitlist_drafts": rows("SELECT * FROM waitlist_drafts ORDER BY id DESC"),
        "escalations": rows("SELECT * FROM escalations ORDER BY created_at DESC"),
        "policy_audit": [_public_causality(row) for row in rows("SELECT * FROM policy_audit ORDER BY id DESC LIMIT 20")],
        "causality": [_public_causality(row) for row in rows("SELECT * FROM causality_events ORDER BY id DESC LIMIT 24")],
        "events": [_public_event(row) for row in rows("SELECT * FROM ops_events ORDER BY id DESC LIMIT 12")],
        "telemetry": rows("SELECT id, loop, source, language, stt_ms, llm_ms, tts_ms, total_ms, cost_inr, created_at FROM call_telemetry ORDER BY id DESC LIMIT 12"),
        "delivery": _public_delivery(correction.current_delivery()),
        "metrics": metrics(),
        "prism": latest_prism(),
    }


def save_prism(result):
    with _lock:
        c = conn()
        c.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('prism', ?)",
            (json.dumps(result, ensure_ascii=False),),
        )
        c.commit()


def latest_prism():
    found = rows("SELECT value FROM meta WHERE key='prism'")
    if not found:
        return None
    try:
        return json.loads(found[0]["value"])
    except Exception:
        return None


def _scrub_detail(detail):
    if not detail:
        return detail
    if isinstance(detail, str):
        try:
            parsed = json.loads(detail)
        except Exception:
            return detail
        return json.dumps(_scrub_detail(parsed), ensure_ascii=False)
    if isinstance(detail, dict):
        cleaned = {}
        for key, value in detail.items():
            if key in ("transcript", "question", "brief", "reply", "reply_text"):
                continue
            cleaned[key] = _scrub_detail(value)
        return cleaned
    if isinstance(detail, list):
        return [_scrub_detail(item) for item in detail]
    return detail


def _public_waitlist(row):
    item = dict(row)
    item.pop("phone_fictional", None)
    return item


def _public_event(row):
    item = dict(row)
    if (item.get("transcript") or "") != "BARGE-IN":
        item["transcript"] = ""
    item["summary"] = _scrub_detail(item.get("summary"))
    return item


def _public_causality(row):
    item = dict(row)
    item["detail"] = _scrub_detail(item.get("detail"))
    return item


def _public_delivery(row):
    if not row:
        return row
    item = dict(row)
    audit = []
    for entry in item.get("audit") or []:
        cleaned = dict(entry)
        cleaned["transcript"] = ""
        audit.append(cleaned)
    item["audit"] = audit
    return item


def allow_quota(bucket, window_s, limit):
    """Return True and record a hit when this process-local window is still under limit."""
    now = time.time()
    cutoff = now - float(window_s)
    with _lock:
        c = conn()
        c.execute("DELETE FROM quota_hits WHERE hit_at < ?", (cutoff,))
        count = c.execute(
            "SELECT COUNT(*) AS n FROM quota_hits WHERE bucket = ? AND hit_at >= ?",
            (bucket, cutoff),
        ).fetchone()["n"]
        if int(count) >= int(limit):
            c.commit()
            return False
        c.execute("INSERT INTO quota_hits (bucket, hit_at) VALUES (?, ?)", (bucket, now))
        c.commit()
        return True


def clear_quota():
    with _lock:
        c = conn()
        c.execute("DELETE FROM quota_hits")
        c.commit()


def persist_version():
    found = rows("SELECT value FROM meta WHERE key='persist_version'")
    try:
        return int(found[0]["value"]) if found else 0
    except Exception:
        return 0


def set_persist_version(version):
    with _lock:
        c = conn()
        c.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('persist_version', ?)", (str(int(version)),))
        c.commit()


def export_blob():
    with _lock:
        payload = {}
        for t in TABLES:
            payload[t] = rows(f"SELECT * FROM {t}")
        return payload


def import_blob(payload):
    if not isinstance(payload, dict):
        raise ValueError("invalid persisted state")
    with _lock:
        c = conn()
        for t in TABLES:
            # Older shared snapshots predate Telegram chat approvals. Keep those rows.
            if t not in payload and (t.startswith("telegram_") or t in (
                "loop2_sessions", "policy_audit", "escalations", "waitlist_drafts", "causality_events",
            )):
                continue
            c.execute(f"DELETE FROM {t}")
            for row in payload.get(t) or []:
                cols = list(row.keys())
                placeholders = ",".join("?" for _ in cols)
                c.execute(
                    f"INSERT INTO {t} ({','.join(cols)}) VALUES ({placeholders})",
                    [row[k] for k in cols],
                )
        c.commit()


def _ensure_columns():
    c = conn()
    cols = {row[1] for row in c.execute("PRAGMA table_info(call_telemetry)").fetchall()}
    if "ttfa_ms" not in cols:
        c.execute("ALTER TABLE call_telemetry ADD COLUMN ttfa_ms INTEGER")
        c.commit()


KITCHEN_STOCK = (
    ("PAN", "Paneer", "Kitchen stock", "kg", 8, 10, 8, 320, "high", "low_below_par", "SUP-DAIRY"),
    ("MUT", "Mutton", "Kitchen stock", "kg", 6, 10, 6, 680, "high", "low_below_par", "SUP-MEAT"),
    ("RICE", "Basmati Rice", "Kitchen stock", "kg", 12, 15, 12, 140, "medium", "low_below_par", "SUP-VEG"),
)


def ensure_kitchen_stock():
    """Add delivery-slip stock items when an older board snapshot is missing them."""
    with _lock:
        c = conn()
        for item in KITCHEN_STOCK:
            found = c.execute("SELECT 1 FROM menu_stock WHERE item_id=?", (item[0],)).fetchone()
            if found:
                continue
            c.execute(
                "INSERT INTO menu_stock VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                item + ("seed", now_ist()),
            )
        c.commit()


def init():
    c = conn()
    c.executescript(SCHEMA)
    _ensure_columns()
    if not rows("SELECT 1 FROM outlets LIMIT 1"):
        reset_state()
    else:
        import correction
        correction.ensure_delivery()
        ensure_kitchen_stock()

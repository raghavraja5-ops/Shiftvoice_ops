"""Persist the shared SQLite board so published instances share one ops state.

Locally the app uses SQLite only. On the published host, DATABASE_URL points at the
app Postgres database: each request loads the latest snapshot into SQLite, then
writes it back after a mutation. Disk on the published host is ephemeral, so
SQLite alone would reset between instances.
"""
import json
import os
import threading

import state

_lock = threading.RLock()
_ready = False


def database_url():
    return (os.environ.get("DATABASE_URL") or "").strip()


def enabled():
    return database_url() != ""


def _connect():
    import psycopg
    return psycopg.connect(database_url())


def ensure_schema():
    global _ready
    if not enabled() or _ready:
        return
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shiftvoice_state (
              id integer PRIMARY KEY,
              version bigint NOT NULL,
              payload jsonb NOT NULL,
              updated_at timestamptz NOT NULL DEFAULT now()
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS telegram_updates (
              update_id bigint PRIMARY KEY,
              created_at timestamptz NOT NULL DEFAULT now()
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shiftvoice_quota (
              id bigserial PRIMARY KEY,
              bucket text NOT NULL,
              hit_at timestamptz NOT NULL DEFAULT now()
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS shiftvoice_quota_bucket_hit
              ON shiftvoice_quota (bucket, hit_at)
        """)
        conn.commit()
    _ready = True


def pull():
    """Load the shared snapshot into local SQLite when Postgres is newer or local is empty."""
    if not enabled():
        return
    ensure_schema()
    with _lock:
        with _connect() as pg:
            row = pg.execute("SELECT version, payload FROM shiftvoice_state WHERE id = 1").fetchone()
        state.init()
        if not row:
            push(force=True)
            return
        version, payload = row
        if isinstance(payload, str):
            payload = json.loads(payload)
        if int(version) > state.persist_version() or not state.rows("SELECT 1 FROM outlets LIMIT 1"):
            state.import_blob(payload)
            state.set_persist_version(int(version))
        state.ensure_kitchen_stock()


def push(force=False):
    if not enabled():
        return
    ensure_schema()
    with _lock:
        blob = state.export_blob()
        with _connect() as pg:
            current = pg.execute("SELECT version FROM shiftvoice_state WHERE id = 1 FOR UPDATE").fetchone()
            version = int(current[0]) + 1 if current else 1
            if current and not force and version - 1 < state.persist_version():
                pg.rollback()
                pull()
                return
            pg.execute(
                """INSERT INTO shiftvoice_state (id, version, payload, updated_at)
                   VALUES (1, %s, %s::jsonb, now())
                   ON CONFLICT (id) DO UPDATE
                   SET version = EXCLUDED.version, payload = EXCLUDED.payload, updated_at = now()""",
                (version, json.dumps(blob, ensure_ascii=False)),
            )
            pg.commit()
        state.set_persist_version(version)


def allow_quota(bucket, window_s, limit):
    """Shared quota across published instances. Falls back to local SQLite."""
    if not enabled():
        return state.allow_quota(bucket, window_s, limit)
    ensure_schema()
    window_s = float(window_s)
    limit = int(limit)
    with _lock:
        with _connect() as pg:
            pg.execute(
                "DELETE FROM shiftvoice_quota WHERE hit_at < now() - (%s * interval '1 second')",
                (window_s,),
            )
            row = pg.execute(
                """SELECT COUNT(*) FROM shiftvoice_quota
                   WHERE bucket = %s AND hit_at >= now() - (%s * interval '1 second')""",
                (bucket, window_s),
            ).fetchone()
            if int(row[0]) >= limit:
                pg.commit()
                return False
            pg.execute("INSERT INTO shiftvoice_quota (bucket) VALUES (%s)", (bucket,))
            pg.commit()
            return True


def mutate(fn, *args, **kwargs):
    pull()
    result = fn(*args, **kwargs)
    push()
    return result

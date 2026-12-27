"""SQLite storage. Every row belongs to one restaurant (ws) and every query names it."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time

def _default_db():
    """Use the repo data folder when it is writable. Published hosts are read-only except /tmp."""
    preferred = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "shifts.db")
    folder = os.path.dirname(preferred)
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".write-check")
        with open(probe, "w", encoding="utf-8") as handle:
            handle.write("ok")
        os.remove(probe)
        return preferred
    except OSError:
        fallback = os.path.join("/tmp", "shiftvoice-bot")
        os.makedirs(fallback, exist_ok=True)
        return os.path.join(fallback, "shifts.db")


URL = os.environ.get("BOT_PG") or (os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL") or "" if os.environ.get("VERCEL") else "")  # Postgres, on hosts that keep no files
PATH = os.environ.get("BOT_DB") or _default_db()
LOCK = threading.RLock()

SCHEMA = """
create table if not exists ws(id text primary key, created real, seen real, rev integer default 1, rules text, checked text, demo integer default 1, place text);
create table if not exists people(id text primary key, ws text, name text, role text, outlet text, lang text, pay integer default 0, skills text default '[]', active integer default 1, invited_by text);
create table if not exists sessions(token text primary key, person text, ws text, created real);
create table if not exists invites(code text primary key, person text, ws text, expires real, used real);
create table if not exists shifts(id text primary key, ws text, outlet text, day text, start integer, end integer, station text, person text, state text, was text, note text);
create index if not exists shifts_day on shifts(ws, day);
create table if not exists covers(id text primary key, ws text, outlet text, shift text, state text, cap integer, people text, by text, at real, done_at real, person text, deal text);
create table if not exists calls(id text primary key, ws text, outlet text, person text, kind text, cover text, shift text, state text, at real, answered real, ended real, outcome text, said text, log text default '[]', english text, by text);
create index if not exists calls_person on calls(ws, person, state);
create table if not exists ledger(id text primary key, ws text, outlet text, person text, kind text, amount integer, day text, note text, state text, call text, by text, at real);
create table if not exists notes(id text primary key, ws text, outlet text, person text, text text, at real, reply text, replied_by text, replied_at real);
create table if not exists payruns(ws text, outlet text, month text, by text, at real, total integer, primary key(ws, outlet, month));
create table if not exists log(id integer primary key autoincrement, ws text, outlet text, person text, what text, allowed integer, at real);
create table if not exists push(endpoint text primary key, ws text, person text, p256dh text, auth text, at real);
create table if not exists asks(id text primary key, ws text, outlet text, person text, key text, value text, state text, by text, at real);
create table if not exists accounts(name text primary key, person text unique, ws text, pin text, at real);
create table if not exists tries(scope text primary key, n integer, until real);
create table if not exists runs(id text primary key, ws text, outlet text, flow text, by text, at real, text text, own text);
create table if not exists briefs(id text primary key, ws text, outlet text, station text, kind text, said text, facts text, text text, who text, by text, at real, sent real);
create index if not exists briefs_ws on briefs(ws);
create table if not exists clips(id text primary key, ws text, brief text, lang text, mark text, ends text, data blob);
create index if not exists clips_brief on clips(brief);
create table if not exists heard(id text primary key, ws text, brief text, person text, how text, at real);
create index if not exists heard_brief on heard(brief);
create table if not exists usage(day text, scope text, n real, primary key(day,scope));
"""
ADDED = (("covers", "pick", "text"), ("covers", "asked_at", "real"), ("covers", "urged", "integer"), ("people", "own", "text"), ("people", "since", "text"), ("calls", "by", "text"), ("ws", "place", "text"), ("ws", "slug", "text"), ("ws", "about", "text"), ("calls", "run", "text"))  # after the first version


def connect():
    d = os.path.dirname(PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    c = sqlite3.connect(PATH, timeout=15, check_same_thread=False, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("pragma journal_mode=wal")
    c.execute("pragma synchronous=normal")
    return c


class DB:
    """One connection behind one lock: writes are short and never wait on the network."""

    def __init__(self):
        self.c, self.later = connect(), []
        self.c.executescript(SCHEMA)
        for table, k, t in ADDED:
            if k not in {r["name"] for r in self.c.execute(f"pragma table_info({table})")}:
                self.c.execute(f"alter table {table} add column {k} {t}")

    def rows(self, sql, *a):
        with LOCK:
            return [dict(r) for r in self.c.execute(sql, a).fetchall()]

    def one(self, sql, *a):
        with LOCK:
            r = self.c.execute(sql, a).fetchone()
            return dict(r) if r else None

    def run(self, sql, *a):
        with LOCK:
            return self.c.execute(sql, a)

    def put(self, table, **v):
        with LOCK:
            return self.c.execute(f"insert into {table}({','.join(v)}) values({','.join('?' * len(v))})", tuple(v.values())).lastrowid

    def after(self, f):
        """Runs f once the current change is saved, and not at all if it's undone."""
        with LOCK:
            if self.c.in_transaction:
                self.later.append(f)
                return
        f()

    def tx(self):
        return _Tx(self)


class _Tx:
    def __init__(self, d):
        self.d, self.c = d, d.c

    def __enter__(self):
        LOCK.acquire()
        self.nested = self.c.in_transaction
        if not self.nested and URL:
            try:
                self.c.begin()
            except BaseException:
                LOCK.release()
                raise
        elif not self.nested:
            self.c.execute("begin immediate")

    def __exit__(self, t, *_):
        run = []
        try:
            if not self.nested:
                run, self.d.later = self.d.later, []
                how = "rollback" if t else "commit"
                self.c.finish(how) if URL else self.c.execute(how)
        finally:
            LOCK.release()
        for f in run if not t else ():
            f()


_db = None


def db():
    global _db
    with LOCK:
        if _db is None:
            if URL:
                from . import pg
                _db = pg.DB(URL, SCHEMA, ADDED, _Tx, LOCK)
            else:
                _db = DB()
        return _db


def reset(path):
    """Tests point the store at a fresh file."""
    global _db, PATH
    with LOCK:
        PATH, _db = path, None


def new_id():
    return secrets.token_urlsafe(9)


def hashed(token):
    return hashlib.sha256(token.encode()).hexdigest()


_SESSION_SECRET = None


def _session_secret():
    """Sign demo sessions with a runtime secret. Never fall back to a value written in the source."""
    global _SESSION_SECRET
    if _SESSION_SECRET:
        return _SESSION_SECRET
    _SESSION_SECRET = _kept_secret()
    pin = os.environ.get("BOT_PRIVATE_PIN")
    if pin:  # a new PIN signs everyone out
        _SESSION_SECRET = hmac.new(_SESSION_SECRET, pin.encode(), hashlib.sha256).digest()
    return _SESSION_SECRET


def _kept_secret():
    env = (os.environ.get("SESSION_SECRET") or "").strip()
    if env:
        return env.encode("utf-8")
    return _load_or_create_session_secret().encode("utf-8")


def _load_or_create_session_secret():
    url = (os.environ.get("DATABASE_URL") or "").strip()
    if url:
        import psycopg
        with psycopg.connect(url) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS shiftvoice_app_secret (id integer PRIMARY KEY, value text NOT NULL)"
            )
            row = conn.execute("SELECT value FROM shiftvoice_app_secret WHERE id = 1").fetchone()
            if row and row[0]:
                conn.commit()
                return row[0]
            value = secrets.token_urlsafe(48)
            conn.execute(
                "INSERT INTO shiftvoice_app_secret (id, value) VALUES (1, %s) ON CONFLICT (id) DO NOTHING",
                (value,),
            )
            conn.commit()
            row = conn.execute("SELECT value FROM shiftvoice_app_secret WHERE id = 1").fetchone()
            return row[0]
    return secrets.token_urlsafe(48)


def _sign_session(payload):
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()).decode().rstrip("=")
    sig = hmac.new(_session_secret(), raw.encode(), hashlib.sha256).hexdigest()
    return f"d1.{raw}.{sig}"


def _read_session(token):
    if not token or not token.startswith("d1.") or token.count(".") != 2:
        return None
    _, raw, sig = token.split(".", 2)
    expect = hmac.new(_session_secret(), raw.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expect):
        return None
    pad = "=" * (-len(raw) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(raw + pad))
    except Exception:
        return None
    if not isinstance(payload, dict) or int(payload.get("exp") or 0) < time.time():
        return None
    return payload


def new_session(person):
    place = (db().one("select place from ws where id=?", person["ws"]) or {}).get("place") or ""
    key = person["id"].split(".")[-1]
    token = _sign_session({
        "ws": person["ws"],
        "key": key,
        "place": place,
        "nonce": secrets.token_urlsafe(8),
        "exp": int(time.time()) + 7 * 86400,
    })
    db().put("sessions", token=hashed(token), person=person["id"], ws=person["ws"], created=time.time())
    return token


def who(token):
    if not token or (os.environ.get("BOT_PRIVATE_PIN") and not _read_session(token)):
        return None
    found = db().one("select p.* from sessions s join people p on p.id=s.person and p.ws=s.ws where s.token=? and p.active=1", hashed(token))
    if found:
        return found
    payload = _read_session(token)
    if not payload:
        return None
    ws, key, place = payload.get("ws"), payload.get("key"), payload.get("place")
    if not ws or not key or place not in ("erode", "dhaba"):
        return None
    if ws == f"sample-{place}":  # the shared sample: a fresh day has its sign-ins too
        from .accounts import sample
        sample(place)
    elif not db().one("select id from ws where id=?", ws):
        from .engine import create_demo
        create_demo(place, ws=ws)
    person = db().one("select * from people where id=? and ws=? and active=1", f"{ws}.{key}", ws)
    if not person:
        return None
    try:
        db().put("sessions", token=hashed(token), person=person["id"], ws=ws, created=time.time())
    except Exception:
        pass
    return person


def bump(ws):
    db().run("update ws set rev=rev+1, seen=? where id=?", time.time(), ws)


def spend(scope, n, cap):
    """Daily counter used as a brake on the shared Sarvam key. Returns False once the cap is reached."""
    day = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 19800))
    with db().tx():
        r = db().one("select n from usage where day=? and scope=?", day, scope)
        if (r["n"] if r else 0) + n > cap:
            return False
        db().run("insert into usage(day,scope,n) values(?,?,?) on conflict(day,scope) do update set n=usage.n+?", day, scope, n, n)
        return True


def js(s, default=None):
    return json.loads(s) if s else default

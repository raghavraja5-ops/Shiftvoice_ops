"""SQLite storage. Every row belongs to one restaurant (ws) and every query names it."""
import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time

PATH = os.environ.get("BOT_DB", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "shifts.db"))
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
create table if not exists usage(day text, scope text, n real, primary key(day,scope));
"""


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
        for table, k, t in (("covers", "pick", "text"), ("covers", "asked_at", "real"), ("covers", "urged", "integer"), ("people", "own", "text"), ("people", "since", "text"), ("calls", "by", "text"), ("ws", "place", "text")):  # added after the first version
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
        if not self.nested:
            self.c.execute("begin immediate")

    def __exit__(self, t, *_):
        run = []
        try:
            if not self.nested:
                run, self.d.later = self.d.later, []
                self.c.execute("rollback" if t else "commit")
        finally:
            LOCK.release()
        for f in run if not t else ():
            f()


_db = None


def db():
    global _db
    with LOCK:
        if _db is None:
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


def new_session(person):
    token = secrets.token_urlsafe(32)
    db().put("sessions", token=hashed(token), person=person["id"], ws=person["ws"], created=time.time())
    return token


def who(token):
    if not token:
        return None
    return db().one("select p.* from sessions s join people p on p.id=s.person and p.ws=s.ws where s.token=? and p.active=1", hashed(token))


def bump(ws):
    db().run("update ws set rev=rev+1, seen=? where id=?", time.time(), ws)


def spend(scope, n, cap):
    """Daily counter used as a brake on the shared Sarvam key. Returns False once the cap is reached."""
    day = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 19800))
    with db().tx():
        r = db().one("select n from usage where day=? and scope=?", day, scope)
        if (r["n"] if r else 0) + n > cap:
            return False
        db().run("insert into usage(day,scope,n) values(?,?,?) on conflict(day,scope) do update set n=n+?", day, scope, n, n)
        return True


def js(s, default=None):
    return json.loads(s) if s else default

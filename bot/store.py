"""SQLite storage. Every row belongs to one restaurant (ws) and every query names it."""
import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time

PATH = os.environ.get("BOT_DB", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "shiftvoice.db"))
LOCK = threading.RLock()

SCHEMA = """
create table if not exists ws(id text primary key, created real, seen real, rev integer default 1, rules text, public text unique, demo integer default 1);
create table if not exists people(id text primary key, ws text, name text, role text, outlet text, lang text, active integer default 1, invited_by text);
create table if not exists sessions(token text primary key, person text, ws text, created real);
create table if not exists invites(code text primary key, person text, ws text, expires real, used real);
create table if not exists stops(id text primary key, ws text, outlet text, item text, mode text, left_n integer, until real, by text, at real, heard text, ended real, ended_by text, nudged real, undone integer default 0, counted integer default 0);
create table if not exists listings(ws text, outlet text, channel text, dish text, is_on integer, changed real, primary key(ws,outlet,channel,dish));
create table if not exists tasks(id text primary key, ws text, outlet text, channel text, want integer, dishes text, stop text, created real, reminded real, alerted real, done real, done_by text, cancelled real);
create table if not exists orders(id text primary key, ws text, outlet text, channel text, code text, guest text, lines text, at real, state text, flagged real, level integer default 0, stop text, resolved text, resolved_at real, resolved_by text, track text, was integer, held text);
create table if not exists asks(id text primary key, ws text, outlet text, dish text, who text, source text, at real, unique(ws,outlet,dish,who));
create table if not exists drafts(id text primary key, ws text, outlet text, supplier text, lines text, total integer, created real, state text, by text, at real);
create table if not exists checks(id text primary key, ws text, outlet text, item text, asked_by text, at real, state text, by text);
create table if not exists rule_drafts(id text primary key, ws text, by text, heard text, change text, readback text, at real, state text);
create table if not exists bookings(id text primary key, ws text, outlet text, tbl text, starts real, party integer, name text, phone text, note text, at real, state text, source text);
create table if not exists guests(id text primary key, ws text, outlet text, slots text, log text, at real);
create table if not exists messages(id integer primary key autoincrement, ws text, thread text, outlet text, who text, person text, text text, card text, lang text, at real, rid text);
create unique index if not exists messages_rid on messages(ws, rid) where rid is not null;
create index if not exists messages_thread on messages(ws, thread, id);
create table if not exists pending(ws text, person text, thread text, data text, at real, primary key(ws,person,thread));
create table if not exists log(id integer primary key autoincrement, ws text, outlet text, person text, what text, allowed integer, at real);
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
        self.c = connect()
        self.c.executescript(SCHEMA)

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

    def tx(self):
        return _Tx(self.c)


class _Tx:
    def __init__(self, c):
        self.c = c

    def __enter__(self):
        LOCK.acquire()
        self.nested = self.c.in_transaction
        if not self.nested:
            self.c.execute("begin immediate")

    def __exit__(self, t, *_):
        try:
            if not self.nested:
                self.c.execute("rollback" if t else "commit")
        finally:
            LOCK.release()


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

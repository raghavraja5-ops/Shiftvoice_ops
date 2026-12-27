"""The same store on Postgres, for hosts that keep no files and run several copies of the app at once.

The queries are the ones written for SQLite. The few words that differ are changed here, so there is one set of them."""
import functools
import re
import threading
import time
from decimal import Decimal

SPACE = "shiftcover"  # its own schema, so it can share a database with the board's tables
WRITER = 7411864  # one change at a time across every copy, the way SQLite does it
IDLE = 20  # seconds after which the connection is looked at before it's trusted: a sleeping copy loses it
EXTRA = """
create table if not exists boards(id text primary key, ws text, v integer, data bytea);
create table if not exists kept(k text primary key, v text);
alter table ws add column if not exists ticked real;
alter table people add column if not exists rowid bigserial;
alter table covers add column if not exists rowid bigserial;
"""


def direct(url):
    """The pooled address can't hold settings between queries. Each copy keeps one connection, so it goes straight in."""
    return re.sub(r"(@[^/?]*?)-pooler\.", r"\1.", url)


def schema(sql):
    sql = sql.replace("integer primary key autoincrement", "bigserial primary key").replace(" end integer", ' "end" integer').replace(" data blob", " data bytea")
    return re.sub(r"\breal\b", "double precision", re.sub(r"\binteger\b", "bigint", sql))


@functools.lru_cache(maxsize=1000)
def words(sql):
    sql = sql.replace("%", "%%").replace(" is ?", " is not distinct from ?")
    return re.sub(r"\bend=", '"end"=', sql).replace("?", "%s")


def value(v):
    return int(v) if isinstance(v, (bool, Decimal)) else v


class Conn:
    """What the rest of the app asks of a connection."""

    def __init__(self, url):
        import psycopg
        from psycopg.rows import dict_row
        self.lost, self.used, self.in_transaction = (psycopg.OperationalError, psycopg.InterfaceError), 0, False
        self.open = lambda: psycopg.connect(direct(url), autocommit=True, row_factory=dict_row, cursor_factory=psycopg.ClientCursor, connect_timeout=15, keepalives_idle=20, prepare_threshold=None)
        self.c, self.new = None, []

    def ready(self):
        if self.in_transaction:
            return self.c
        if self.c and time.time() - self.used > IDLE:
            try:
                self.c.execute("select 1")
            except self.lost:
                self.c = None
        if not self.c or self.c.closed:
            self.c = self.open()
            self.c.execute(f"set search_path to {SPACE}")
        return self.c

    def save(self):
        """New rows wait and go in one trip, just before anything else in the same change could look for them."""
        if self.new:
            import psycopg
            m, new, self.new = psycopg.ClientCursor(self.c), self.new, []
            self.c.execute(";".join(m.mogrify(words(sql), [value(x) for x in a]) for sql, a in new).replace("%", "%%"), [])

    def execute(self, sql, a=()):
        self.save()
        c = self.ready()
        try:
            r = c.execute(words(sql), [value(x) for x in a])
        except self.lost:
            if self.in_transaction or not sql.startswith("select"):
                raise
            self.c = None
            r = self.ready().execute(words(sql), [value(x) for x in a])
        self.used = time.time()
        return r

    def begin(self):
        """Nothing has been changed yet at this point, so a dropped connection is simply opened again."""
        for last in (False, True):
            c = self.ready()
            try:
                c.execute("begin")
                c.execute(f"select pg_advisory_xact_lock({WRITER})")
                self.in_transaction = True
                return
            except self.lost:
                self.c = None
                if last:
                    raise

    def finish(self, how):
        try:
            if how == "commit":
                try:
                    self.save()
                except Exception:
                    self.in_transaction = False
                    self.c.execute("rollback")
                    raise
            self.new, self.in_transaction = [], False
            self.c.execute(how)
        except self.lost:
            self.c = None
            if how == "commit":
                raise
        self.used = time.time()


class DB:
    def __init__(self, url, tables, added, tx, lock):
        self.c, self.later, self._tx, self.lock = Conn(url), [], tx, lock
        c = self.c.ready()
        with c.transaction():
            c.execute(f"select pg_advisory_xact_lock({WRITER})")
            c.execute(f"create schema if not exists {SPACE}")
            c.execute(schema(tables + ";".join(f"alter table {t} add column if not exists {k} {kind}" for t, k, kind in added) + ";" + EXTRA))

    def rows(self, sql, *a):
        with self.lock:
            return [{k: value(v) for k, v in r.items()} for r in self.c.execute(sql, a).fetchall()]

    def one(self, sql, *a):
        with self.lock:
            r = self.c.execute(sql, a).fetchone()
            return {k: value(v) for k, v in r.items()} if r else None

    def run(self, sql, *a):
        with self.lock:
            return self.c.execute(sql, a)

    def put(self, table, **v):
        sql = "insert into {}({}) values({})".format(table, ",".join(f'"{k}"' for k in v), ",".join("?" * len(v)))
        with self.lock:
            if self.c.in_transaction:
                self.c.new.append((sql, tuple(v.values())))
            else:
                self.c.execute(sql, tuple(v.values()))

    def after(self, f):
        with self.lock:
            if self.c.in_transaction:
                self.later.append(f)
                return
        f()

    def tx(self):
        return self._tx(self)


# ---------- the clock ----------

EVERY = 2
_seen, _once = {}, threading.Lock()


def due(d, ws, every=EVERY):
    """No clock runs between requests here, so an open screen moves its restaurant on. One copy at a time, every two seconds."""
    t = time.time()
    with _once:
        if t - _seen.get(ws, 0) < every:
            return False
        if len(_seen) > 5000:
            _seen.clear()
        _seen[ws] = t
    if not ws:
        return True  # the hourly clearing up can safely happen in more than one copy
    return d.run("update ws set ticked=? where id=? and coalesce(ticked,0)<?", t, ws, t - every * 0.9).rowcount == 1


def board(d, key, held, make):
    """An outlet's kitchen board is a small SQLite file. Here it's a row, and each copy keeps the last one it read."""
    r = d.one("select v from boards where id=?", key)
    if held and r and held[1] == r["v"]:
        return held
    c = make()
    if r:
        r = d.one("select v,data from boards where id=?", key)
        c.deserialize(bytes(r["data"]))
    return c, r["v"] if r else 0


def save(d, key, ws, c, v):
    """False when another copy changed the board in the meantime."""
    data = c.serialize()
    if not v:
        return d.run("insert into boards(id,ws,v,data) values(?,?,1,?) on conflict(id) do nothing", key, ws, data).rowcount == 1
    return d.run("update boards set data=?, v=v+1 where id=? and v=?", data, key, v).rowcount == 1


def keep(d, k, make):
    """A value made once and shared by every copy, like the key that signs notifications."""
    r = d.one("select v from kept where k=?", k)
    if not r:
        d.run("insert into kept(k,v) values(?,?) on conflict(k) do nothing", k, make())
        r = d.one("select v from kept where k=?", k)
    return r["v"]

"""Signing in: a name like ramesh.erode and a 6-digit PIN. The account decides the role, never the address someone opened.

The two sample restaurants have one shared copy each, so an owner on a laptop and a cook on a phone see the same day.
Everyone in them has the same PIN: published where the app is only tried out, private where BOT_PRIVATE_PIN is set. In any other restaurant a person picks their own PIN on their first sign-in link."""
import base64
import functools
import hashlib
import hmac
import os
import re
import secrets
import time

from . import engine, kitchen, studio
from .config import LANGS, PLACES, STATIONS
from .store import bump, db

PRIVATE = bool(os.environ.get("BOT_PRIVATE_PIN") or os.environ.get("VERCEL"))  # on the open internet the samples' PIN is never shown
PIN = (os.environ.get("BOT_PRIVATE_PIN") or secrets.token_hex(8)) if PRIVATE else os.environ.get("BOT_SAMPLE_PIN", "246810")
STALE = 3 * 3600  # seconds a shared sample is left alone before the next person gets a fresh day
WINDOW = 15 * 60
TRIES = {"here": 8, "ip": 60, "name": 60, "all": 120}  # wrong PINs in a window: for one name from one place, from one place, for one name from anywhere, for a private sample PIN from anywhere
TABLES = ("push", "accounts", "people", "sessions", "invites", "shifts", "covers", "calls", "ledger", "notes", "payruns", "asks", "log", "runs", "briefs", "clips", "heard")


class Wrong(Exception):
    def __init__(self, text, code=401):
        self.code = code
        super().__init__(text)


# ---------- PINs ----------

def _hash(pin, salt=None):
    salt = salt or secrets.token_bytes(16)
    return base64.b64encode(salt).decode() + "$" + base64.b64encode(hashlib.scrypt(pin.encode(), salt=salt, n=2 ** 14, r=8, p=1)).decode()


@functools.lru_cache(1)
def _nobody():
    """Checked when a name doesn't exist, so a wrong name takes as long as a wrong PIN."""
    return _hash(secrets.token_hex(8))


def _same(pin, kept):
    return hmac.compare_digest(_hash(pin, base64.b64decode(kept.split("$")[0])), kept)


def good_pin(pin):
    pin = str(pin or "").strip()
    if not re.fullmatch(r"\d{6}", pin):
        raise engine.Refuse("A PIN is 6 digits.")
    if len(set(pin)) == 1 or pin in "01234567890" or pin in "09876543210":
        raise engine.Refuse("That PIN is too easy to guess. Pick another.")
    return pin


def set_pin(p, pin, was=None):
    a = of(p)
    if not a:
        raise engine.Refuse("This restaurant is a private sample. It has no sign-ins.")
    if a["pin"] and not _same(str(was or ""), a["pin"]):
        raise engine.Refuse("That isn't your current PIN.")
    if p["ws"].startswith("sample-") and a["pin"]:
        raise engine.Refuse("The sample sign-ins are shared, so their PIN stays the same.")
    db().run("update accounts set pin=? where name=?", _hash(good_pin(pin)), a["name"])
    bump(p["ws"])


def new_link(pid):
    """A fresh sign-in link was used, so the old PIN no longer counts and they pick a new one."""
    if not pid.startswith("sample-"):
        db().run("update accounts set pin=null where person=?", pid)


# ---------- names ----------

def slug(text, most=18):
    return re.sub(r"[^a-z0-9]+", "", str(text or "").lower())[:most]


def of(p):
    """This person's sign-in, made the first time it's needed. None in a private sample."""
    a = db().one("select * from accounts where person=?", p["id"])
    if a:
        return a
    at = (db().one("select slug from ws where id=?", p["ws"]) or {}).get("slug")
    if not at:
        return None
    base, n = slug(p["name"]) or p["role"], 1
    with db().tx():
        while db().one("select 1 from accounts where name=?", f"{base}{n if n > 1 else ''}.{at}"):
            n += 1
        db().put("accounts", name=f"{base}{n if n > 1 else ''}.{at}", person=p["id"], ws=p["ws"], at=time.time())
    return db().one("select * from accounts where person=?", p["id"])


# ---------- the shared samples ----------

_checked = set()  # samples whose PIN this copy of the app has compared with the current one


def sample(which):
    """The shared copy of a sample restaurant. After a few quiet hours the next person finds a fresh day."""
    ws = f"sample-{which}"
    with db().tx():
        w = db().one("select * from ws where id=?", ws)
        if w and w["seen"] < time.time() - STALE:
            wipe(ws)
            w = None
        if not w:
            engine.create_demo(which, ws)
            db().run("update ws set rev=? where id=?", int(time.time() * 1000), ws)  # never a number an open screen has already seen
        if not w or not w["slug"]:
            db().run("update ws set slug=? where id=?", which, ws)
            pin = _hash(PIN)
            for p in db().rows("select * from people where ws=? and active=1 order by rowid", ws):
                db().run("update accounts set pin=? where name=?", pin, of(p)["name"])
        elif which not in _checked:
            a = db().one("select pin from accounts where ws=? and pin is not null order by name", ws)
            if a and not _same(PIN, a["pin"]):  # the PIN was changed: the old one and every unused link stop working
                db().run("update accounts set pin=? where ws=? and pin is not null", _hash(PIN), ws)
                db().run("delete from invites where ws=?", ws)
        if not db().one("select 1 from briefs where ws=?", ws):  # the tour starts with one, so it comes back if someone removes it
            studio.example(ws, which)
        _checked.add(which)
    return ws


def wipe(ws):
    with db().tx():
        for t in TABLES:
            db().run(f"delete from {t} where ws=?", ws)
        db().run("delete from ws where id=?", ws)
    kitchen.forget(ws)


def fresh(actor):
    """The owner of a shared sample starts its day again. Everyone in it stays signed in."""
    if actor["role"] != "owner" or not actor["ws"].startswith("sample-"):
        raise engine.Refuse("Only the owner of a sample restaurant can start it again.")
    which = actor["ws"].removeprefix("sample-")
    with db().tx():
        wipe(actor["ws"])
        sample(which)


def called(ws, star):
    """Who is phoned, in order, when this person can't come tomorrow. Whoever already took the shift stays first."""
    s = next((s for s in engine.shifts(ws, engine.iso(1), engine.iso(1)) if f"{ws}.{star}" in (s["person"], s["was"])), None)
    if not s:
        return []
    took = [s["person"]] if s["person"] and s["person"] != f"{ws}.{star}" else []
    return [i.removeprefix(ws + ".") for i in took + [x["id"] for x in engine.candidates(ws, s)[0]]]


def judges():
    """The sign-ins shown to people trying the samples: one of each role, able to work together at one outlet."""
    out = []
    for k, x in PLACES.items():
        star = next(p for p in x.people if p[0] == x.star)
        lead = next(p for p in x.people if p[2] == "manager" and p[3] == star[3])
        own = next(p for p in x.people if p[2] == "owner")
        cover = [p for p in x.people if p[2] == "staff" and p[3] == star[3] and star[6][0] in p[6] and p[0] != star[0]]
        cover = sorted(cover, key=lambda p: first.index(p[0]) if p[0] in (first := called(sample(k), star[0])) else 99)[:2]
        out.append({"id": k, "name": x.name, "people": [{"role": p[2], "name": p[1], "sign_in": f"{p[0]}.{k}", "does": f"{STATIONS[p[6][0]][3].lower()}, speaks {LANGS[p[4]][0]}" if p[2] == "staff" else ""} for p in (own, lead, star, *cover)]})
    return {"pin": None if PRIVATE else PIN, "places": out}


# ---------- signing in ----------

def _tried(scope, most):
    r = db().one("select * from tries where scope=?", scope)
    if r and r["until"] > time.time() and r["n"] >= most:
        raise Wrong(f"Too many wrong tries. Wait {max(1, round((r['until'] - time.time()) / 60))} minutes, or ask for a new sign-in link.", 429)


def _miss(scope):
    t = time.time()
    db().run("insert into tries(scope,n,until) values(?,1,?) on conflict(scope) do update set n=case when tries.until<? then 1 else tries.n+1 end, until=case when tries.until<? then excluded.until else tries.until end", scope, t + WINDOW, t, t)


def _scopes(ip, name):
    return [("here:" + hashlib.sha256(f"{ip}|{name}".encode()).hexdigest()[:20], TRIES["here"]), ("ip:" + hashlib.sha256(ip.encode()).hexdigest()[:20], TRIES["ip"])] + ([("all", TRIES["all"])] if PRIVATE else [])


def invited(key):
    """True for the link sent privately to the people reviewing the app. It opens the samples in one tap, without the PIN."""
    kept = os.environ.get("BOT_JUDGE_KEY") or ""
    return len(kept) >= 16 and hmac.compare_digest(str(key or "").strip().encode(), kept.encode())


def visit(key, name):
    """Signs a reviewer in as one of the people listed on the sample page, and nobody else."""
    listed = [p["sign_in"] for x in judges()["places"] for p in x["people"]]
    if not invited(key) or name not in listed:
        raise Wrong("This link no longer works. Sign in with the PIN.")
    return db().one("select p.* from accounts a join people p on p.id=a.person where a.name=? and p.active=1", name) or _gone()


def _gone():
    raise Wrong("That person has left the sample restaurant. Try another.", 410)


def knock(pin, ip="?"):
    """Opening a private copy of a sample spends the same credits as signing in to one, so it takes the same PIN."""
    if not PRIVATE:
        return
    pin = str(pin or "").strip()[:12]
    if not pin:
        raise Wrong("Enter the PIN to open a private copy.")
    scopes = _scopes(ip, "")
    for s in scopes:
        _tried(*s)
    if not hmac.compare_digest(pin.encode(), PIN.encode()):
        for s, _ in scopes:
            _miss(s)
        raise Wrong("That PIN isn’t right.")


def sign_in(name, pin, ip="?"):
    """The person behind a name and PIN. The same answer for a wrong name as for a wrong PIN."""
    name, pin = re.sub(r"\s+", "", str(name or "").lower())[:60], str(pin or "").strip()[:12]
    at = name.rpartition(".")[2]
    shared = at in PLACES
    scopes = _scopes(ip, name) + ([] if shared else [("name:" + name, TRIES["name"])])
    for s in scopes:
        _tried(*s)
    if shared:
        sample(at)
    a = db().one("select a.*, p.active from accounts a join people p on p.id=a.person where a.name=?", name)
    if not _same(pin, a["pin"] if a and a["pin"] else _nobody()) or not a or not a["active"]:
        for s, _ in scopes:
            _miss(s)
        raise Wrong("That name and PIN don’t match.")
    db().run("delete from tries where scope=?", scopes[0][0])
    return db().one("select * from people where id=?", a["person"])

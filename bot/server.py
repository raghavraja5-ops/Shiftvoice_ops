"""The web server. Every request is tied to one signed-in person; the browser never says what role it has."""
import gzip
import json
import os
import secrets
import threading
import time

import simple_websocket
from flask import Flask, Response, jsonify, request, send_from_directory

from . import access, accounts, engine, flows, kitchen, pg, push, speech, store, studio, view
from .config import LANGS, OUTLETS, PLACES, SPELT
from .live import Live
from .store import bump, db, hashed, new_session, spend, who

HERE = os.path.dirname(os.path.abspath(__file__))

import sys
_ROOT = os.path.dirname(HERE)
if os.path.join(_ROOT, "shiftvoice") not in sys.path:
    sys.path.insert(0, os.path.join(_ROOT, "shiftvoice"))
import auth  # noqa: E402

app = Flask(__name__, static_folder=None)


LOCKED = "Live voice is locked. Enter the passcode on the main board first."
ALONE = True  # False when the app is a part of the bigger site


def _ops_unlocked():
    if os.environ.get("BOT_OPEN") == "1":
        return True
    if not auth.configured():
        return False
    header = request.headers.get(auth.HEADER) or ""
    if header and auth.passcode_matches(header):
        return True
    token = request.cookies.get(auth.COOKIE) or ""
    if not token or not auth.session_valid(token):
        return False
    site = (request.headers.get("Sec-Fetch-Site") or "").strip().lower()
    if site in ("same-origin", "none"):
        return True
    if site:
        return False
    origin = (request.headers.get("Origin") or "").strip()
    return bool(origin) and origin.lower() != "null"


@app.before_request
def _passcode_for_paid_voice():
    if request.path.rstrip("/") == "/api/live" and not _ops_unlocked():
        return jsonify(error=LOCKED), 401
    if request.path in ("/api/team", "/api/kitchen/slip", "/api/handover") and request.method == "POST" and speech.ready() and not _ops_unlocked() and not (request.path == "/api/handover" and request.is_json):
        return jsonify(error=LOCKED), 401
    return None

app.json.sort_keys = False
app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
CAPS = {"day": int(os.environ.get("BOT_CAP_DAY", 400)), "ws": int(os.environ.get("BOT_CAP_WS", 60)), "shared": int(os.environ.get("BOT_CAP_SHARED", 250)), "ip": int(os.environ.get("BOT_CAP_IP", 60)), "slips": int(os.environ.get("BOT_CAP_SLIPS", 80)), "studio": int(os.environ.get("BOT_CAP_STUDIO", 60))}
SLIP, SLIPS = 8 << 20, {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG", "application/pdf": b"%PDF"}
LINES = {}  # person: the call they're on


class Bad(Exception):
    def __init__(self, text, code=400):
        self.text, self.code = text, code


@app.errorhandler(Bad)
def _bad(e):
    return jsonify(error=e.text), e.code


@app.errorhandler(access.Denied)
def _denied(e):
    p = getattr(request, "person", None)
    if p:
        engine.log(p["ws"], p["outlet"], p, f"Not allowed: {access.PERMS[e.perm][0]}", False)
    return jsonify(error=str(e)), 403


@app.errorhandler(engine.Refuse)
def _refuse(e):
    return jsonify(error=str(e)), 409


@app.errorhandler(accounts.Wrong)
def _wrong(e):
    return jsonify(error=str(e)), e.code


@app.errorhandler(404)
def _lost(e):
    return jsonify(error="Not found."), 404


@app.errorhandler(413)
def _big(e):
    return jsonify(error="That's too much to send at once."), 413


@app.errorhandler(500)
def _err(e):
    return jsonify(error="Something broke on our side. Nothing was changed."), 500


@app.after_request
def _headers(r):
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Permissions-Policy"] = "microphone=(self)"
    r.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; "
                                            "img-src 'self' data:; media-src 'self' blob: data:; frame-ancestors 'self'; base-uri 'none'; form-action 'self'")
    if request.path.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
    if store.URL:
        push.flush()
    return r


def me():
    token = (request.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
    if not token:
        token = (request.cookies.get("shiftcover_session") or "").strip()
    p = who(token)
    if not p:
        raise Bad("Please sign in again.", 401)
    request.person = p
    beat(p["ws"])
    return p


def beat(ws):
    """What the clock does on a machine that's always on, done by the open screens where there isn't one."""
    if store.URL and pg.due(db(), ws):
        try:
            engine.tick(ws)
            push.again()
            if pg.due(db(), "", 3600):
                clean()
        except Exception as e:
            print("clock", type(e).__name__, e, flush=True)


def body():
    d = request.get_json(silent=True)
    if d is None:
        d = request.form.to_dict()
    if not isinstance(d, dict):
        raise Bad("Bad request.")
    return d


def outlet_of(p, given):
    """Floor staff always act at their own outlet, whatever the browser sends."""
    if p["outlet"]:
        return p["outlet"]
    return given if given in engine.place(p["ws"]).outlets else "all"


# ---------- sign in ----------

@app.post("/api/demo")
def demo():
    ip = far()
    if not accounts.invited(body().get("key")) and not who((request.cookies.get("shiftcover_session") or "").strip()):
        accounts.knock(body().get("pin"), ip)
    if not spend("ip:" + hashed(ip)[:16], 1, CAPS["ip"]):
        raise Bad("Too many new demos from this network today.", 429)
    which = body().get("place") or "erode"
    if which not in PLACES:
        raise Bad("I don't know that restaurant.")
    ws = engine.create_demo(which)
    ppl = db().rows("select * from people where ws=? order by rowid", ws)
    people = [{**card(p), "token": new_session(p)} for p in ppl]
    response = jsonify(place=which, name=PLACES[which].name, star=PLACES[which].star, people=people)
    lead = next((p for p in people if p["role"] in ("owner", "manager")), people[0])
    response.set_cookie("shiftcover_session", lead["token"], httponly=True, samesite="Lax", secure=request.is_secure, path="/")
    return response


def card(p):
    """One person in the demo's list of phones."""
    return {"key": p["id"].split(".")[-1], "name": p["name"], "role": p["role"], "role_name": access.ROLES[p["role"]], "title": engine.title(p), "outlet": OUTLETS.get(p["outlet"], "All outlets"), "lang": LANGS[p["lang"]][0]}


@app.post("/api/demo/phone")
def demo_phone():
    """A drawn phone for someone just added. Only for a person who could hand them a sign-in code anyway."""
    p = me()
    x = next((x for x in db().rows("select * from people where ws=? and active=1", p["ws"]) if x["id"].split(".")[-1] == body().get("key")), None)
    if not x or not access.can_manage(p, x["role"], x["outlet"]):
        raise access.Denied("team.manage", "You can't open that person's phone.")
    return jsonify({**card(x), "token": new_session(x)})


def far():
    """The address a request came from: a soft limit, since a caller can claim any. The limits per name and per day are the hard ones."""
    return (request.headers.get("X-Forwarded-For") or request.remote_addr or "?").split(",")[0].strip()


def welcome(p, **more):
    return jsonify(token=new_session(p), name=p["name"], role=p["role"], **more)


@app.post("/api/sign-in")
def sign_in():
    d = body()
    p = accounts.sign_in(d.get("name"), d.get("pin"), far())
    engine.log(p["ws"], p["outlet"], p, "Signed in")
    return welcome(p)


@app.post("/api/sign-out")
def sign_out():
    token = (request.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
    db().run("delete from sessions where token=?", hashed(token))
    r = jsonify(ok=True)
    r.delete_cookie("shiftcover_session", path="/")
    return r


@app.post("/api/pin")
def pin():
    p, d = me(), body()
    accounts.set_pin(p, d.get("pin"), d.get("was"))
    return jsonify(ok=True)


@app.get("/api/judges")
def judges():
    d, key = accounts.judges(), request.args.get("key")
    d["open"] = accounts.invited(key)
    for x in d["places"]:
        x["qr"] = drawn(f"{site()}/judges?key={key.strip()}" if d["open"] else f"{site()}/staff?name={next(p['sign_in'] for p in x['people'] if p['role'] == 'staff')}")
    return jsonify(d)


@app.post("/api/judge")
def judge():
    p = accounts.visit(body().get("key"), body().get("name"))
    engine.log(p["ws"], p["outlet"], p, "Signed in")
    return welcome(p)


@app.post("/api/fresh")
def fresh():
    accounts.fresh(me())
    return jsonify(ok=True)


@app.post("/api/join")
def join():
    code = str(body().get("code") or "")
    with db().tx():
        i = db().one("select * from invites where code=?", hashed(code))
        if not i or i["used"] or i["expires"] < time.time():
            raise Bad("This invite has expired or was already used. Ask for a new one.", 410)
        p = db().one("select * from people where id=? and active=1", i["person"])
        if not p:
            raise Bad("This invite is no longer valid.", 410)
        db().run("update invites set used=? where code=?", time.time(), hashed(code))
        accounts.new_link(p["id"])
        engine.log(p["ws"], p["outlet"], p, "Joined on a phone")
        bump(p["ws"])
        return welcome(p)


# ---------- the app ----------

@app.get("/api/state")
def state():
    p = me()
    w = db().one("select rev,seen from ws where id=?", p["ws"])
    if time.time() - w["seen"] > 60:
        db().run("update ws set seen=? where id=?", time.time(), p["ws"])
    if request.args.get("rev") == str(w["rev"]):
        return "", 204
    return jsonify(view.state(p, outlet_of(p, request.args.get("outlet")), request.args.get("from")))


@app.post("/api/do")
def do():
    """Everything that can be done by tapping. Each one checks the person's role again."""
    p, d = me(), body()
    kind, i = d.get("kind"), str(d.get("id") or "")
    if kind == "confirm":
        engine.confirm_shift(p, i)
    elif kind == "check_in":
        engine.check_in(p, i)
    elif kind == "cannot":
        engine.cannot_come(p, i, str(d.get("reason") or ""))
    elif kind == "reject":
        engine.hang_up(p, i)
    elif kind == "cover":
        engine.find_cover(p, p["ws"], i)
    elif kind == "decide":
        engine.decide(p, i, d.get("how"), num(d.get("rupees")), d.get("person"), d.get("agreed") is True)
    elif kind == "assign":
        engine.pick(p, i, d.get("person"), num(d.get("rupees")), d.get("agreed") is True)
    elif kind == "come_back":
        engine.come_back(p, i)
    elif kind == "call_back":
        engine.call_back(p, i)
    elif kind == "check_one":
        engine.check_one(p, i)
    elif kind == "shift":
        engine.set_shift(p, d)
    elif kind == "check_team":
        return jsonify(n=engine.start_check(p, p["ws"], outlet_of(p, d.get("outlet"))))
    elif kind == "ask_advance":
        engine.ask_advance(p, num(d.get("rupees")))
    elif kind == "advance":
        engine.give_advance(p, d.get("person"), num(d.get("rupees")))
    elif kind == "settle":
        engine.settle(p, i, bool(d.get("yes")))
    elif kind == "approve_pay":
        engine.approve_pay(p, d.get("outlet") or p["outlet"])
    elif kind == "note":
        engine.note(p, d.get("text"))
    elif kind == "reply":
        engine.reply(p, i, d.get("text"))
    elif kind == "limit":
        return jsonify(means=engine.change_rule(p, d.get("key"), d.get("value")))
    elif kind == "ask_limit":
        engine.ask_limit(p, d.get("key"), d.get("value"))
    elif kind == "settle_ask":
        engine.settle_ask(p, i, bool(d.get("yes")))
    elif kind == "flow":
        flows.change(p, i, d.get("on"), d.get("at"))
    elif kind == "run_flow":
        return jsonify(names=flows.start(p["ws"], i, p, p["outlet"] or d.get("outlet")))
    elif kind == "tell":
        return jsonify(n=flows.tell(p, d.get("text"), d.get("to")))
    elif kind == "heard":
        flows.heard(p, i)
    elif kind == "send_brief":
        return jsonify(n=studio.send(p, i, d.get("who")))
    elif kind == "drop_brief":
        studio.remove(p, i)
    elif kind == "learned":
        studio.learned(p, i, d.get("how"))
    else:
        raise Bad("I don't know that button.")
    return jsonify(ok=True)


def num(x):
    if x is None:
        return None
    try:
        return int(x)
    except (TypeError, ValueError):
        raise Bad("Enter an amount in rupees.")


@app.get("/api/call/<cid>")
def call_record(cid):
    """What was said on a call, for those who may read it."""
    p = me()
    c = db().one("select * from calls where id=? and ws=?", cid, p["ws"])
    if not c:
        raise Bad("I can't find that call.", 404)
    if not access.reads_call(p, c):
        raise access.Denied("calls.all" if c["kind"] == "talk" else "calls.view", "Only the owner can read that call." if c["kind"] == "talk" else "That belongs to the other outlet." if p["outlet"] else None)
    return jsonify(view.call(c, True))


@app.get("/api/who/<sid>")
def who_can(sid):
    p = me()
    s = engine.shift(p["ws"], sid)
    access.need(p, "cover.run", s["outlet"])
    yes, no = engine.candidates(p["ws"], s)
    return jsonify(yes=yes, no=no)


@app.get("/api/ringing")
def ringing():
    p = me()
    access.need(p, "calls.view")
    o = p["outlet"]
    last = db().one("select c.* from covers c join ws w on w.id=c.ws where c.ws=? and c.at>=w.created and c.state!='dropped' order by c.at desc", p["ws"])
    name = lambda i: (db().one("select name from people where id=?", i) or {}).get("name")  # noqa: E731
    ppl = [x for x in db().rows("select * from people where ws=? and active=1 order by rowid", p["ws"]) if o in (None, x["outlet"])]
    joined = db().one("select person, used from invites where ws=? and used is not null order by used desc", p["ws"])
    return jsonify(people=[card(x)["key"] for x in ppl], joined=joined and {"key": joined["person"].split(".")[-1], "at": joined["used"]}, cover=last and {"state": last["state"], "for": name(engine.shift(p["ws"], last["shift"])["was"]), "by": name(last["person"])}, calls=[{"person": c["person"].split(".")[-1], "id": c["id"], "state": c["state"]} for c in db().rows("select * from calls where ws=? and state in ('ringing','live') order by at", p["ws"]) if o in (None, c["outlet"])])


class Hung(Response):
    """The connection was a live call, so there's no page to send back. Each web server wants to be told so differently."""
    mode = ""

    def __call__(self, *a, **k):
        if self.mode == "gunicorn":
            raise StopIteration()
        return super().__call__(*a, **k) if self.mode == "werkzeug" else []


def hung(ws):
    r = Hung()
    r.mode = ws.mode
    return r


@app.route("/api/live", websocket=True)
def live():
    if not _ops_unlocked():
        return jsonify(error="unauthorized"), 401
    if (request.headers.get("Origin") or "").split("://")[-1] not in ("", request.host) + tuple(x.split("://")[-1] for x in [os.environ.get("BOT_URL", "").rstrip("/")] if x):
        raise Bad("Not allowed.", 403)
    # The line above is the check. Behind a proxy the library can't tell our own https address, so it's given the one just approved.
    ws, p = simple_websocket.Server.accept(request.environ, ping_interval=20, max_message_size=1 << 16, cors_allowed_origins=request.headers.get("Origin")), None

    def no(text):
        ws.send(json.dumps({"t": "err", "text": text, "fatal": True}))
        ws.close()
        return hung(ws)
    try:
        d = json.loads(ws.receive(timeout=10) or "{}")
        p = who(str(d.get("token") or ""))
        if not p:
            return no("Please sign in again.")
        if not speech.ready():
            return no("Voice isn't connected on this server.")
        if LINES.get(p["id"]) or len(LINES) >= 12:
            return no("You're already on a call." if LINES.get(p["id"]) else "All lines are busy. Try again in a minute.")
        if not spend("calls", 1, CAPS["day"]) or not spend("calls:" + p["ws"], 1, CAPS["shared" if p["ws"].startswith("sample-") else "ws"]):
            return no("All of today’s calls have been used. Everything else still works.")
        LINES[p["id"]] = True
        try:
            Live(ws, p, engine.answer(p, str(d["call"])) if d.get("call") else engine.open_talk(p), d.get("topic")).run()
        except engine.Refuse as e:
            return no(str(e))
        finally:
            LINES.pop(p["id"], None)
        ws.close()
    except (simple_websocket.ConnectionClosed, ValueError, AttributeError):
        pass
    return hung(ws)


# ---------- kitchen and deliveries ----------

@app.get("/api/kitchen")
def kitchen_boards():
    p = me()
    o = outlet_of(p, request.args.get("outlet"))
    return jsonify(boards=[kitchen.look(p, x) for x in (engine.place(p["ws"]).outlets if o == "all" else [o])])


@app.post("/api/kitchen")
def kitchen_do():
    p, d = me(), body()
    o, kind = p["outlet"] or str(d.get("outlet") or ""), d.get("kind")
    if kind == "count":
        kitchen.count(p, o, d.get("item"), whole(d.get("left")), d.get("undo") is True, paid=_ops_unlocked())
    elif kind == "delivery":
        kitchen.delivery(p, o, num(d.get("received")), num(d.get("damaged")))
    elif kind == "settle":
        kitchen.settle(p, o)
    else:
        raise Bad("I don't know that button.")
    return jsonify(ok=True)


@app.post("/api/kitchen/slip")
def kitchen_slip():
    """A photo of a delivery slip, or the sample one when no photo is sent."""
    p = me()
    request.max_content_length = SLIP
    o, f = p["outlet"] or request.form.get("outlet") or "", request.files.get("slip")
    access.need(p, "delivery.settle", o)
    data = f.read() if f else None
    kind = next((k for k, x in SLIPS.items() if data.startswith(x)), None) if data else "image/png"
    if f and not kind:
        raise Bad("Send a photo (JPG or PNG) or a PDF.")
    if not speech.ready():
        raise Bad("Reading bills isn't connected on this server.")
    if not spend("slips", 1, CAPS["slips"]) or not spend("slips:" + p["ws"], 1, 10):
        raise Bad("This demo has read its bills for today. You can still correct the count by hand.", 429)
    return jsonify(kitchen.slip(p, o, data, kind))


@app.get("/api/kitchen/sample")
def kitchen_sample():
    return send_from_directory(kitchen.SAMPLES, kitchen.sample(request.args.get("outlet")))


@app.get("/api/handover")
def handover_notes():
    p = me()
    o = outlet_of(p, request.args.get("outlet"))
    return jsonify(boards=[{"outlet": x, "name": OUTLETS[x], "notes": kitchen.notes(p, x)} for x in (engine.place(p["ws"]).outlets if o == "all" else [o])])


@app.post("/api/handover")
def handover_note():
    """A recording, or JSON asking for the sample note."""
    p = me()
    if request.is_json:
        return jsonify(kitchen.handover(p, p["outlet"] or str(body().get("outlet") or "")))
    request.max_content_length = SLIP
    o, f = p["outlet"] or request.form.get("outlet") or "", request.files.get("audio")
    access.need(p, "handover.write", o)
    kind = (f.mimetype if f else "").split(";")[0].replace("video/", "audio/")
    if kind not in kitchen.AUDIO:
        raise Bad("Send a recording.")
    if not speech.ready():
        raise Bad("Voice isn't connected on this server.")
    if not spend("notes", 1, CAPS["slips"]) or not spend("notes:" + p["ws"], 1, 15):
        raise Bad("This demo has used its handover notes for today.", 429)
    return jsonify(kitchen.handover(p, o, f.read(), kind))


# ---------- Content Studio ----------

def studio_credit(p):
    """One credit is one brief written in every language, one recording made, or one spoken note written down. Listening again is free."""
    def pay():
        if not _ops_unlocked():
            raise Bad(LOCKED, 401)
        if not spend("studio:" + p["ws"], 1, max(1, CAPS["studio"] * 2 // 3)) or not spend("studio", 1, CAPS["studio"]):
            raise Bad("Content Studio has used its credits for today. Everything already recorded still plays.", 429)
    return pay


@app.get("/api/studio")
def studio_all():
    p = me()
    access.need(p, "studio.make")
    return jsonify(briefs=studio.look(p))


@app.post("/api/studio/<what>")
def studio_make(what):
    p = me()
    pay = studio_credit(p)
    if what == "clip":  # staff play what they were sent
        d = body()
        return Response(studio.clip(p, d.get("id"), d.get("lang") or p["lang"], pay), mimetype="audio/mpeg")
    access.need(p, "studio.make")
    if what == "write":
        return jsonify(studio.write(p, body(), pay))
    if what == "edit":
        d = body()
        return jsonify(studio.edit(p, d.get("id"), d.get("lang"), d.get("title"), d.get("lines"), pay))
    if what != "say":
        raise Bad("Not found.", 404)
    request.max_content_length = SLIP
    f = request.files.get("audio")
    kind = (f.mimetype if f else "").split(";")[0].replace("video/", "audio/")
    if kind not in kitchen.AUDIO:
        raise Bad("Send a recording.")
    if not speech.ready():
        raise Bad("Voice isn't connected on this server.")
    return jsonify(text=studio.hear(f.read(), kind, pay))


def whole(x):
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        raise Bad("Enter a number.")


# ---------- staff ----------

@app.post("/api/team")
def team():
    p, d = me(), body()
    access.need(p, "team.manage")
    if d.get("remove"):
        engine.remove_person(p, d["remove"])
        return jsonify(ok=True)
    if d.get("link"):  # a fresh sign-in link for someone already on the team
        x = db().one("select * from people where id=? and ws=? and active=1", d["link"], p["ws"])
        if not x or not access.can_manage(p, x["role"], x["outlet"]):
            raise access.Denied("team.manage", "You can't make a link for that person.")
        return invite(p, x)
    role = d.get("role")
    return invite(p, engine.add_person(p, d.get("name"), role, d.get("outlet"), d.get("lang"), num(d.get("pay")), d.get("skills") if isinstance(d.get("skills"), list) else []))


def spell_name(x):
    """Their name in their own letters, so the first call can say it properly."""
    own = speech.spell(x["name"], x["lang"], "en-IN")
    if own:
        db().run("update people set own=? where id=?", own, x["id"])


def site():
    return (os.environ.get("BOT_URL") or request.host_url).rstrip("/") + MOUNT


def drawn(link):
    import segno
    return segno.make(link, error="m").svg_data_uri(scale=6, border=2)


def invite(p, x):
    """A link that signs one person in, once, within a day."""
    code = secrets.token_urlsafe(16)
    db().put("invites", code=hashed(code), person=x["id"], ws=p["ws"], expires=time.time() + 86400)
    if x["lang"] != "en-IN" and speech.ready() and speech.script(x["own"]) != x["lang"] and x["name"] not in SPELT:
        threading.Thread(target=spell_name, args=(x,), daemon=True).start()
    link = f"{site()}/#join={code}"
    return jsonify(id=x["id"], link=link, name=x["name"], qr=drawn(link))


@app.post("/api/lang")
def set_lang():
    p, d = me(), body()
    if d.get("lang") not in LANGS:
        raise Bad("I don't speak that one yet.")
    db().run("update people set lang=? where id=?", d["lang"], p["id"])
    bump(p["ws"])
    return jsonify(ok=True)


@app.get("/api/push")
def push_key():
    me()
    return jsonify(key=push.keys()[1])


@app.post("/api/push")
def push_phone():
    p, d = me(), body()
    if d.get("off"):
        push.drop(p, d["off"])
    elif not push.add(p, d):
        raise Bad("This browser's notifications can't be used.")
    return jsonify(ok=True)


# ---------- pages ----------

@app.get("/api/voice")
def voice_open():
    return jsonify(open=speech.ready() and _ops_unlocked())


@app.get("/og.jpg")
def og_image():
    return send_from_directory(os.path.join(HERE, "static"), "og.jpg", mimetype="image/jpeg")


@app.get("/healthz")
def health():
    t = time.time()
    db().one("select 1 n")
    return jsonify(ok=True, voice=speech.ready(), data="postgres" if store.URL else "file", data_ms=round((time.time() - t) * 1000, 1))


MOUNT = "/shift-cover"
TEXT, _small = (".js", ".css", ".html", ".svg", ".webmanifest"), {}


def squeeze(p, r):
    """Text files go out compressed, about a third of the size. Each one is compressed once and kept."""
    if not p.endswith(TEXT) or r.status_code != 200:
        return
    r.vary.add("Accept-Encoding")
    if request.accept_encodings["gzip"] <= 0:
        return
    tag = r.get_etag()[0]
    if _small.get(p, ("",))[0] != tag:
        r.direct_passthrough = False
        _small[p] = tag, gzip.compress(r.get_data(), 9)
    r.direct_passthrough = False
    r.set_data(_small[p][1])
    r.set_etag(tag, weak=True)
    r.headers["Content-Encoding"] = "gzip"


PAGES = ("owner", "manager", "staff", "sign-in", "judges", "start", "demo", "intro", "schedule", "kitchen", "deliveries", "handover", "workflows", "studio", "pay", "calls", "team", "limits")


@app.get("/")
@app.get("/<path:p>")
def page(p="index.html"):
    if p.startswith("api/"):
        raise Bad("Not found.", 404)
    if p.split("/")[0] in PAGES:
        p = "index.html"
    r = send_from_directory(os.path.join(HERE, "static"), p)
    # Built files carry a fingerprint in their name, so they can be kept for good.
    r.headers["Cache-Control"] = "public, max-age=31536000, immutable" if p.startswith("assets/") else "no-cache"
    if p == "index.html" and ALONE and r.status_code == 200:
        r.direct_passthrough = False
        r.set_data(r.get_data().replace(b"<html ", b"<html data-alone ", 1))
    squeeze(p, r)
    return r


def mounted(environ, start_response):
    """The built app asks for everything under MOUNT. This serves it there, and sends older links on to it."""
    path = environ.get("PATH_INFO") or "/"
    if path == MOUNT or path.startswith(MOUNT + "/"):
        return _inner({**environ, "PATH_INFO": path[len(MOUNT):] or "/"}, start_response)
    if path == "/" or path.strip("/").split("/")[0] in PAGES:
        q = environ.get("QUERY_STRING")
        start_response("302 Found", [("Location", MOUNT + path + (f"?{q}" if q else "")), ("Cache-Control", "no-store"), ("Content-Length", "0")])
        return [b""]
    return _inner(environ, start_response)


_inner, app.wsgi_app = app.wsgi_app, mounted


# ---------- the clock ----------

KEEP_DAYS = 7


def clean():
    for w in db().rows("select id from ws where demo=1 and seen<?", time.time() - KEEP_DAYS * 86400):  # only samples: a real restaurant is kept
        accounts.wipe(w["id"])
    db().run("delete from tries where until<?", time.time())


def clock():
    n = 0
    while True:
        time.sleep(2)
        try:
            for w in db().rows("select id from ws where seen>? or demo=0 or id in (select ws from push)", time.time() - 7200):
                engine.tick(w["id"])
            push.again()
            if n % 1800 == 0:
                clean()
            n += 1
        except Exception as e:
            print("clock", type(e).__name__, e, flush=True)


def start():
    push.start()
    if not store.URL:
        threading.Thread(target=clock, daemon=True).start()
    return app


if __name__ == "__main__":
    start().run(host="127.0.0.1", port=int(os.environ.get("PORT", 8090)), threaded=True)

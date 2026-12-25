"""The web server. Every request is tied to one signed-in person; the browser never says what role it has."""
import collections
import json
import os
import re
import secrets
import threading
import time

from flask import Flask, Response, jsonify, request, send_from_directory

from . import access, booking, engine, speech, talk, view
from .config import DISHES, LANGS, OUTLETS
from .store import bump, db, hashed, new_id, new_session, spend, who

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=None)
app.json.sort_keys = False
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
CAPS = {"day": int(os.environ.get("BOT_CAP_DAY", 1500)), "ws": int(os.environ.get("BOT_CAP_WS", 200)), "ip": int(os.environ.get("BOT_CAP_IP", 60))}
VOICE, VLOCK = collections.OrderedDict(), threading.Lock()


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


@app.errorhandler(speech.SpeechError)
def _speech(e):
    return jsonify(error=str(e)), 502


@app.errorhandler(404)
def _lost(e):
    return jsonify(error="Not found."), 404


@app.errorhandler(413)
def _big(e):
    return jsonify(error="That recording is too long. Keep it under 25 seconds."), 413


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
    return r


def me():
    p = who((request.headers.get("Authorization") or "").removeprefix("Bearer ").strip())
    if not p:
        raise Bad("Please sign in again.", 401)
    request.person = p
    return p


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
    return given if given in OUTLETS or given == "all" else "all"


def meter(ws):
    if not spend("all", 1, CAPS["day"]) or not spend("ws:" + ws, 1, CAPS["ws"]):
        raise Bad("This demo has used up its messages for today. Buttons still work.", 429)


def listen(ws):
    """Text from the request, or from the recording in it."""
    meter(ws)
    f = request.files.get("audio")
    if not f:
        return (body().get("text") or "")[:500], None
    raw = f.read()
    if len(raw) < 800:
        raise Bad("That was too short. Hold the button while you talk.")
    kind = (f.mimetype or "audio/webm").split(";")[0]
    ext = {"audio/webm": "webm", "audio/mp4": "m4a", "audio/ogg": "ogg", "audio/wav": "wav", "audio/x-wav": "wav", "audio/mpeg": "mp3", "video/webm": "webm"}.get(kind)
    if not ext:
        raise Bad("I can't read that kind of recording.")
    text, lang = speech.hear(raw, "note." + ext, "audio/webm" if kind == "video/webm" else kind)
    if not text:
        raise Bad("I didn't hear anything. Move closer and try again.")
    return text, lang


def voice(text, lang):
    """A ticket for spoken audio. Only sentences this server wrote can be spoken with our key."""
    if not text or not speech.ready():
        return None
    k = secrets.token_urlsafe(12)
    with VLOCK:
        VOICE[k] = (text, lang, None)
        while len(VOICE) > 600:
            VOICE.popitem(last=False)
    return k


# ---------- sign in ----------

@app.post("/api/demo")
def demo():
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "?").split(",")[0].strip()  # a soft limit; BOT_CAP_DAY is the hard one
    if not spend("ip:" + hashed(ip)[:16], 1, CAPS["ip"]):
        raise Bad("Too many new demos from this network today.", 429)
    ws = engine.create_demo()
    ppl = db().rows("select * from people where ws=? order by rowid", ws)
    return jsonify(people=[{"key": p["id"].split(".")[1], "name": p["name"], "role": p["role"], "role_name": access.ROLES[p["role"]],
                            "outlet": OUTLETS[p["outlet"]]["name"] if p["outlet"] else "All outlets", "token": new_session(p)} for p in ppl],
                   public=db().one("select public from ws where id=?", ws)["public"], order=db().one("select track from orders where ws=? and code='Table R4'", ws)["track"])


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
        engine.log(p["ws"], p["outlet"], p, "Joined on a phone")
        bump(p["ws"])
        return jsonify(token=new_session(p), name=p["name"])


# ---------- the app ----------

@app.get("/api/state")
def state():
    p = me()
    w = db().one("select rev,seen from ws where id=?", p["ws"])
    if time.time() - w["seen"] > 60:
        db().run("update ws set seen=? where id=?", time.time(), p["ws"])
    if request.args.get("rev") == str(w["rev"]):
        return "", 204
    return jsonify(view.state(p, outlet_of(p, request.args.get("outlet"))))


@app.post("/api/say")
def say():
    p = me()
    t0 = time.time()
    text, lang = listen(p["ws"])
    d = request.form if request.files else body()
    choice = d.get("choice")
    r = talk.turn(p, outlet_of(p, d.get("outlet")), text, lang, (str(d.get("rid"))[:40] if d.get("rid") else None), choice)
    return jsonify(heard=text, text=r["text"], lang=r["lang"], voice=voice(r["text"], r["lang"]), ms=int((time.time() - t0) * 1000))


@app.post("/api/do")
def do():
    p, d = me(), body()
    kind, i = d.get("kind"), str(d.get("id") or "")
    if kind == "choice":
        r = talk.turn(p, outlet_of(p, d.get("outlet")), "", choice=d.get("choice"))
        return jsonify(text=r["text"], lang=r["lang"], voice=voice(r["text"], r["lang"]))
    if kind == "report":
        o = outlet_of(p, d.get("outlet"))
        if o == "all" or d.get("action") not in ("finished", "back", "low") or (d.get("item") not in DISHES and d.get("item") not in engine.ITEMS):
            raise Bad("Pick an outlet and a dish first.")
        try:
            r = engine.report(p, o, d["action"], d["item"], int(d["left"]) if str(d.get("left") or "").isdigit() and int(d["left"]) <= 200 else None)
        except engine.Ask as q:
            raise engine.Refuse(q.text)
    elif kind == "undo":
        r = engine.undo(p, i)
    elif kind == "task":
        r = engine.task_done(p, i)
    elif kind == "order":
        r = engine.order_fix(p, i, d.get("how"), d.get("to"))
    elif kind == "draft":
        r = engine.draft_act(p, i, "approve" if d.get("how") == "approve" else "drop")
    elif kind == "check":
        r = engine.check_answer(p, i, bool(d.get("finished")))
    elif kind == "rule":
        r = engine.rule_act(p, i, bool(d.get("on")))
    elif kind == "set_rule":
        rid, _ = engine.propose_rule(p, {"kind": d.get("rule"), "value": d.get("value")}, "Set by hand")
        r = engine.rule_act(p, rid, True)
    elif kind == "asked":
        o = outlet_of(p, d.get("outlet"))
        access.need(p, "demand.note", None if o == "all" else o)
        if o == "all" or not engine.asked(p["ws"], o, d.get("item"), new_id(), "staff"):
            raise engine.Refuse("That dish is available.")
        r = {"kind": "noted"}
    elif kind == "called":
        x = db().one("select * from bookings where id=? and ws=? and state='call'", i, p["ws"])
        if not x:
            raise engine.Refuse("That's already done.")
        access.need(p, "booking.view", x["outlet"])
        db().run("update bookings set state='called' where id=?", i)
        engine.log(p["ws"], x["outlet"], p, f"Called {x['name']} back")
        bump(p["ws"])
        r = {"kind": "called"}
    else:
        raise Bad("I don't know that button.")
    said = talk.speak_result(r, p["lang"]) if r["kind"] in talk.SAY else ""
    return jsonify(result=r, text=said, lang=p["lang"], voice=voice(said, p["lang"]))


@app.get("/api/voice/<k>")
def get_voice(k):
    v = VOICE.get(k)
    if not v:
        raise Bad("Gone.", 404)
    text, lang, audio = v
    if audio is None:
        audio = speech.speak(text, lang)
        with VLOCK:
            VOICE[k] = (text, lang, audio)
    return Response(audio, mimetype="audio/mpeg")


# ---------- staff ----------

@app.post("/api/team")
def team():
    p, d = me(), body()
    access.need(p, "team.manage")
    if d.get("remove"):
        x = db().one("select * from people where id=? and ws=? and active=1", d["remove"], p["ws"])
        if not x or x["id"] == p["id"] or not access.can_manage(p, x["role"], x["outlet"]):
            raise access.Denied("team.manage", "You can't remove that person.")
        with db().tx():
            db().run("update people set active=0 where id=?", x["id"])
            db().run("delete from sessions where person=?", x["id"])
            engine.log(p["ws"], x["outlet"], p, f"Removed {x['name']}")
            bump(p["ws"])
        return jsonify(ok=True)
    name, role = " ".join(str(d.get("name") or "").split())[:40], d.get("role")
    outlet = None if role == "owner" else (p["outlet"] or d.get("outlet"))
    if not name or role not in access.ROLES or (role != "owner" and outlet not in OUTLETS):
        raise Bad("Give a name, a role and an outlet.")
    if not access.can_manage(p, role, outlet):
        raise access.Denied("team.manage", "Only the owner can add a manager or an owner.")
    code, pid = secrets.token_urlsafe(16), new_id()
    with db().tx():
        if db().one("select count(*) n from people where ws=? and active=1", p["ws"])["n"] >= 40:
            raise Bad("This demo is limited to 40 people.")
        db().put("people", id=pid, ws=p["ws"], name=name, role=role, outlet=outlet, lang=d.get("lang") if d.get("lang") in LANGS else "en-IN", invited_by=p["id"])
        db().put("invites", code=hashed(code), person=pid, ws=p["ws"], expires=time.time() + 86400)
        engine.log(p["ws"], outlet, p, f"Invited {name} as {access.ROLES[role]}")
        bump(p["ws"])
    import segno
    base = (os.environ.get("BOT_URL") or request.host_url).rstrip("/")
    link = f"{base}/#join={code}"
    return jsonify(link=link, name=name, qr=segno.make(link, error="m").svg_data_uri(scale=6, border=2))


@app.post("/api/lang")
def set_lang():
    p, d = me(), body()
    if d.get("lang") not in LANGS:
        raise Bad("I don't speak that one yet.")
    db().run("update people set lang=? where id=?", d["lang"], p["id"])
    bump(p["ws"])
    return jsonify(ok=True)


# ---------- customers: the online menu, their own order and bookings ----------

def place():
    d = request.args if request.method == "GET" else body()
    w = db().one("select * from ws where public=?", str(d.get("r") or ""))
    if not w:
        raise Bad("This link has expired. Ask the restaurant for a new one.", 404)
    return w["id"], d.get("outlet") if d.get("outlet") in OUTLETS else "indiranagar", d


@app.get("/api/menu")
def public_menu():
    ws, o, _ = place()
    return jsonify(view.public_menu(ws, o))


@app.post("/api/order")
def order():
    ws, o, d = place()
    lines = {}
    for x in (d.get("lines") if isinstance(d.get("lines"), list) else [])[:12]:
        if not (isinstance(x, list) and len(x) == 2 and x[0] in DISHES and isinstance(x[1], int) and 1 <= x[1] <= 20):
            raise Bad("Something in that order isn't right. Please check it.")
        lines[x[0]] = lines.get(x[0], 0) + x[1]
    if not lines or max(lines.values()) > 20:
        raise Bad("Add something to your order first.")
    name, table = " ".join(str(d.get("name") or "").split())[:30], str(d.get("table") or "")
    if not name:
        raise Bad("Please add your name.")
    if table and table not in OUTLETS[o]["tables"]:
        raise Bad("I can't find that table.")
    if db().one("select count(*) n from orders where ws=?", ws)["n"] > 120:
        raise Bad("That's enough orders for one demo.", 429)
    n = db().one("select count(*) n from orders where ws=? and channel='online'", ws)["n"] + 101
    return jsonify(track=engine.place_order(ws, o, "table" if table else "online", f"Table {table}" if table else f"Online {n}", name, [[k, v] for k, v in lines.items()]))


@app.post("/api/wanted")
def wanted():
    """A customer tapped a dish that's finished."""
    ws, o, d = place()
    if not re.fullmatch(r"[\w-]{8,40}", str(d.get("who") or "")) or db().one("select count(*) n from asks where ws=?", ws)["n"] > 500:
        raise Bad("Bad request.")
    engine.asked(ws, o, d.get("dish"), d["who"], "online menu")
    return jsonify(ok=True)


def tracked(track):
    x = db().one("select * from orders where track=?", track)
    if not x:
        raise Bad("This order link has expired.", 404)
    return x


@app.get("/api/order/<track>")
def order_state(track):
    x = tracked(track)
    return jsonify({**view.tracked(x), "r": db().one("select public from ws where id=?", x["ws"])["public"]})


@app.post("/api/order/<track>")
def order_choose(track):
    d = body()
    tracked(track)
    engine.guest_fix(track, d.get("how"), d.get("to"))
    return order_state(track)


@app.post("/api/guest/start")
def guest_start():
    ws, o, _ = place()
    if db().one("select count(*) n from guests where ws=?", ws)["n"] > 60:
        raise Bad("Too many guest chats in this demo.", 429)
    g, hello = secrets.token_urlsafe(16), [{"who": "bot", "text": "Hello, this is Spice Courtyard. I can book you a table, or tell you what's available tonight."}]
    db().put("guests", id=g, ws=ws, outlet=o, slots="{}", log=json.dumps(hello), at=time.time())
    return jsonify(chat=g, log=hello)


@app.post("/api/guest/say")
def guest_say():
    ws, _, d = place()
    choice = d.get("choice")
    text, lang = ("", None) if choice is not None else listen(ws)
    r = booking.turn(ws, str(d.get("chat") or ""), text, lang, int(choice) if choice is not None else None)
    return jsonify(heard=text, voice=voice(r["text"], r["lang"]), **r)


# ---------- pages ----------

@app.get("/healthz")
def health():
    return jsonify(ok=True, voice=speech.ready())


PAGES = ("menu", "order", "book", "demo", "stock", "ask", "team")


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
    return r


# ---------- the clock ----------

KEEP_DAYS = 7
TABLES = ("people", "sessions", "invites", "stops", "listings", "tasks", "orders", "asks", "drafts", "checks", "rule_drafts", "bookings", "guests", "messages", "pending", "log")


def clean():
    for w in db().rows("select id from ws where seen<?", time.time() - KEEP_DAYS * 86400):
        with db().tx():
            for t in TABLES:
                db().run(f"delete from {t} where ws=?", w["id"])
            db().run("delete from ws where id=?", w["id"])


def clock():
    n = 0
    while True:
        time.sleep(3)
        try:
            for w in db().rows("select id from ws where seen>?", time.time() - 7200):
                engine.tick(w["id"])
            if n % 1200 == 0:
                clean()
            n += 1
        except Exception as e:
            print("clock", type(e).__name__, e, flush=True)


def start():
    threading.Thread(target=clock, daemon=True).start()
    return app


if __name__ == "__main__":
    start().run(host="127.0.0.1", port=int(os.environ.get("PORT", 8090)), threaded=True)

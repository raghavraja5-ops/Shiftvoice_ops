"""ShiftVoice OS web app: ops board UI + Loop 1 / Loop 3 APIs.

Local:
    python3 app.py            # http://127.0.0.1:8765

Published host loads the Flask `app` object. SARVAM_API_KEY enables live Sarvam
calls; without it the app boots in demo/sample mode. Telegram starts only when a
bot token is present and this process is the long-running local server.
"""
import base64
import hmac
import json
import os
import sys
import threading
import time
import traceback
from collections import defaultdict, deque

from flask import Flask, Response, make_response, redirect, request

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(HERE, "shiftvoice")
if PKG not in sys.path:
    sys.path.insert(0, PKG)

import auth  # noqa: E402
import correction  # noqa: E402
import demo  # noqa: E402
import languages  # noqa: E402
import loops  # noqa: E402
import persist  # noqa: E402
import policy  # noqa: E402
import sarvam  # noqa: E402
import dictate  # noqa: E402
import voice_ack  # noqa: E402
import shift_cover  # noqa: E402
import state  # noqa: E402
import stockin  # noqa: E402
import telegram_bot  # noqa: E402

HOST = os.environ.get("SHIFTVOICE_HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT") or os.environ.get("SHIFTVOICE_PORT") or "8765")
MAX_UPLOAD = 15 * 1024 * 1024
MAX_TEXT = 2000
STATIC_DIR = os.path.join(PKG, "static")
FIXTURE_DIR = os.path.join(PKG, "fixtures")

AUDIO_TYPES = {
    ".webm": "audio/webm", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg",
    ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".mp4": "audio/mp4",
}
SLIP_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".pdf": "application/pdf",
    ".webp": "image/webp",
}

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD

_rate_lock = threading.Lock()
_rate_hits = defaultdict(deque)
RATE_WINDOW_S = 60
RATE_LIMITS = {
    "loop": 80,
    "paid": 12,
    "reset": 10,
    "ping": 10,
    "unlock": 8,
    "read": 120,
}
# Shared across callers and published instances so one flood cannot spend the live voice key.
GLOBAL_RATE_LIMITS = {
    "loop": 120,
    "paid": 12,
    "read": 240,
}
GLOBAL_HOUR_LIMITS = {
    "loop": 400,
    "paid": 40,
    "read": 2000,
}


def guess_audio(filename, ctype):
    ext = os.path.splitext(filename or "")[1].lower()
    if ext in AUDIO_TYPES:
        return ext, AUDIO_TYPES[ext]
    if ctype:
        base = ctype.split(";")[0].strip()
        for e, t in AUDIO_TYPES.items():
            if t == base:
                return e, t
        if base.startswith("audio/") or base.startswith("video/"):
            return ".webm", base
    return ".webm", "audio/webm"


def _client_ip():
    forwarded = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    return forwarded or (request.remote_addr or "unknown")


def _env_limit(name, default):
    override = (os.environ.get(name) or "").strip()
    return int(override) if override.isdigit() else default


def _rate_ok(bucket):
    limit = _env_limit("SHIFTVOICE_RATE_" + bucket.upper(), RATE_LIMITS[bucket])
    now = time.time()
    session = (request.headers.get("X-ShiftVoice-Session") or request.cookies.get("shiftvoice_judge") or "")[:64]
    key = (bucket, _client_ip(), session)
    with _rate_lock:
        q = _rate_hits[key]
        while q and now - q[0] > RATE_WINDOW_S:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


def _global_rate_ok(bucket):
    minute_default = GLOBAL_RATE_LIMITS.get(bucket)
    hour_default = GLOBAL_HOUR_LIMITS.get(bucket)
    if minute_default is None:
        return True
    minute_limit = _env_limit("SHIFTVOICE_RATE_" + bucket.upper() + "_GLOBAL", minute_default)
    hour_limit = _env_limit("SHIFTVOICE_RATE_" + bucket.upper() + "_HOUR", hour_default)
    if not persist.allow_quota(bucket + ":60", RATE_WINDOW_S, minute_limit):
        return False
    if hour_limit and not persist.allow_quota(bucket + ":3600", 3600, hour_limit):
        return False
    return True


def _json(payload, code=200):
    body = json.dumps(payload, ensure_ascii=False)
    return Response(body, status=code, mimetype="application/json; charset=utf-8",
                    headers={"Cache-Control": "no-store"})


def _clip(text):
    text = (text or "").strip()
    if len(text) > MAX_TEXT:
        raise ValueError("text is too long")
    return text


def _ensure_state():
    persist.pull()
    state.init()


def _save_state():
    persist.push()


def _request_secure():
    proto = (request.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
    return bool(request.is_secure or proto == "https")


def _cookie_write_allowed():
    site = (request.headers.get("Sec-Fetch-Site") or "").strip().lower()
    if site in ("same-origin", "none"):
        return True
    if site:
        return False
    origin = (request.headers.get("Origin") or "").strip()
    return bool(origin) and origin.lower() != "null"


def _ops_unlocked():
    if not auth.configured():
        return False
    header = request.headers.get(auth.HEADER) or ""
    if header and auth.passcode_matches(header):
        return True
    token = request.cookies.get(auth.COOKIE) or ""
    return bool(token) and auth.session_valid(token) and _cookie_write_allowed()


def _require_ops():
    if _ops_unlocked():
        return None
    return _json({"error": "unauthorized"}, 401)


def _judge_gate(bucket="loop"):
    denied = _require_ops()
    if denied:
        return denied
    if not _rate_ok(bucket) or not _global_rate_ok(bucket):
        return _json({"error": "rate limit exceeded"}, 429)
    return None


def _read_gate():
    if not _rate_ok("read") or not _global_rate_ok("read"):
        return _json({"error": "rate limit exceeded"}, 429)
    return None


def _paid_gate(has_audio):
    if has_audio or demo.live_mode():
        if not _rate_ok("paid") or not _global_rate_ok("paid"):
            return _json({"error": "rate limit exceeded"}, 429)
    return None


def _telegram_delivery(text):
    try:
        return telegram_bot.notify_allowed(text)
    except Exception:
        return {"status": "Draft / Local Mode", "sent": 0}


def api_catalog():
    return {
        "name": "ShiftVoice OS",
        "brand": "ShiftVoice OS",
        "mode": "live" if demo.live_mode() else "demo",
        "endpoints": [
            {"method": "GET", "path": "/api/health", "about": "Liveness, Sarvam mode, Telegram status, model names"},
            {"method": "GET", "path": "/api/docs", "about": "This endpoint list"},
            {"method": "GET", "path": "/api/state", "about": "Shared ops board snapshot"},
            {"method": "GET", "path": "/api/pos", "about": "Dummy POS lines and recent feed events"},
            {"method": "POST", "path": "/api/auth/unlock", "about": "Unlock board actions with the ops passcode"},
            {"method": "POST", "path": "/api/auth/lock", "about": "Clear the ops unlock cookie"},
            {"method": "GET", "path": "/api/auth/status", "about": "Whether the ops passcode is configured and whether this browser is unlocked"},
            {"method": "POST", "path": "/api/reset", "about": "Admin reload of seed-data.json. Requires the ops passcode."},
            {"method": "POST", "path": "/api/loop1", "about": "Ops voice note: multipart field audio, or JSON {transcript}. Requires Judge Mode passcode. Rate limited. Delivery corrections and mid-note undo are detected automatically."},
            {"method": "POST", "path": "/api/loop1/correct", "about": "Live delivery correction. Rate limited."},
            {"method": "POST", "path": "/api/loop1/midnote", "about": "Mid-note undo-and-replace demo. Rate limited."},
            {"method": "POST", "path": "/api/loop3", "about": "Founder brief: multipart field audio, or JSON {question, language}. Rate limited."},
            {"method": "POST", "path": "/api/loop2", "about": "Diner call turn with streaming first-audio chunks. Rate limited."},
            {"method": "POST", "path": "/api/loop2/stream", "about": "Server-sent Loop 2 audio chunks. First sentence is spoken before later sentences. Rate limited."},
            {"method": "POST", "path": "/api/loop2/demo", "about": "One Try-to-Break-It demo turn (1, 2, or 3). Rate limited."},
            {"method": "POST", "path": "/api/loop2/barge-in", "about": "Cancel queued Loop 2 audio and log BARGE-IN with latency ms."},
            {"method": "POST", "path": "/api/judge/guided", "about": "60-second guided Loop 1 to Loop 2 domino. Rate limited."},
            {"method": "POST", "path": "/api/waitlist/notify", "about": "Draft a local-language waitlist notification. Draft only, never auto-sent."},
            {"method": "POST", "path": "/api/sarvam/ping", "about": "Live Sarvam chat ping, or demo status when the key is unset. Rate limited."},
            {"method": "POST", "path": "/api/telegram/webhook", "about": "Telegram webhook: only chat IDs in TELEGRAM_ALLOWED_CHAT_IDS can run Loop 1"},
            {"method": "GET", "path": "/api/telegram/chats", "about": "Read-only Telegram status: configured or not, and how many chat IDs are allowlisted"},
            {"method": "GET", "path": "/api/languages", "about": "Supported Sarvam Indian languages plus English"},
            {"method": "POST", "path": "/api/restock/translate", "about": "Translate supplier restock drafts into the chosen Indian language"},
            {"method": "POST", "path": "/api/translate", "about": "Translate supplier restock drafts into the chosen Indian language"},
            {"method": "POST", "path": "/api/stockin/scan", "about": "Scan a kitchen delivery slip with Document AI and update stock"},
            {"method": "POST", "path": "/api/scan-slip", "about": "Scan a kitchen delivery slip with Document AI and update stock"},
            {"method": "POST", "path": "/api/prism-triage", "about": "Sarvam Prism decision triage for a floor note. Requires Judge Mode passcode."},
            {"method": "POST", "path": "/api/voice-agent/shift-cover", "about": "Shift Cover Auto-Caller. Requires Judge Mode passcode."},
            {"method": "GET", "path": "/api/voice-agent/shift-cover", "about": "Current Shift Cover board. Requires Judge Mode passcode."},
            {"method": "GET", "path": "/api/voice-agent/payroll.csv", "about": "Export Payroll CSV. Requires Judge Mode passcode."},
            {"method": "GET", "path": "/fixtures/<name>", "about": "Day 1 demo audio fixtures and the sample delivery slip"},
        ],
        "examples": {
            "reset": "curl -X POST $BASE/api/reset",
            "loop1_text": "curl -X POST $BASE/api/loop1 -H 'Content-Type: application/json' -d '{\"transcript\":\"Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, Mutton Biryani khatam, Paneer 3 kg bacha hai.\"}'",
            "loop1_audio": "curl -X POST $BASE/api/loop1 -F audio=@shiftvoice/fixtures/loop1_demo_browser.webm -F source=browser_mic",
            "loop1_correct": "curl -X POST $BASE/api/loop1/correct -H 'Content-Type: application/json' -d '{\"transcript\":\"Do nahi, ek damaged hai\"}'",
            "loop3_audio": "curl -X POST $BASE/api/loop3 -F audio=@shiftvoice/fixtures/loop3_question_browser.webm -F source=browser_mic",
            "loop2_turn": "curl -X POST $BASE/api/loop2 -H 'Content-Type: application/json' -d '{\"transcript\":\"Indiranagar rooftop 8 PM table for 10 chahiye, aur Mutton Biryani confirm karo.\"}'",
        },
    }


# ---------------- HTTP ----------------

@app.before_request
def _boot_state():
    if request.path.startswith("/api/") or request.path in ("/", "/index.html", "/console"):
        try:
            _ensure_state()
            if telegram_bot.telegram_token() and telegram_bot.published_host():
                telegram_bot.ensure_webhook()
        except Exception:
            traceback.print_exc()


@app.get("/")
@app.get("/index.html")
def index():
    return redirect("/shift-cover", code=302)


@app.get("/console")
def console():
    with open(os.path.join(STATIC_DIR, "index.html"), "rb") as f:
        html = f.read()
    return Response(html, mimetype="text/html; charset=utf-8", headers={"Cache-Control": "no-store"})


@app.get("/favicon.ico")
def favicon():
    return Response(status=204)


@app.get("/sandbox.js")
def sandbox_js():
    path = os.path.join(STATIC_DIR, "sandbox.js")
    with open(path, "rb") as f:
        data = f.read()
    return Response(data, mimetype="application/javascript; charset=utf-8", headers={"Cache-Control": "no-store"})


SHIFT_COVER_STATIC = os.path.join(HERE, "bot", "static")
SHIFT_COVER_PAGES = {"owner", "manager", "staff", "sign-in", "judges", "start", "demo", "intro", "schedule", "kitchen", "deliveries", "handover", "workflows", "pay", "calls", "team", "limits"}


def _shift_cover_file(name):
    safe = os.path.normpath(name).lstrip("/")
    if safe.startswith(".."):
        return _json({"error": "not found"}, 404)
    path = os.path.join(SHIFT_COVER_STATIC, safe)
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        data = f.read()
    ext = os.path.splitext(safe)[1].lower()
    mime = {
        ".html": "text/html; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".woff2": "font/woff2",
        ".webmanifest": "application/manifest+json",
        ".mp3": "audio/mpeg",
    }.get(ext, "application/octet-stream")
    return Response(data, mimetype=mime, headers={"Cache-Control": "no-store"})


@app.get("/shift-cover")
@app.get("/shift-cover/")
@app.get("/shift-cover/<path:name>")
def shift_cover_page(name="index.html"):
    if name.startswith("api/"):
        return _json({"error": "not found"}, 404)
    first = name.split("/")[0]
    if name in ("", "index.html") or first in SHIFT_COVER_PAGES:
        served = _shift_cover_file("index.html")
    else:
        served = _shift_cover_file(name)
        if served is None and "." not in os.path.basename(name):
            served = _shift_cover_file("index.html")
    return served or _json({"error": "not found"}, 404)


_BOT_STARTED = False


def _forward_shift_cover_api(rest):
    global _BOT_STARTED
    from bot import server as bot_server
    if not _BOT_STARTED:
        bot_server.start()
        _BOT_STARTED = True
    environ = dict(request.environ)
    environ["PATH_INFO"] = "/api/" + rest
    captured = {}

    def start_response(status, headers, exc_info=None):
        captured["status"] = status
        captured["headers"] = headers

    body = b"".join(bot_server.app(environ, start_response))
    status = int(str(captured.get("status") or "500").split()[0])
    response = Response(body, status=status)
    for key, value in captured.get("headers") or []:
        if key.lower() != "content-length":
            response.headers[key] = value
    return response


@app.route("/shift-cover/api/", defaults={"rest": ""}, methods=["GET", "POST"])
@app.route("/shift-cover/api/<path:rest>", methods=["GET", "POST"])
def shift_cover_api(rest):
    return _forward_shift_cover_api(rest)


@app.route("/api/live", methods=["GET", "POST"])
def api_live_gate():
    denied = _require_ops()
    if denied:
        return denied
    return _json({"error": "live voice uses the Shift Cover websocket"}, 426)


@app.post("/api/dictate/handover")
def api_dictate_handover():
    try:
        fields, files = _payload()
        sandbox = str(fields.get("sandbox") or request.args.get("sandbox") or "").lower() in ("1", "true", "yes")
        if sandbox:
            unlocked = _ops_unlocked()
            if not unlocked:
                denied = _read_gate()
                if denied:
                    return denied
            result = dictate.sandbox_replay(persist=unlocked)
            if unlocked:
                _save_state()
            return _json(result)
        denied = _judge_gate("loop")
        if denied:
            return denied
        audio = None
        filename = "handover.webm"
        content_type = "audio/webm"
        if "audio" in files and files["audio"]["data"]:
            uploaded = files["audio"]
            if len(uploaded["data"]) > MAX_UPLOAD:
                raise ValueError("upload too large")
            ext, content_type = guess_audio(uploaded["filename"], uploaded["content_type"])
            filename = "handover" + ext
            audio = uploaded["data"]
        gate = _paid_gate(bool(audio) or demo.live_mode())
        if gate:
            return gate
        transcript = _clip(fields.get("transcript") or fields.get("text") or "")
        result = dictate.live_handover(
            audio=audio, filename=filename, content_type=content_type,
            transcript=transcript or None, language=fields.get("language"),
        )
        _save_state()
        return _json(result)
    except demo.DemoModeError as e:
        return _json({"error": str(e)}, 400)
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except sarvam.SarvamError as e:
        return _json({"error": str(e), "live": False}, 502)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.get("/icon-192.png")
@app.get("/icon-512.png")
@app.get("/icon-maskable.png")
@app.get("/icon-180.png")
@app.get("/icon.svg")
def shift_cover_root_icon():
    name = request.path.lstrip("/")
    served = _shift_cover_file(name)
    return served or _json({"error": "not found"}, 404)


@app.get("/og.jpg")
def og_image():
    path = os.path.join(STATIC_DIR, "og.jpg")
    if not os.path.isfile(path):
        return _json({"error": "not found"}, 404)
    with open(path, "rb") as f:
        data = f.read()
    return Response(data, mimetype="image/jpeg", headers={"Cache-Control": "public, max-age=3600"})


@app.get("/api/state")
def api_state():
    denied = _read_gate()
    if denied:
        return denied
    return _json(state.snapshot())


@app.get("/api/health")
def api_health():
    return _json({
        "ok": True,
        "brand": "ShiftVoice OS",
        "platform": "ShiftVoice OS",
        "sample_outlets": ["Erode Mess", "Delhi Dhaba", "Spice Courtyard"],
        "routes": {"/": "/shift-cover", "/console": "Full multi-outlet ops board"},
        "live_ttfa_ms": voice_ack.latest_ttfa_ms(),
        "ack_cached": True,
        "mode": "live" if demo.live_mode() else "demo",
        "sarvam_key_present": demo.live_mode(),
        "telegram": {**telegram_bot.status, **telegram_bot.allowlist_status(),
                     "enabled": telegram_bot.allowlist_status().get("enabled"),
                     "webhook_ready": telegram_bot.allowlist_status().get("webhook_ready")},
        "judge_mode": "passcode",
        "admin_reset": "passcode",
        "models": {"stt": sarvam.STT_MODEL, "llm_extract": sarvam.LLM_EXTRACT_MODEL,
                   "llm_brief": sarvam.LLM_BRIEF_MODEL, "tts": sarvam.TTS_MODEL,
                   "translate": sarvam.TRANSLATE_MODEL, "document_ai": sarvam.DOC_AI_MODEL,
                   "prism": sarvam.PRISM_MODEL,
                   "voice_agents": "saaras:v4 + sarvam-105b-conversations + bulbul:v4-flash + mayura:v1"},
        "prism_ready": demo.live_mode(),
        "languages": languages.catalog(),
        "state_db": "sqlite",
        "shared_persist": "postgres" if persist.enabled() else "sqlite-local",
        "loop2": "live diner reservation and negotiation",
        "docs": "/api/docs",
    })


@app.get("/api/docs")
def api_docs():
    return _json(api_catalog())


@app.get("/api/pos")
def api_pos():
    denied = _read_gate()
    if denied:
        return denied
    return _json({"lines": state.rows("SELECT * FROM mock_pos_sales"),
                  "recent_feed": state.rows("SELECT * FROM pos_feed ORDER BY seq DESC LIMIT 20")})


@app.get("/fixtures/<name>")
def fixtures(name):
    safe = os.path.basename(name)
    fp = os.path.join(FIXTURE_DIR, safe)
    if not os.path.isfile(fp):
        return _json({"error": "not found"}, 404)
    ext = os.path.splitext(safe)[1].lower()
    if ext in SLIP_TYPES:
        ct = SLIP_TYPES[ext]
    else:
        _ext, ct = guess_audio(safe, None)
    with open(fp, "rb") as f:
        data = f.read()
    return Response(data, mimetype=ct, headers={"Cache-Control": "no-store"})


def _payload():
    if request.content_length and request.content_length > MAX_UPLOAD:
        raise ValueError("upload too large")
    ctype = request.content_type or ""
    if ctype.startswith("multipart/form-data"):
        fields = {k: request.form.get(k) for k in request.form}
        files = {}
        for k, f in request.files.items():
            files[k] = {"filename": f.filename, "content_type": f.mimetype, "data": f.read()}
        return fields, files
    raw = request.get_data(cache=False) or b""
    if raw:
        try:
            return json.loads(raw.decode("utf-8")), {}
        except Exception:
            return {"text": raw.decode("utf-8", "replace")}, {}
    return {}, {}


@app.get("/api/telegram/chats")
def api_telegram_chats():
    return _json(telegram_bot.allowlist_status())


@app.post("/api/telegram/register")
def api_telegram_register():
    denied = _require_ops()
    if denied:
        return denied
    ok = telegram_bot.ensure_webhook(force=True)
    payload = telegram_bot.allowlist_status()
    payload["ok"] = ok
    payload["webhook_url"] = telegram_bot.status.get("webhook_url")
    return _json(payload, 200 if ok else 502)


@app.post("/api/telegram/webhook")
def api_telegram_webhook():
    if not telegram_bot.telegram_token():
        return _json({"ok": False, "error": "telegram disabled"}, 503)
    expected = telegram_bot.webhook_secret() or ""
    got = request.headers.get("X-Telegram-Bot-Api-Secret-Token") or ""
    if not expected or len(got) != len(expected) or not hmac.compare_digest(got, expected):
        return _json({"ok": False, "error": "unauthorized"}, 401)
    if not _rate_ok("loop") or not _global_rate_ok("loop"):
        return _json({"error": "rate limit exceeded"}, 429)
    try:
        update = request.get_json(silent=True) or {}
        if not isinstance(update, dict):
            return _json({"ok": False, "error": "invalid update"}, 400)
        return _json(telegram_bot.handle_update(update))
    except Exception as e:
        traceback.print_exc()
        telegram_bot.status["last_error"] = type(e).__name__
        return _json({"ok": False, "error": "internal error"}, 500)


@app.get("/api/auth/status")
def api_auth_status():
    unlocked = False
    if auth.configured():
        token = request.cookies.get(auth.COOKIE) or ""
        unlocked = auth.session_valid(token)
    return _json({"unlocked": unlocked, "configured": auth.configured()})


@app.post("/api/auth/unlock")
def api_auth_unlock():
    if not _rate_ok("unlock"):
        return _json({"error": "rate limit exceeded"}, 429)
    if not auth.configured():
        return _json({"error": "unauthorized", "configured": False}, 401)
    try:
        fields, _files = _payload()
        submitted = fields.get("passcode") or ""
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    if not auth.passcode_matches(submitted):
        return _json({"error": "unauthorized"}, 401)
    response = make_response(_json({"unlocked": True, "configured": True}))
    response.set_cookie(auth.COOKIE, auth.issue_session(), **auth.cookie_kwargs(_request_secure()))
    return response


@app.post("/api/auth/lock")
def api_auth_lock():
    response = make_response(_json({"unlocked": False, "configured": auth.configured()}))
    response.set_cookie(auth.COOKIE, "", expires=0, httponly=True, samesite="Lax", secure=_request_secure(), path="/")
    return response


@app.post("/api/reset")
def api_reset():
    denied = _require_ops()
    if denied:
        return denied
    if not _rate_ok("reset"):
        return _json({"error": "rate limit exceeded"}, 429)
    snap = state.reset_state()
    _save_state()
    return _json(snap)


@app.post("/api/sarvam/ping")
def api_ping():
    denied = _judge_gate("ping")
    if denied:
        return denied
    if demo.live_mode():
        paid = _judge_gate("paid")
        if paid:
            return paid
    return _json(sarvam.ping())


@app.post("/api/loop1/correct")
def api_loop1_correct():
    denied = _judge_gate("loop")
    if denied:
        return denied
    try:
        fields, files = _payload()
        audio = None
        filename = "note.webm"
        ct = "audio/webm"
        if "audio" in files and files["audio"]["data"]:
            f = files["audio"]
            audio = f["data"]
            ext, ct = guess_audio(f["filename"], f["content_type"])
            filename = "upload" + ext
        source = fields.get("source") or ("browser_mic" if audio else "text")
        transcript = _clip(fields.get("transcript") or fields.get("text") or "")
        gate = _paid_gate(bool(audio))
        if gate:
            return gate
        res = correction.run_correction(audio=audio, filename=filename, content_type=ct,
                                        transcript=transcript or None, source=source)
        res["telegram"] = _telegram_delivery("Spice Courtyard delivery correction updated.")
        _save_state()
        return _json(res)
    except demo.DemoModeError as e:
        return _json({"error": str(e)}, 400)
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except sarvam.SarvamError as e:
        return _json({"error": str(e)}, 502)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.post("/api/loop1")
@app.post("/api/loop3")
@app.post("/api/loop1/midnote")
def api_loop():
    denied = _judge_gate("loop")
    if denied:
        return denied
    path = request.path
    try:
        fields, files = _payload()
        audio = None
        filename = "note.webm"
        ct = "audio/webm"
        if "audio" in files and files["audio"]["data"]:
            f = files["audio"]
            audio = f["data"]
            if len(audio) > MAX_UPLOAD:
                raise ValueError("upload too large")
            ext, ct = guess_audio(f["filename"], f["content_type"])
            filename = "upload" + ext
        source = fields.get("source") or ("browser_mic" if audio else "text")
        gate = _paid_gate(bool(audio))
        if gate:
            return gate
        if path in ("/api/loop1", "/api/loop1/midnote"):
            transcript = _clip(fields.get("transcript") or fields.get("text") or "")
            if path == "/api/loop1/midnote" and not transcript:
                import corrections
                transcript = corrections.MID_NOTE_DEMO
            res = loops.run_loop1(audio=audio, filename=filename, content_type=ct,
                                  transcript=transcript or None,
                                  source=source, stt_mode=fields.get("stt_mode") or "codemix",
                                  language=fields.get("language") or None)
            res["telegram"] = _telegram_delivery("Spice Courtyard kitchen update recorded.")
            _save_state()
            return _json(res)
        question = _clip(fields.get("question") or fields.get("text") or "")
        res = loops.run_loop3(audio=audio, filename=filename, content_type=ct,
                              question=question or None,
                              source=source, language=fields.get("language") or None)
        wav = res.pop("audio_wav")
        res["audio_base64"] = base64.b64encode(wav).decode()
        res["audio_mime"] = "audio/wav"
        _save_state()
        return _json(res)
    except demo.DemoModeError as e:
        return _json({"error": str(e)}, 400)
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except sarvam.SarvamError as e:
        return _json({"error": str(e)}, 502)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


def _loop2_response(res):
    wav = res.pop("audio_wav", None)
    if wav:
        res["audio_base64"] = base64.b64encode(wav).decode()
        res["audio_mime"] = "audio/wav"
    _save_state()
    return _json(res)


@app.post("/api/loop2")
def api_loop2():
    denied = _judge_gate("loop")
    if denied:
        return denied
    try:
        fields, files = _payload()
        audio = None
        filename = "call.webm"
        ct = "audio/webm"
        if "audio" in files and files["audio"]["data"]:
            f = files["audio"]
            audio = f["data"]
            ext, ct = guess_audio(f["filename"], f["content_type"])
            filename = "upload" + ext
        source = fields.get("source") or ("browser_mic" if audio else "text")
        gate = _paid_gate(bool(audio))
        if gate:
            return gate
        transcript = _clip(fields.get("transcript") or fields.get("text") or "")
        session_id = (fields.get("session_id") or "").strip() or None
        if session_id and len(session_id) > 64:
            raise ValueError("session_id is too long")
        res = policy.run_turn(
            audio=audio, filename=filename, content_type=ct,
            transcript=transcript or None, source=source, session_id=session_id,
            language=fields.get("language") or None,
        )
        if (res.get("decision") or {}).get("action") == "confirm":
            res["telegram"] = _telegram_delivery("Spice Courtyard booking confirmed.")
        else:
            res["telegram"] = telegram_bot.allowlist_status()
        return _loop2_response(res)
    except demo.DemoModeError as e:
        return _json({"error": str(e)}, 400)
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except sarvam.SarvamError as e:
        return _json({"error": str(e)}, 502)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.post("/api/loop2/stream")
def api_loop2_stream():
    denied = _judge_gate("loop")
    if denied:
        return denied
    try:
        fields, files = _payload()
        audio = None
        filename = "call.webm"
        ct = "audio/webm"
        if "audio" in files and files["audio"]["data"]:
            f = files["audio"]
            audio = f["data"]
            ext, ct = guess_audio(f["filename"], f["content_type"])
            filename = "upload" + ext
        gate = _paid_gate(bool(audio))
        if gate:
            return gate
        transcript = _clip(fields.get("transcript") or fields.get("text") or "")
        session_id = (fields.get("session_id") or "").strip() or None

        def generate():
            # Padding helps proxies flush the first audio event instead of holding the whole turn.
            yield ": " + ("." * 2048) + "\n\n"
            for event in policy.iter_turn(
                audio=audio, filename=filename, content_type=ct,
                transcript=transcript or None, source=fields.get("source") or "text",
                session_id=session_id, language=fields.get("language") or None,
            ):
                if event.get("event") == "done":
                    _save_state()
                payload = json.dumps(event, ensure_ascii=False)
                yield f"event: {event.get('event')}\ndata: {payload}\n\n"

        return Response(
            generate(),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
            },
        )
    except demo.DemoModeError as e:
        return _json({"error": str(e)}, 400)
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.post("/api/loop2/demo")
def api_loop2_demo():
    denied = _judge_gate("loop")
    if denied:
        return denied
    try:
        fields, _files = _payload()
        turn = int(fields.get("turn") or 0)
        if turn not in (1, 2, 3):
            raise ValueError("turn must be 1, 2, or 3")
        session_id = (fields.get("session_id") or "").strip() or None
        gate = _paid_gate(False)
        if gate:
            return gate
        applied_loop1 = False
        if turn == 1:
            applied_loop1 = policy.ensure_loop1_board()
        if turn == 2:
            policy.log_barge_in(session_id, fields.get("latency_ms") or 0)
        res = policy.run_turn(
            transcript=policy.DEMO_TURNS[turn - 1],
            source="demo_turn",
            session_id=session_id,
        )
        res["demo_turn"] = turn
        res["applied_loop1"] = applied_loop1
        return _loop2_response(res)
    except demo.DemoModeError as e:
        return _json({"error": str(e)}, 400)
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except sarvam.SarvamError as e:
        return _json({"error": str(e)}, 502)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.post("/api/loop2/barge-in")
def api_loop2_barge_in():
    denied = _judge_gate("loop")
    if denied:
        return denied
    try:
        fields, _files = _payload()
        session_id = (fields.get("session_id") or "").strip() or None
        detail = policy.log_barge_in(session_id, fields.get("latency_ms") or 0)
        _save_state()
        return _json({"ok": True, "event": detail, "state": state.snapshot()})
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.post("/api/waitlist/notify")
def api_waitlist_notify():
    denied = _judge_gate("loop")
    if denied:
        return denied
    try:
        draft = policy.notify_waitlist()
        delivery = _telegram_delivery("Waitlist draft ready for " + draft["waitlist_id"] + ". Draft only, not sent to the guest.")
        _save_state()
        return _json({"ok": True, "draft": draft, "telegram": delivery, "state": state.snapshot()})
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.post("/api/judge/guided")
def api_judge_guided():
    denied = _judge_gate("loop")
    if denied:
        return denied
    gate = _paid_gate(False)
    if gate:
        return gate
    try:
        steps = []
        mb = state.rows("SELECT status FROM menu_stock WHERE item_id='MB'")
        if not mb or mb[0]["status"] != "86":
            loop1 = loops.run_loop1(transcript=demo.LOOP1_TRANSCRIPT, source="judge_guided")
            steps.append({"step": "loop1", "transcript": loop1.get("transcript"), "correction": loop1.get("correction")})
        session_id = None
        for turn in (1, 2, 3):
            if turn == 2:
                policy.log_barge_in(session_id, 12)
            result = policy.run_turn(
                transcript=policy.DEMO_TURNS[turn - 1],
                source="judge_guided",
                session_id=session_id,
            )
            session_id = result["session_id"]
            steps.append({
                "step": f"loop2_turn_{turn}",
                "reply_text": result.get("reply_text"),
                "action": (result.get("decision") or {}).get("action"),
                "ttfa_ms": result.get("ttfa_ms"),
            })
        delivery = _telegram_delivery("Spice Courtyard judge demo finished. Koramangala overflow booking checked.")
        _save_state()
        return _json({"ok": True, "steps": steps, "session_id": session_id, "telegram": delivery, "state": state.snapshot()})
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.get("/api/languages")
def api_languages():
    return _json({"languages": languages.catalog(), "speakers": languages.TTS_SPEAKERS})


@app.post("/api/restock/translate")
@app.post("/api/translate")
def api_restock_translate():
    denied = _judge_gate("loop")
    if denied:
        return denied
    try:
        fields, _files = _payload()
        language = languages.normalize_code(fields.get("language") or "hi-IN")
        gate = _paid_gate(False)
        if gate:
            return gate
        drafts = state.rows("SELECT * FROM restock_drafts ORDER BY created_at")
        if not drafts:
            # Seed a kitchen note so a supplier PO exists to translate.
            loops.run_loop1(
                transcript="Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, Mutton Biryani khatam, Paneer 3 kg bacha hai.",
                source="translate_seed",
                language=language,
            )
            drafts = state.rows("SELECT * FROM restock_drafts ORDER BY created_at")
        translated = []
        total_ms = 0
        cost = 0.0
        model = "demo-translate"
        for draft in drafts:
            source = draft.get("draft_text") or ""
            # If the stored draft is already vernacular, rebuild an English source from the item.
            item = state.rows("SELECT * FROM menu_stock WHERE item_id=?", (draft["item_id"],))
            sup = state.rows("SELECT * FROM suppliers WHERE supplier_id=?", (draft["supplier_id"],))
            if item and sup:
                source = loops._english_draft(sup[0], item[0], draft["outlet_id"], int(draft["quantity"] or 0))
            result = loops.translate_restock_text(source, language)
            total_ms += result["translate_ms"]
            cost += result["cost_inr"]
            model = result["model"]
            state.conn().execute(
                "UPDATE restock_drafts SET language=?, draft_text=? WHERE draft_id=?",
                (language, result["translated_text"], draft["draft_id"]),
            )
            translated.append({
                "draft_id": draft["draft_id"],
                "item_id": draft["item_id"],
                "language": language,
                "source_text": source,
                "draft_text": result["translated_text"],
                "translate_ms": result["translate_ms"],
                "model": result["model"],
            })
            state.log_causality(
                "Supplier PO",
                f"Translated restock {draft['item_id']} → {language} · {result['translate_ms']} ms",
                translated[-1],
                badge="Translate",
            )
        state.conn().commit()
        state.log_telemetry({
            "loop": "translate", "source": "restock", "language": language,
            "llm_ms": total_ms, "total_ms": total_ms, "cost_inr": cost,
            "detail": {"translate_ms": total_ms, "model": model, "count": len(translated)},
        })
        _save_state()
        return _json({
            "ok": True,
            "language": language,
            "translate_ms": total_ms,
            "model": model,
            "drafts": translated,
            "cost_inr": round(cost, 4),
            "state": state.snapshot(),
        })
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except sarvam.SarvamError as e:
        return _json({"error": str(e)}, 502)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.post("/api/stockin/scan")
@app.post("/api/scan-slip")
def api_stockin_scan():
    denied = _judge_gate("loop")
    if denied:
        return denied
    try:
        fields, files = _payload()
        sample = str(fields.get("sample") or "").lower() in ("1", "true", "yes")
        upload = files.get("slip") or files.get("file") or files.get("image")
        audio_like = bool(upload and upload.get("data"))
        gate = _paid_gate(audio_like or sample)
        if gate:
            return gate
        if not sample and not audio_like:
            sample = True
        filename = "delivery-slip.png"
        content_type = "image/png"
        data = None
        if upload and upload.get("data"):
            data = upload["data"]
            filename = upload.get("filename") or filename
            ext = os.path.splitext(filename)[1].lower()
            content_type = SLIP_TYPES.get(ext) or upload.get("content_type") or content_type
            sample = False
        result = stockin.scan_delivery_slip(
            file_bytes=data,
            filename=filename,
            content_type=content_type,
            sample=sample,
            language=fields.get("language") or "en-IN",
            source=fields.get("source") or ("sample_slip" if sample else "document_ai"),
        )
        result["telegram"] = _telegram_delivery("Spice Courtyard kitchen delivery slip scanned. Stock updated.")
        _save_state()
        return _json(result)
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except sarvam.SarvamError as e:
        return _json({"error": str(e)}, 502)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.post("/api/prism-triage")
def api_prism_triage():
    denied = _judge_gate("loop")
    if denied:
        return denied
    try:
        fields, _files = _payload()
        gate = _paid_gate(False)
        if gate:
            return gate
        note = _clip(fields.get("state") or fields.get("transcript") or fields.get("text") or "")
        if not note:
            note = "Indiranagar rooftop full for 8 PM, Mutton Biryani khatam."
        state_payload = fields.get("state") if isinstance(fields.get("state"), (dict, list)) else {
            "note": note,
            "outlet_context": "Spice Courtyard Indiranagar and Koramangala dinner service",
        }
        result = sarvam.prism_triage(state_payload)
        state.save_prism(result)
        _save_state()
        return _json(result)
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except sarvam.SarvamError as e:
        return _json({"error": str(e), "live": False}, 502)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.get("/api/voice-agent/shift-cover")
def api_shift_cover_state():
    denied = _require_ops()
    if denied:
        return denied
    return _json(shift_cover.load())


@app.post("/api/voice-agent/shift-cover")
def api_shift_cover_run():
    denied = _judge_gate("loop")
    if denied:
        return denied
    try:
        fields, files = _payload()
        audio = None
        filename = "call.webm"
        content_type = "audio/webm"
        if "audio" in files and files["audio"]["data"]:
            uploaded = files["audio"]
            if len(uploaded["data"]) > MAX_UPLOAD:
                raise ValueError("upload too large")
            ext, content_type = guess_audio(uploaded["filename"], uploaded["content_type"])
            filename = "call" + ext
            audio = uploaded["data"]
        gate = _paid_gate(bool(audio) or demo.live_mode())
        if gate:
            return gate
        transcript = _clip(fields.get("transcript") or fields.get("text") or "Ramesh can't come tomorrow.")
        result = shift_cover.run_cover(
            transcript=transcript, audio=audio, filename=filename, content_type=content_type,
        )
        _save_state()
        return _json(result)
    except demo.DemoModeError as e:
        return _json({"error": str(e)}, 400)
    except ValueError as e:
        return _json({"error": str(e)}, 400)
    except sarvam.SarvamError as e:
        return _json({"error": str(e), "live": False}, 502)
    except Exception:
        traceback.print_exc()
        return _json({"error": "internal error"}, 500)


@app.post("/api/voice-agent/shift-cover/approve")
def api_shift_cover_approve():
    denied = _judge_gate("loop")
    if denied:
        return denied
    try:
        fields, _files = _payload()
        name = _clip(fields.get("name") or "Murugan")
        result = shift_cover.approve(name)
        _save_state()
        return _json(result)
    except ValueError as e:
        return _json({"error": str(e)}, 400)


@app.get("/api/voice-agent/payroll.csv")
def api_shift_cover_payroll():
    denied = _require_ops()
    if denied:
        return denied
    body = shift_cover.payroll_csv()
    return Response(
        body,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=shift-pay-approval.csv"},
    )


@app.errorhandler(413)
def too_large(_e):
    return _json({"error": "upload too large"}, 413)


def boot_local():
    state.init()
    persist.pull()
    state.start_pos_feed()
    telegram_bot.start_telegram()


def main():
    boot_local()
    mode = "live Sarvam" if demo.live_mode() else "demo/sample (SARVAM_API_KEY unset)"
    tg = telegram_bot.status
    print(f"ShiftVoice OS on http://127.0.0.1:{PORT}  ({mode}; Telegram: {'enabled' if tg['enabled'] else 'disabled - ' + tg['reason']})", flush=True)
    app.run(host=HOST, port=PORT, threaded=True, debug=False)


# Seed SQLite as soon as the module loads so the published function can answer /api/state.
try:
    state.init()
    telegram_bot.boot_published()
except Exception:
    traceback.print_exc()


if __name__ == "__main__":
    main()

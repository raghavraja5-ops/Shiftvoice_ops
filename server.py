"""ShiftVoice OS local server (stdlib only). Serves the ops board and the Loop 1 / Loop 3 APIs.

  python3 server.py            # http://127.0.0.1:8765
"""
import base64
import json
import os
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import state  # noqa: E402
import loops  # noqa: E402
import sarvam  # noqa: E402

HOST = os.environ.get("SHIFTVOICE_HOST", "127.0.0.1")
PORT = int(os.environ.get("SHIFTVOICE_PORT", "8765"))
MAX_UPLOAD = 15 * 1024 * 1024

AUDIO_TYPES = {
    ".webm": "audio/webm", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg",
    ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".mp4": "audio/mp4",
}


def parse_multipart(content_type, body):
    """Minimal multipart/form-data parser. Returns (fields, files)."""
    fields, files = {}, {}
    if "boundary=" not in content_type:
        return fields, files
    boundary = content_type.split("boundary=", 1)[1].split(";")[0].strip().strip('"')
    delim = b"--" + boundary.encode()
    for part in body.split(delim):
        if not part or part.startswith(b"--"):
            continue
        if part.startswith(b"\r\n"):
            part = part[2:]
        if part.endswith(b"\r\n"):
            part = part[:-2]
        head, sep, content = part.partition(b"\r\n\r\n")
        if not sep:
            continue
        headers = head.decode("utf-8", "replace")
        name = filename = None
        ctype = None
        for line in headers.split("\r\n"):
            low = line.lower()
            if low.startswith("content-disposition"):
                for kv in line.split(";")[1:]:
                    k, _, v = kv.strip().partition("=")
                    v = v.strip('"')
                    if k == "name":
                        name = v
                    elif k == "filename":
                        filename = v
            elif low.startswith("content-type"):
                ctype = line.split(":", 1)[1].strip()
        if name is None:
            continue
        if filename is not None:
            files[name] = {"filename": filename, "content_type": ctype, "data": content}
        else:
            fields[name] = content.decode("utf-8", "replace")
    return fields, files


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


# ---------------- Telegram (wired, enabled only when a bot token exists) ----------------

TG_TOKEN_VARS = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_TOKEN", "TG_BOT_TOKEN")
telegram_status = {"enabled": False, "reason": "no Telegram bot token in environment", "bot_username": None,
                   "updates_handled": 0, "last_error": None}


def telegram_token():
    for v in TG_TOKEN_VARS:
        if os.environ.get(v):
            return os.environ[v]
    return None


def _tg(method, payload=None, timeout=40):
    token = telegram_token()
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(payload or {}).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _tg_download(file_id):
    token = telegram_token()
    info = _tg("getFile", {"file_id": file_id})
    path = info["result"]["file_path"]
    with urllib.request.urlopen(f"https://api.telegram.org/file/bot{token}/{path}", timeout=40) as r:
        return r.read(), os.path.basename(path)


def _loop1_reply_text(res):
    lines = [f"Heard: {res['transcript']}"]
    if res.get("correction"):
        lines.append(res["correction"]["text"])
        if res.get("audit"):
            lines.append(res["audit"])
        for d in res.get("dispute_drafts") or []:
            lines.append(f"Dispute draft ({d['language']}, not sent): {d['draft_text']}")
        t = res["timing"]["total_ms"]
        lines.append(f"Updated in {t/1000:.1f}s")
        return "\n".join(lines)
    for a in res["applied"]:
        if a["kind"] == "table_status":
            lines.append(f"{a['outlet_id'].title()} {a['zone'] or ''} {a['slot']}: {', '.join(a['tables'])} -> {a['status']}")
        elif a["kind"] == "freshcrate_correction":
            lines.append(f"FreshCrate damaged crates now {a['damaged']}, variance ₹{a['variance_inr']}")
        else:
            lines.append(f"{a['name']}: physical {_fmt(a['physical_count'])} {a['unit']} ({a['status']})")
    for v in res["variance_alerts"]:
        lines.append("Variance: " + v["badge"])
    for d in res["restock_drafts"]:
        lines.append(f"Draft ({d['supplier_name']}, {d['language']}, not sent): {d['draft_text']}")
    t = res["timing"]["total_ms"]
    lines.append(f"Updated in {t/1000:.1f}s")
    return "\n".join(lines)


def _fmt(x):
    return str(int(x)) if float(x).is_integer() else str(x)


def _tg_send(chat_id, text):
    if not telegram_token() or not chat_id:
        return
    try:
        _tg("sendMessage", {"chat_id": chat_id, "text": text})
    except Exception as e:
        telegram_status["last_error"] = type(e).__name__


def handle_telegram_update(update):
    """Process one Telegram update. Unknown chats are queued for manager approval."""
    msg = (update or {}).get("message") or (update or {}).get("edited_message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    if not chat_id:
        return {"ok": True, "ignored": True}
    title = chat.get("title") or " ".join(x for x in [chat.get("first_name"), chat.get("last_name")] if x) or None
    username = chat.get("username")
    if not state.telegram_chat_allowed(chat_id):
        pending = state.record_pending_chat(chat_id, title=title, username=username)
        _tg_send(chat_id, "This Spice Courtyard ops chat is waiting for manager approval.")
        telegram_status["updates_handled"] += 1
        return {"ok": True, "pending": True, "chat": pending}
    voice = msg.get("voice") or msg.get("audio")
    text = (msg.get("text") or "").strip()
    try:
        if voice:
            if not telegram_token():
                raise ValueError("Telegram bot token is required to download voice notes")
            audio, fname = _tg_download(voice["file_id"])
            ext, ct = guess_audio(fname, voice.get("mime_type"))
            res = loops.run_loop1(audio=audio, filename="tg" + ext, content_type=ct, source="telegram_voice")
            reply = _loop1_reply_text(res)
            _tg_send(chat_id, reply)
            telegram_status["updates_handled"] += 1
            return {"ok": True, "loop": "loop1", "result": {"transcript": res["transcript"], "audit": res.get("audit")}}
        if text.startswith("/start"):
            _tg_send(chat_id, "ShiftVoice OS (Spice Courtyard kitchen & floor ops). Send an ops voice note, the FreshCrate correction, or ask: How's tonight looking?")
            telegram_status["updates_handled"] += 1
            return {"ok": True, "command": "start"}
        if text and ("tonight" in text.lower() or "brief" in text.lower() or text.startswith("/brief")):
            res = loops.run_loop3(question=text, source="telegram_text")
            _tg_send(chat_id, res["brief_text"])
            telegram_status["updates_handled"] += 1
            return {"ok": True, "loop": "loop3"}
        if text:
            res = loops.run_loop1(transcript=text, source="telegram_text")
            _tg_send(chat_id, _loop1_reply_text(res))
            telegram_status["updates_handled"] += 1
            return {"ok": True, "loop": "loop1", "result": {"transcript": res["transcript"], "audit": res.get("audit"),
                                                           "correction": res.get("correction")}}
        telegram_status["updates_handled"] += 1
        return {"ok": True, "ignored": True}
    except Exception as e:
        telegram_status["last_error"] = type(e).__name__
        _tg_send(chat_id, "Sorry, I could not process that. Please try again.")
        return {"ok": False, "error": type(e).__name__}


def telegram_loop():
    offset = None
    while True:
        try:
            payload = {"timeout": 30, "allowed_updates": ["message"]}
            if offset is not None:
                payload["offset"] = offset
            upd = _tg("getUpdates", payload, timeout=45)
            for u in upd.get("result", []):
                offset = u["update_id"] + 1
                handle_telegram_update(u)
        except Exception as e:
            telegram_status["last_error"] = type(e).__name__
            time.sleep(5)


def start_telegram():
    telegram_status["allowed_chat_ids"] = [x.strip() for x in (os.environ.get("TELEGRAM_ALLOWED_CHAT_IDS") or "").split(",") if x.strip()]
    telegram_status["webhook"] = bool(os.environ.get("TELEGRAM_WEBHOOK_URL"))
    if not telegram_token():
        telegram_status.update(enabled=False, reason="no Telegram bot token in environment")
        return
    try:
        me = _tg("getMe", timeout=15)
        telegram_status.update(enabled=True, bot_username=me.get("result", {}).get("username"))
    except Exception as e:
        telegram_status.update(enabled=False, reason=f"token present but getMe failed ({type(e).__name__})")
        return
    webhook_url = os.environ.get("TELEGRAM_WEBHOOK_URL")
    if webhook_url:
        payload = {"url": webhook_url, "allowed_updates": ["message"]}
        secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET")
        if secret:
            payload["secret_token"] = secret
        try:
            _tg("setWebhook", payload, timeout=15)
            telegram_status["reason"] = "webhook"
        except Exception as e:
            telegram_status.update(enabled=False, reason=f"setWebhook failed ({type(e).__name__})")
        return
    telegram_status["reason"] = "polling"
    threading.Thread(target=telegram_loop, daemon=True, name="telegram").start()


# ---------------- HTTP ----------------

class Handler(BaseHTTPRequestHandler):
    server_version = "ShiftVoiceOS/0.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_UPLOAD:
            raise ValueError("upload too large")
        return self.rfile.read(n) if n else b""

    def _payload(self):
        ctype = self.headers.get("Content-Type") or ""
        raw = self._body()
        if ctype.startswith("multipart/form-data"):
            return parse_multipart(ctype, raw)
        if raw:
            try:
                return json.loads(raw.decode("utf-8")), {}
            except Exception:
                return {"text": raw.decode("utf-8", "replace")}, {}
        return {}, {}

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            with open(os.path.join(HERE, "static", "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if path == "/api/state":
            return self._send(200, state.snapshot())
        if path == "/api/health":
            tg = dict(telegram_status)
            tg["pending_chats"] = len(state.list_telegram_chats("pending"))
            tg["approved_chats"] = len(state.list_telegram_chats("approved"))
            return self._send(200, {
                "ok": True, "brand": "Spice Courtyard", "sarvam_key_present": bool(os.environ.get("SARVAM_API_KEY")),
                "telegram": tg,
                "models": {"stt": sarvam.STT_MODEL, "llm_extract": sarvam.LLM_EXTRACT_MODEL,
                           "llm_brief": sarvam.LLM_BRIEF_MODEL, "tts": sarvam.TTS_MODEL},
                "loop2": "not built on Day 1 (Days 2-3)",
            })
        if path == "/api/telegram/pending":
            return self._send(200, {"pending": state.list_telegram_chats("pending")})
        if path == "/api/telegram/chats":
            return self._send(200, {"chats": state.list_telegram_chats(),
                                    "allowed_chat_ids": telegram_status.get("allowed_chat_ids") or []})
        if path == "/api/pos":
            return self._send(200, {"lines": state.rows("SELECT * FROM mock_pos_sales"),
                                    "recent_feed": state.rows("SELECT * FROM pos_feed ORDER BY seq DESC LIMIT 20")})
        if path.startswith("/fixtures/"):
            name = os.path.basename(path)
            fp = os.path.join(HERE, "fixtures", name)
            if os.path.isfile(fp):
                ext, ct = guess_audio(name, None)
                with open(fp, "rb") as f:
                    return self._send(200, f.read(), ct)
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        try:
            if path == "/api/reset":
                return self._send(200, state.reset_state())
            if path == "/api/sarvam/ping":
                return self._send(200, sarvam.ping())
            if path == "/api/telegram/webhook":
                secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET")
                if secret and self.headers.get("X-Telegram-Bot-Api-Secret-Token") != secret:
                    return self._send(403, {"error": "invalid webhook secret"})
                fields, _files = self._payload()
                return self._send(200, handle_telegram_update(fields))
            if path in ("/api/telegram/approve", "/api/telegram/reject"):
                fields, _files = self._payload()
                chat_id = fields.get("chat_id")
                if chat_id in (None, ""):
                    raise ValueError("chat_id is required")
                status = "approved" if path.endswith("approve") else "rejected"
                chat = state.set_chat_status(chat_id, status)
                if status == "approved":
                    _tg_send(chat_id, "This Spice Courtyard ops chat is approved. Send a voice note or the FreshCrate correction.")
                return self._send(200, {"ok": True, "chat": chat})
            if path in ("/api/loop1", "/api/loop3"):
                fields, files = self._payload()
                audio = None; filename = "note.webm"; ct = "audio/webm"
                if "audio" in files and files["audio"]["data"]:
                    f = files["audio"]
                    audio = f["data"]
                    ext, ct = guess_audio(f["filename"], f["content_type"])
                    filename = "upload" + ext
                source = fields.get("source") or ("browser_mic" if audio else "text")
                if path == "/api/loop1":
                    res = loops.run_loop1(audio=audio, filename=filename, content_type=ct,
                                          transcript=fields.get("transcript") or fields.get("text"),
                                          source=source, stt_mode=fields.get("stt_mode") or "codemix")
                    return self._send(200, res)
                res = loops.run_loop3(audio=audio, filename=filename, content_type=ct,
                                      question=fields.get("question") or fields.get("text"),
                                      source=source, language=fields.get("language") or None)
                wav = res.pop("audio_wav")
                res["audio_base64"] = base64.b64encode(wav).decode()
                res["audio_mime"] = "audio/wav"
                return self._send(200, res)
            return self._send(404, {"error": "not found"})
        except ValueError as e:
            return self._send(400, {"error": str(e)})
        except sarvam.SarvamError as e:
            return self._send(502, {"error": str(e)})
        except Exception as e:
            traceback.print_exc()
            return self._send(500, {"error": f"{type(e).__name__}: {e}"})


def main():
    state.init()
    state.start_pos_feed()
    start_telegram()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"ShiftVoice OS on http://{HOST}:{PORT}  (Telegram: {'enabled' if telegram_status['enabled'] else 'disabled - ' + telegram_status['reason']})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()

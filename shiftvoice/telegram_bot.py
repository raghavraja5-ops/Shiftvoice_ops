"""Telegram ingestion for ShiftVoice OS Loop 1.

Published Grok Build hosting is multi-instance, so the live path is a webhook at
POST /api/telegram/webhook. Long-polling stays available only for a single local
process. The bot token is read from the environment and never logged.
"""
import hashlib
import hmac
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

import correction
import loops
import persist
import state

TG_TOKEN_VARS = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_TOKEN", "TG_BOT_TOKEN")
PUBLISHED_URL = "https://shiftvoice-os.apps.grok.bot"
WEBHOOK_PATH = "/api/telegram/webhook"

status = {
    "enabled": False,
    "reason": "no Telegram bot token in environment",
    "bot_username": None,
    "mode": "disabled",
    "webhook_url": None,
    "updates_handled": 0,
    "last_error": None,
}

_lock = threading.RLock()
_webhook_ready = False
_poll_started = False
_webhook_attempt_at = 0.0
_last_sent = False
_last_notice = ("", 0.0)


def sanitize_token(value):
    """Strip wrapping quotes, whitespace, and an accidental leading bot prefix."""
    text = (value or "").strip().strip('"').strip("'").strip()
    text = re.sub(r"\s+", "", text)
    if text.lower().startswith("bot") and ":" in text[3:]:
        text = text[3:]
    return text


def telegram_token():
    for name in TG_TOKEN_VARS:
        value = sanitize_token(os.environ.get(name) or "")
        if value:
            return value
    return None


def published_host():
    return bool((os.environ.get("CURSOR_APP_ID") or "").strip() or (os.environ.get("VERCEL") or "").strip())


def public_base_url():
    for name in ("SHIFTVOICE_PUBLIC_URL", "PUBLIC_APP_URL"):
        value = (os.environ.get(name) or "").strip().rstrip("/")
        if value:
            return value
    if published_host():
        return PUBLISHED_URL
    return None


def webhook_secret():
    configured = (os.environ.get("TELEGRAM_WEBHOOK_SECRET") or "").strip()
    if configured:
        return configured
    token = telegram_token()
    if not token:
        return None
    return hmac.new(b"shiftvoice-telegram-webhook", token.encode(), hashlib.sha256).hexdigest()[:48]


def parse_chat_id(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("chat_id is required")
    if isinstance(value, int):
        return value
    text = str(value).strip()
    if not re.fullmatch(r"-?\d+", text):
        raise ValueError("chat_id must be an integer")
    return int(text)


def _clip_name(value):
    text = str(value or "").strip()
    return text[:80]


def env_allowed_chat_ids():
    raw = os.environ.get("TELEGRAM_ALLOWED_CHAT_IDS") or ""
    ids = set()
    for part in raw.split(","):
        part = part.strip()
        if re.fullmatch(r"-?\d+", part):
            ids.add(int(part))
    return ids


def is_chat_allowed(chat_id):
    allowed = env_allowed_chat_ids()
    if not allowed:
        return False
    return int(chat_id) in allowed


def allowlist_status():
    configured = bool(telegram_token()) and bool(env_allowed_chat_ids())
    if not configured:
        delivery = "Draft / Local Mode"
    elif _last_sent:
        delivery = "Sent via Telegram"
    else:
        delivery = "Telegram: ready"
    return {
        "configured": bool(telegram_token()),
        "allowlisted_count": len(env_allowed_chat_ids()),
        "delivery": delivery,
        "webhook_ready": _webhook_is_ready(),
        "enabled": _webhook_is_ready() or bool(status.get("enabled")),
        "last_error": status.get("last_error"),
        "reason": "webhook" if _webhook_is_ready() else status.get("reason"),
    }


def _webhook_is_ready():
    if status.get("enabled") and status.get("mode") == "webhook" and not status.get("last_error"):
        return True
    if int(status.get("updates_handled") or 0) > 0 and not status.get("last_error"):
        return True
    return False


def mark_webhook_delivery():
    """A verified webhook delivery proves the published webhook is live on this instance."""
    global _webhook_ready
    status.update(enabled=True, mode="webhook", reason="webhook", last_error=None)
    if not status.get("webhook_url"):
        status["webhook_url"] = PUBLISHED_URL + WEBHOOK_PATH
    _webhook_ready = True


def notify_allowed(text):
    """Send a board update to allowlisted chats. Unconfigured bots stay in local draft mode."""
    global _last_sent, _last_notice
    if not telegram_token() or not env_allowed_chat_ids():
        return {"status": "Draft / Local Mode", "sent": 0}
    message = (text or "").strip()[:500]
    if not message:
        return {"status": allowlist_status()["delivery"], "sent": 0}
    if not persist.allow_quota("telegram:3600", 3600, 30):
        status["last_error"] = "telegram send quota exceeded"
        return {"status": allowlist_status()["delivery"], "sent": 0, "quota": True}
    now = time.time()
    if message == _last_notice[0] and now - _last_notice[1] < 8:
        return {"status": "Sent via Telegram" if _last_sent else "Telegram: ready", "sent": 0, "deduped": True}
    sent = 0
    for chat_id in sorted(env_allowed_chat_ids()):
        try:
            _tg("sendMessage", {"chat_id": chat_id, "text": message})
            sent += 1
        except Exception as exc:
            globals()["status"]["last_error"] = str(exc)[:180]
    if sent:
        _last_sent = True
        _last_notice = (message, now)
    return {"status": "Sent via Telegram" if sent else "Telegram: ready", "sent": sent}


def rejected_reply():
    return (
        "This Telegram chat is not on the approved list, so the kitchen board was not changed. "
        "Ask the Spice Courtyard owner to add this chat ID to the approved list."
    )


def _tg(method, payload=None, timeout=40):
    token = telegram_token()
    if not token:
        raise RuntimeError("telegram token unset")
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(payload or {}).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            body = json.loads(error.read().decode("utf-8", "replace"))
            detail = str(body.get("description") or "")[:160]
        except Exception:
            detail = ""
        raise RuntimeError(f"telegram HTTP {error.code}" + (f": {detail}" if detail else "")) from None


def _safe_file_path(path):
    path = (path or "").strip()
    if not path or path.startswith("/") or ".." in path or "://" in path or "\\" in path:
        raise ValueError("invalid telegram file path")
    return path


def download_voice(file_id):
    token = telegram_token()
    info = _tg("getFile", {"file_id": file_id})
    path = _safe_file_path((info.get("result") or {}).get("file_path"))
    with urllib.request.urlopen(f"https://api.telegram.org/file/bot{token}/{path}", timeout=40) as response:
        return response.read(), os.path.basename(path)


def _fmt(value):
    return str(int(value)) if float(value).is_integer() else str(value)


def loop1_reply_text(result):
    lines = [f"Heard: {result['transcript']}", "Summary:"]
    for item in result.get("applied") or []:
        if item.get("kind") == "table_status":
            zone = item.get("zone") or ""
            lines.append(
                f"- {item['outlet_id'].title()} {zone} {item['slot']}: "
                f"{', '.join(item.get('tables') or [])} -> {item['status']}"
            )
        else:
            lines.append(
                f"- {item['name']}: physical {_fmt(item['physical_count'])} {item['unit']} ({item['status']})"
            )
    alerts = result.get("variance_alerts") or []
    if alerts:
        for alert in alerts:
            lines.append("Variance: " + alert["badge"])
    else:
        lines.append("Variance: none")
    saved = ((result.get("state") or {}).get("metrics") or {}).get("procrastination_tax_saved_inr") or 0
    lines.append(f"Saved tonight: ₹{int(saved)}")
    return "\n".join(lines)


def correction_reply_text(result):
    rec = result.get("recalculation") or {}
    lines = [
        f"Heard: {result.get('transcript')}",
        "Live voice correction:",
        result.get("audit_entry") or "",
        f"Delivery variance: {rec.get('banner')}",
        f"Saved tonight: ₹{int(rec.get('saved_after_inr') or 0):,}",
    ]
    for draft in result.get("dispute_drafts") or []:
        lines.append(f"Dispute ({draft.get('language')}): {draft.get('draft_text')}")
    return "\n".join(lines)


def guess_audio(filename, content_type):
    ext = os.path.splitext(filename or "")[1].lower()
    types = {
        ".webm": "audio/webm", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg",
        ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".mp4": "audio/mp4",
    }
    if ext in types:
        return ext, types[ext]
    base = (content_type or "").split(";")[0].strip()
    if base in ("audio/ogg", "audio/opus", "application/ogg"):
        return ".ogg", "audio/ogg"
    if base.startswith("audio/") or base.startswith("video/"):
        return ".ogg", base or "audio/ogg"
    return ".ogg", "audio/ogg"


def claim_update(update_id):
    """Return True once per Telegram update_id, across published instances."""
    if update_id is None:
        return True
    update_id = int(update_id)
    if persist.enabled():
        persist.ensure_schema()
        with persist._connect() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS telegram_updates (
                     update_id bigint PRIMARY KEY,
                     created_at timestamptz NOT NULL DEFAULT now()
                   )"""
            )
            row = conn.execute(
                """INSERT INTO telegram_updates (update_id) VALUES (%s)
                   ON CONFLICT (update_id) DO NOTHING
                   RETURNING update_id""",
                (update_id,),
            ).fetchone()
            conn.commit()
        return row is not None
    with state._lock:
        conn = state.conn()
        conn.execute(
            "CREATE TABLE IF NOT EXISTS telegram_updates (update_id INTEGER PRIMARY KEY, created_at TEXT)"
        )
        try:
            conn.execute(
                "INSERT INTO telegram_updates (update_id, created_at) VALUES (?, ?)",
                (update_id, state.now_ist()),
            )
            conn.commit()
            return True
        except state.sqlite3.IntegrityError:
            conn.rollback()
            return False


def handle_message(message):
    chat_id = (message.get("chat") or {}).get("id")
    if not chat_id:
        return None
    voice = message.get("voice") or message.get("audio")
    text = (message.get("text") or "").strip()
    persist.pull()
    state.init()
    if not is_chat_allowed(chat_id):
        reply = rejected_reply()
        _tg("sendMessage", {"chat_id": chat_id, "text": reply})
        status["updates_handled"] = int(status.get("updates_handled") or 0) + 1
        return reply
    if voice:
        audio, filename = download_voice(voice["file_id"])
        ext, content_type = guess_audio(filename, voice.get("mime_type"))
        result = loops.run_loop1(
            audio=audio, filename="tg" + ext, content_type=content_type, source="telegram_voice"
        )
        persist.push()
        reply = correction_reply_text(result) if result.get("kind") == "delivery_correction" else loop1_reply_text(result)
    elif text.startswith("/start"):
        reply = (
            "ShiftVoice OS (Spice Courtyard). Send an ops voice note or type the floor update. "
            "Example: Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, "
            "Mutton Biryani khatam, Paneer 3 kg bacha hai."
        )
    elif text:
        if correction.looks_like_correction(text):
            result = correction.run_correction(transcript=text[:2000], source="telegram_text")
        else:
            result = loops.run_loop1(transcript=text[:2000], source="telegram_text")
        persist.push()
        reply = correction_reply_text(result) if result.get("kind") == "delivery_correction" else loop1_reply_text(result)
    else:
        reply = "Send a voice note or a text ops update."
    _tg("sendMessage", {"chat_id": chat_id, "text": reply})
    status["updates_handled"] = int(status.get("updates_handled") or 0) + 1
    return reply


def handle_update(update):
    if not claim_update(update.get("update_id")):
        return {"ok": True, "duplicate": True}
    message = update.get("message") or update.get("edited_message") or {}
    try:
        handle_message(message)
        mark_webhook_delivery()
        return {"ok": True}
    except Exception as error:
        status["last_error"] = type(error).__name__
        chat_id = ((message.get("chat") or {}).get("id"))
        if chat_id:
            try:
                _tg("sendMessage", {"chat_id": chat_id, "text": "Sorry, I could not process that. Please try again."})
            except Exception:
                pass
        return {"ok": False, "error": type(error).__name__}


def refresh_identity():
    me = _tg("getMe", timeout=15)
    username = (me.get("result") or {}).get("username")
    status["bot_username"] = username
    return username


def ensure_webhook(force=False):
    """Register the published webhook when a token and public URL are known."""
    global _webhook_ready, _webhook_attempt_at
    token = telegram_token()
    if not token:
        status.update(enabled=False, mode="disabled", reason="no Telegram bot token in environment", webhook_url=None)
        return False
    base = public_base_url() or (PUBLISHED_URL if published_host() else None)
    if not base:
        return False
    with _lock:
        if _webhook_ready and status.get("mode") == "webhook" and not force:
            return True
        now = time.time()
        if not force and _webhook_attempt_at and now - _webhook_attempt_at < 60:
            return False
        _webhook_attempt_at = now
        url = base.rstrip("/") + WEBHOOK_PATH
        secret = webhook_secret() or ""
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", secret):
            status.update(enabled=False, mode="webhook", reason="webhook secret is not usable",
                          last_error="webhook secret is not usable", webhook_url=url)
            return False
        try:
            refresh_identity()
            _tg("setWebhook", {
                "url": url,
                "secret_token": secret,
                "allowed_updates": ["message"],
                "drop_pending_updates": False,
            })
            status.update(enabled=True, mode="webhook", reason="webhook", webhook_url=url, last_error=None)
            _webhook_ready = True
            return True
        except Exception as error:
            status.update(enabled=False, mode="webhook", reason="webhook setup failed",
                          last_error=str(error)[:180], webhook_url=url)
            _webhook_ready = False
            return False


def telegram_loop():
    offset = None
    while True:
        try:
            payload = {"timeout": 30, "allowed_updates": ["message"]}
            if offset is not None:
                payload["offset"] = offset
            updates = _tg("getUpdates", payload, timeout=45)
            for update in updates.get("result") or []:
                offset = update["update_id"] + 1
                handle_update(update)
        except Exception as error:
            status["last_error"] = type(error).__name__
            time.sleep(5)


def start_telegram():
    """Local persistent process: webhook if a public URL is known, otherwise long-polling."""
    global _poll_started
    if not telegram_token():
        status.update(enabled=False, mode="disabled", reason="no Telegram bot token in environment")
        return
    if public_base_url():
        ensure_webhook()
        return
    if published_host():
        ensure_webhook()
        return
    try:
        _tg("deleteWebhook", {"drop_pending_updates": False})
        refresh_identity()
        status.update(enabled=True, mode="polling", reason="polling", webhook_url=None, last_error=None)
    except Exception as error:
        status.update(enabled=False, mode="polling",
                      reason=f"token present but getMe failed ({type(error).__name__})",
                      last_error=type(error).__name__)
        return
    if not _poll_started:
        threading.Thread(target=telegram_loop, daemon=True, name="telegram").start()
        _poll_started = True


def boot_published():
    if telegram_token() and published_host():
        threading.Thread(target=ensure_webhook, daemon=True, name="telegram-webhook").start()
    elif not telegram_token():
        status.update(enabled=False, mode="disabled", reason="no Telegram bot token in environment")

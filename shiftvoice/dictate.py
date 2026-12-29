"""Dictate Shift Handover. Live mode uses Sarvam Dictate (POST /v2/dictate). Sandbox replay spends nothing."""
import json

import demo
import sarvam
import state

SANDBOX_TRANSCRIPT = (
    "Tandoor burner 2 needs servicing before lunch, 12 kg paneer received, "
    "Murugan covering 2 PM to 10 PM shift"
)
SANDBOX_NOTES = (
    {"item": "Tandoor burner 2", "detail": "Needs servicing before lunch"},
    {"item": "Paneer", "detail": "12 kg received"},
    {"item": "Murugan", "detail": "Covering the 2 PM to 10 PM shift"},
)


def _load_log():
    found = state.rows("SELECT value FROM meta WHERE key='handover_log'")
    if not found:
        return []
    try:
        return json.loads(found[0]["value"])
    except Exception:
        return []


def _save_log(rows):
    with state._lock:
        conn = state.conn()
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('handover_log', ?)",
            (json.dumps(rows, ensure_ascii=False),),
        )
        conn.commit()


def sandbox_replay(persist=False):
    payload = {
        "sandbox": True,
        "live": False,
        "transcript": SANDBOX_TRANSCRIPT,
        "notes": list(SANDBOX_NOTES),
        "log": [SANDBOX_TRANSCRIPT],
    }
    if persist:
        log = _load_log()
        log.insert(0, {
            "transcript": SANDBOX_TRANSCRIPT,
            "notes": list(SANDBOX_NOTES),
            "language": "en-IN",
            "sandbox": True,
            "live": False,
        })
        _save_log(log[:20])
        payload["log"] = [row["transcript"] for row in log[:8]]
    return payload


RULES = ("Turn this restaurant shift handover into up to 6 short notes for the next shift, in English. One note per line, no numbering. "
         "Keep every name, number and time exactly as said. Do not add facts.")


def _lines(text):
    return [line.strip(" -*•") for line in (text or "").splitlines() if line.strip(" -*•")][:6]


def live_handover(audio=None, filename="handover.webm", content_type="audio/webm", transcript=None, language=None, names=()):
    heard = (transcript or "").strip()
    stt, lines = None, []
    if audio:
        if not demo.live_mode():
            raise demo.DemoModeError("Live dictate needs SARVAM_API_KEY. Use Sandbox Dictate Replay.")
        try:
            stt = sarvam.dictate_clip(audio, filename=filename, content_type=content_type, names=names, output_rules=RULES, language_code=language)
            lines = _lines(stt["output"])
        except Exception as e:  # too long for a clip, or Dictate is busy: plain speech to text still gets the note written
            print("dictate", type(e).__name__, flush=True)
            stt = sarvam.transcribe(
                audio, filename=filename, content_type=content_type, mode="codemix",
                language_code=language or "unknown",
            )
        heard = stt["transcript"]
    if not heard:
        raise ValueError("No handover speech detected")
    notes = [{"item": "Handover", "detail": line} for line in lines] or _notes_from(heard)
    if demo.live_mode() and not lines:
        try:
            formatted = sarvam.chat(
                [
                    {"role": "system", "content": RULES},
                    {"role": "user", "content": heard},
                ],
                model=sarvam.LLM_EXTRACT_MODEL,
                max_tokens=180,
            )
            lines = _lines(formatted.get("content"))
            if lines:
                notes = [{"item": "Handover", "detail": line} for line in lines]
        except Exception:
            pass
    entry = {
        "transcript": heard,
        "notes": notes,
        "language": (stt or {}).get("language_code") or language or "en-IN",
        "sandbox": False,
        "live": bool(demo.live_mode()),
        "model": (stt or {}).get("model") or "saaras:v4",
    }
    log = _load_log()
    log.insert(0, entry)
    _save_log(log[:20])
    return {**entry, "log": [row["transcript"] for row in log[:8]]}


def _notes_from(text):
    parts = [part.strip() for part in text.replace(";", ",").split(",") if part.strip()]
    if not parts:
        parts = [text]
    return [{"item": "Handover", "detail": part} for part in parts[:6]]

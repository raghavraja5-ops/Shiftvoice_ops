"""Shift Cover Auto-Caller. Owner limits decide pay and rest. The model only phrases the call."""
import base64
import csv
import io
import json

import demo
import languages
import sarvam
import state

OWNER_LIMITS = {"maxExtraPayInr": 1500, "minRestHours": 10}
SHIFT = {
    "absent": "Ramesh",
    "role": "Tandoor Cook",
    "window": "2 PM to 10 PM",
    "outlet": "Indiranagar",
}
STAFF = (
    {"id": "kumar", "name": "Kumar", "role": "Tandoor Cook", "language": "ta-IN", "rest_hours": 8, "ask_inr": 900},
    {"id": "arun", "name": "Arun", "role": "Tandoor Cook", "language": "hi-IN", "rest_hours": 12, "ask_inr": 1800},
    {"id": "murugan", "name": "Murugan", "role": "Tandoor Cook", "language": "ta-IN", "rest_hours": 16, "ask_inr": 1200},
)
OPENING_COVERED = 14
TOTAL_SHIFTS = 15


def blank_state():
    return {
        "covered": OPENING_COVERED,
        "total": TOTAL_SHIFTS,
        "status": "idle",
        "limits": dict(OWNER_LIMITS),
        "shift": dict(SHIFT),
        "calls": [],
        "approvals": [],
        "skipped": [],
    }


def load():
    found = state.rows("SELECT value FROM meta WHERE key='shift_cover'")
    if not found:
        return blank_state()
    try:
        return json.loads(found[0]["value"])
    except Exception:
        return blank_state()


def save(payload):
    with state._lock:
        conn = state.conn()
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('shift_cover', ?)",
            (json.dumps(payload, ensure_ascii=False),),
        )
        conn.commit()
    return payload


def eligible(person, limits=None):
    limits = limits or OWNER_LIMITS
    return int(person.get("rest_hours") or 0) >= int(limits["minRestHours"])


def pay_allowed(extra_inr, limits=None):
    limits = limits or OWNER_LIMITS
    return 0 <= int(extra_inr) <= int(limits["maxExtraPayInr"])


def _offer_line(person, extra_inr):
    return (
        f"{person['name']}, Ramesh cannot come tomorrow for the {SHIFT['window']} "
        f"{SHIFT['role']} shift at Spice Courtyard {SHIFT['outlet']}. "
        f"Can you cover it for {extra_inr} rupees extra?"
    )


def _speak(text, language):
    if not demo.live_mode():
        return {"live": False, "text": text, "language": language, "audio_base64": "", "models": []}
    translated = sarvam.translate(text, language, source_language_code="en-IN")
    spoken = translated["translated_text"]
    chat = sarvam.chat(
        [
            {"role": "system", "content": "You are the Spice Courtyard shift cover caller. Keep the reply to one short spoken sentence. Do not change the pay amount."},
            {"role": "user", "content": spoken},
        ],
        model=sarvam.LLM_BRIEF_MODEL,
        max_tokens=80,
        temperature=0.2,
    )
    phrase = (chat.get("content") or spoken).strip() or spoken
    audio = sarvam.tts(phrase, language_code=language)
    return {
        "live": True,
        "text": phrase,
        "language": language,
        "audio_base64": base64.b64encode(audio["audio"]).decode(),
        "audio_mime": "audio/wav",
        "models": [translated["model"], chat["model"], audio["model"]],
        "translate_ms": translated["ms"],
        "chat_ms": chat["ms"],
        "tts_ms": audio["ms"],
    }


def run_cover(transcript=None, audio=None, filename="call.webm", content_type="audio/webm"):
    """Call eligible rested staff until someone agrees inside owner limits."""
    heard = (transcript or "").strip()
    stt = None
    if audio:
        if not demo.live_mode():
            raise demo.DemoModeError("Live speech needs SARVAM_API_KEY. Use the sandbox replay or a text note.")
        stt = sarvam.transcribe(audio, filename=filename, content_type=content_type, mode="codemix")
        heard = stt["transcript"]
    board = blank_state()
    board["status"] = "calling"
    board["heard"] = heard or "Ramesh can't come tomorrow."
    agreed = None
    for person in STAFF:
        if not eligible(person):
            board["skipped"].append({
                "name": person["name"],
                "reason": f"rest {person['rest_hours']}h is under the {OWNER_LIMITS['minRestHours']}h owner limit",
            })
            continue
        ask = int(person["ask_inr"])
        if not pay_allowed(ask):
            board["calls"].append({
                "name": person["name"],
                "language": person["language"],
                "outcome": "blocked",
                "extra_pay_inr": ask,
                "lines": [
                    f"ShiftVoice: {_offer_line(person, OWNER_LIMITS['maxExtraPayInr'])}",
                    f"{person['name']}: I can cover it only for {ask} extra.",
                    f"ShiftVoice: {ask} is above the owner limit of {OWNER_LIMITS['maxExtraPayInr']}.",
                ],
            })
            continue
        spoken = _speak(_offer_line(person, ask), person["language"])
        reply = f"Yes, I can cover tomorrow for {ask} extra."
        board["calls"].append({
            "name": person["name"],
            "language": person["language"],
            "language_name": next((item["name"] for item in languages.LANGUAGES if item["code"] == person["language"]), person["language"]),
            "outcome": "agreed",
            "extra_pay_inr": ask,
            "lines": [
                "ShiftVoice: " + spoken["text"],
                f"{person['name']}: {reply}",
            ],
            "speech": spoken,
        })
        agreed = person
        board["covered"] = TOTAL_SHIFTS
        board["approvals"].append({
            "name": person["name"],
            "role": person["role"],
            "shift": SHIFT["window"],
            "extra_pay_inr": ask,
            "status": "Ready for Payroll",
            "language": person["language"],
        })
        break
    board["status"] = "covered" if agreed else "uncovered"
    board["live"] = bool(demo.live_mode())
    board["stt"] = {"transcript": heard, "model": (stt or {}).get("model")} if heard else None
    save(board)
    state.log_causality(
        "Shift Cover",
        (
            f"{agreed['name']} covered {SHIFT['window']} for ₹{agreed['ask_inr']} extra"
            if agreed else "No rested cover agreed inside owner limits"
        ),
        {"covered": board["covered"], "approvals": board["approvals"]},
    )
    return board


def approve(name):
    board = load()
    for row in board.get("approvals") or []:
        if row.get("name") == name:
            row["status"] = "Ready for Payroll"
    save(board)
    return board


def payroll_csv():
    board = load()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["staff", "role", "shift", "extra_pay_inr", "status", "language"])
    for row in board.get("approvals") or []:
        writer.writerow([
            row.get("name"), row.get("role"), row.get("shift"),
            row.get("extra_pay_inr"), row.get("status"), row.get("language"),
        ])
    return buf.getvalue()

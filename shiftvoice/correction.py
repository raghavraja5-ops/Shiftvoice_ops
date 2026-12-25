"""Live voice correction for the active kitchen delivery receiving check.

Kitchen/FOH framing only: ordered vs received crates, damaged crates, and the
open delivery variance. When SARVAM_API_KEY is set, saaras:v4 + sarvam-105b
extract the corrected counts; a deterministic Hindi/Hinglish/Tamil/English
parser is always available as the fallback and as the demo-mode path.
"""
import json
import re
import time

import demo
import sarvam
import state

DELIVERY_ID = "DLV-IND-AM"
OUTLET_ID = "indiranagar"
SUPPLIER_NAME = "FreshCrate Produce (fictional)"
CONTACT_TA = "Selvam"
CONTACT_HI = "Ramesh"
ORDERED = 30
RECEIVED = 20
DAMAGED = 2
SHORTAGE_RATE_INR = 560
DAMAGE_RATE_INR = 500
DEMO_CORRECTION = "Do nahi, ek damaged hai"

WORD_NUMS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "twentyone": 21, "twentytwo": 22, "twentythree": 23,
    "twentyfour": 24, "twentyfive": 25, "twentysix": 26, "twentyseven": 27,
    "twentyeight": 28, "twentynine": 29, "thirty": 30,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "che": 6, "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "bees": 20, "ikkees": 21, "baees": 22, "teis": 23, "chaubees": 24,
    "pachees": 25, "chhabbees": 26, "sattaees": 27, "atthaees": 28, "untees": 29, "tees": 30,
    "onnu": 1, "oru": 1, "rendu": 2, "moonu": 3, "naalu": 4, "anju": 5,
    "aaru": 6, "ezhu": 7, "ettu": 8, "onbathu": 9, "pathu": 10,
    "irubathu": 20, "irupathi": 20,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5,
    "छह": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "बीस": 20, "बाईस": 22,
    "ஒரு": 1, "ஒன்னு": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூணு": 3, "நாலு": 4,
}


def variance_parts(ordered, received, damaged):
    shortage = max(int(ordered) - int(received), 0)
    damaged = max(int(damaged), 0)
    shortage_value = shortage * SHORTAGE_RATE_INR
    damaged_value = damaged * DAMAGE_RATE_INR
    return {
        "shortage_crates": shortage,
        "shortage_value_inr": shortage_value,
        "damaged_value_inr": damaged_value,
        "variance_inr": shortage_value + damaged_value,
    }


def dispute_drafts(row):
    received = int(row["received_crates"])
    damaged = int(row["damaged_crates"])
    ordered = int(row["ordered_crates"])
    shortage = max(ordered - received, 0)
    variance = int(row["variance_inr"])
    tamil = (
        f"{CONTACT_TA} அண்ணா, இன்று காலை FreshCrate டெலிவரி: {ordered} க்ரேட் ஆர்டர், "
        f"{received} வந்தது, {damaged} சேதம். குறைவு {shortage} க்ரேட். "
        f"திறந்த டெலிவரி வேறுபாடு ₹{variance}. ஸ்பைஸ் கோர்ட்யார்ட், இந்திராநகர். Confirm பண்ணுங்க."
    )
    hindi = (
        f"{CONTACT_HI} जी, आज सुबह FreshCrate डिलीवरी: {ordered} क्रेट ऑर्डर, "
        f"{received} मिले, {damaged} खराब. कमी {shortage} क्रेट. "
        f"खुला डिलीवरी अंतर ₹{variance}. स्पाइस कोर्टयार्ड, इंदिरानगर. कृपया कन्फर्म करें."
    )
    return [
        {"language": "ta-IN", "channel": "whatsapp", "supplier_name": SUPPLIER_NAME,
         "draft_text": tamil, "status": "draft_pending_manager_send"},
        {"language": "hi-IN", "channel": "whatsapp", "supplier_name": SUPPLIER_NAME,
         "draft_text": hindi, "status": "draft_pending_manager_send"},
    ]


def _row_payload(ordered, received, damaged, status="open"):
    parts = variance_parts(ordered, received, damaged)
    row = {
        "delivery_id": DELIVERY_ID,
        "outlet_id": OUTLET_ID,
        "supplier_name": SUPPLIER_NAME,
        "item_name": "Morning produce crates",
        "ordered_crates": ordered,
        "received_crates": received,
        "damaged_crates": damaged,
        "shortage_crates": parts["shortage_crates"],
        "shortage_rate_inr": SHORTAGE_RATE_INR,
        "damage_rate_inr": DAMAGE_RATE_INR,
        "shortage_value_inr": parts["shortage_value_inr"],
        "damaged_value_inr": parts["damaged_value_inr"],
        "variance_inr": parts["variance_inr"],
        "status": status,
        "updated_at": state.now_ist(),
    }
    drafts = dispute_drafts(row)
    row["dispute_ta"] = drafts[0]["draft_text"]
    row["dispute_hi"] = drafts[1]["draft_text"]
    return row


def seed_delivery():
    row = _row_payload(ORDERED, RECEIVED, DAMAGED)
    with state._lock:
        c = state.conn()
        c.execute("DELETE FROM delivery_audit")
        c.execute("DELETE FROM delivery_checks")
        c.execute(
            """INSERT INTO delivery_checks (
                delivery_id, outlet_id, supplier_name, item_name, ordered_crates, received_crates,
                damaged_crates, shortage_crates, shortage_rate_inr, damage_rate_inr,
                shortage_value_inr, damaged_value_inr, variance_inr, status,
                dispute_ta, dispute_hi, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                row["delivery_id"], row["outlet_id"], row["supplier_name"], row["item_name"],
                row["ordered_crates"], row["received_crates"], row["damaged_crates"], row["shortage_crates"],
                row["shortage_rate_inr"], row["damage_rate_inr"], row["shortage_value_inr"],
                row["damaged_value_inr"], row["variance_inr"], row["status"],
                row["dispute_ta"], row["dispute_hi"], row["updated_at"],
            ),
        )
        c.execute(
            """INSERT INTO delivery_audit (delivery_id, source, transcript, entry, variance_before_inr,
               variance_after_inr, created_at) VALUES (?,?,?,?,?,?,?)""",
            (DELIVERY_ID, "seed", "",
             "Morning delivery check opened: 30 ordered, 20 received, 2 damaged, open variance ₹6,600",
             6600, 6600, state.now_ist()),
        )
        c.commit()
    return current_delivery()


def ensure_delivery():
    state.conn()
    found = state.rows("SELECT 1 FROM delivery_checks LIMIT 1")
    if not found:
        seed_delivery()


def current_delivery():
    ensure_tables_only()
    rows = state.rows("SELECT * FROM delivery_checks WHERE delivery_id=?", (DELIVERY_ID,))
    if not rows:
        return None
    row = rows[0]
    row["dispute_drafts"] = dispute_drafts(row)
    row["audit"] = state.rows("SELECT * FROM delivery_audit ORDER BY id DESC LIMIT 12")
    return row


def ensure_tables_only():
    state.conn()


def active_delivery():
    ensure_delivery()
    row = current_delivery()
    if row and row.get("status") == "open":
        return row
    return None


def _norm(text):
    text = (text or "").strip().lower()
    text = text.replace("₹", " ")
    text = re.sub(r"[\"'`]", "", text)
    return re.sub(r"\s+", " ", text)


def _token_number(token):
    if token is None:
        return None
    token = str(token).strip().lower().replace("-", "").replace(" ", "")
    if re.fullmatch(r"\d+", token):
        return int(token)
    return WORD_NUMS.get(token)


def _find_number(text):
    m = re.search(r"\d+", text)
    if m:
        return int(m.group(0))
    for word, value in sorted(WORD_NUMS.items(), key=lambda kv: -len(kv[0])):
        if re.search(r"(^|[^a-z\u0900-\u097f\u0b80-\u0bff])" + re.escape(word) + r"([^a-z\u0900-\u097f\u0b80-\u0bff]|$)", text):
            return value
    return None


def looks_like_correction(text):
    if not active_delivery():
        return False
    t = _norm(text)
    if not t:
        return False
    classic = ("mutton" in t or "biryani" in t) and ("paneer" in t or "rooftop" in t)
    delivery_markers = (
        "damaged", "damage", "kharab", "சேத", "खराब", "crate", "crates", "क्रेट", "க்ரேட்",
        "arrived", "received", "aaye", "mile", "delivery", "डिलीवरी", "டெலிவரி",
    )
    if any(m in t for m in delivery_markers):
        return True
    # Kitchen mid-note lines such as "Paneer nahi, sirf Mutton Biryani 86" are not vendor corrections.
    import corrections
    if corrections.looks_like_mid_note(text):
        return False
    markers = (
        "nahi", "nahin", "not ", "actually", "arrived", "received", "aaye", "mile",
        "delivery", "डिलीवरी", "டெலிவரி",
    )
    if classic and not any(m in t for m in ("nahi", "actually")):
        return False
    return any(m in t for m in markers)


def parse_correction(text):
    """Deterministic multilingual parser. Returns corrected counts or raises ValueError."""
    t = _norm(text)
    damaged = None
    received = None

    # "do nahi, ek damaged hai" / "not two, one is damaged" / "दो नहीं, एक खराब"
    corr = re.search(
        r"(?:(?:do|two|rendu|இரண்டு|दो)\s+)?"
        r"(?:nahi|nahin|not|नहीं|இல்ல)"
        r".{0,24}?"
        r"(\d+|ek|one|oru|onnu|एक|ஒரு|ஒன்னு)"
        r".{0,16}?"
        r"(?:damaged|damage|kharab|खराब|சேத)?",
        t,
    )
    if corr:
        damaged = _token_number(corr.group(1))

    if damaged is None:
        m = re.search(
            r"(?:only\s+)?(\d+|ek|one|do|two|teen|oru|onnu|rendu|एक|दो|ஒரு|இரண்டு)\s+"
            r"(?:crate[s]?\s+)?(?:is\s+|are\s+)?(?:damaged|damage|kharab|खराब)",
            t,
        )
        if m:
            damaged = _token_number(m.group(1))
    if damaged is None:
        m = re.search(
            r"(?:damaged|damage|kharab|खराब|சேதம்)\D{0,12}(\d+|ek|one|do|two|एक|दो|ஒரு)",
            t,
        )
        if m:
            damaged = _token_number(m.group(1))

    m = re.search(
        r"(\d+|twenty[\s-]?two|baees|बाईस)\s*(?:crate[s]?|क्रेट|க்ரேட்)?\s*"
        r"(?:arrived|received|aaye|aaya|mile|vandhuchu|வந்த)",
        t,
    )
    if m:
        received = _token_number(m.group(1).replace(" ", "").replace("-", ""))
    if received is None:
        m = re.search(r"(?:arrived|received|aaye|mile)\D{0,12}(\d+)", t)
        if m:
            received = int(m.group(1))

    if damaged is None and received is None:
        raise ValueError("Could not read a delivery correction from that note")
    return {"damaged_crates": damaged, "received_crates": received, "parser": "deterministic"}


EXTRACT_SYSTEM = """You extract a kitchen delivery receiving correction for Spice Courtyard Indiranagar.
The manager is correcting an open morning crate delivery check.
Return ONLY compact JSON:
{"damaged_crates": <int or null>, "received_crates": <int or null>}
Rules:
- "Do nahi, ek damaged hai" / "not two, one is damaged" / "only 1 crate damaged" => damaged_crates 1
- "Actually 22 crates arrived, 1 damaged" => received_crates 22 and damaged_crates 1
- Leave a field null if the note does not correct it.
- No prose.
"""


def extract_correction(transcript):
    if not demo.live_mode():
        parsed = parse_correction(transcript)
        parsed["model"] = "deterministic"
        parsed["ms"] = 1
        parsed["cost_inr"] = 0.0
        return parsed
    try:
        result = sarvam.chat(
            [{"role": "system", "content": EXTRACT_SYSTEM},
             {"role": "user", "content": transcript}],
            model=sarvam.LLM_EXTRACT_MODEL, max_tokens=200, temperature=0.0,
            reasoning_effort="none", response_format={"type": "json_object"},
        )
        data = json.loads(result["content"] or "{}")
        damaged = data.get("damaged_crates")
        received = data.get("received_crates")
        if damaged is None and received is None:
            raise ValueError("empty llm correction")
        return {
            "damaged_crates": None if damaged is None else int(damaged),
            "received_crates": None if received is None else int(received),
            "parser": "sarvam-105b",
            "model": result["model"],
            "ms": result["ms"],
            "cost_inr": result["cost_inr"],
            "prompt_tokens": result["prompt_tokens"],
            "completion_tokens": result["completion_tokens"],
        }
    except Exception:
        parsed = parse_correction(transcript)
        parsed["model"] = "deterministic_fallback"
        parsed["ms"] = 1
        parsed["cost_inr"] = 0.0
        return parsed


def apply_correction(delta, source, transcript):
    before = active_delivery()
    if not before:
        raise ValueError("No open delivery receiving check to correct")
    before_saved = state.metrics()["procrastination_tax_saved_inr"]
    received = before["received_crates"] if delta.get("received_crates") is None else int(delta["received_crates"])
    damaged = before["damaged_crates"] if delta.get("damaged_crates") is None else int(delta["damaged_crates"])
    if received < 0 or damaged < 0:
        raise ValueError("counts cannot be negative")
    if received > before["ordered_crates"]:
        raise ValueError("received crates cannot exceed ordered crates")
    if damaged > received:
        raise ValueError("damaged crates cannot exceed received crates")
    after = _row_payload(before["ordered_crates"], received, damaged)
    changes = []
    if damaged != before["damaged_crates"]:
        changes.append(f"damaged crates {before['damaged_crates']} → {damaged}")
    if received != before["received_crates"]:
        changes.append(f"received crates {before['received_crates']} → {received}")
    if not changes:
        changes.append("counts unchanged")
    entry = (
        f"Live voice correction: {', '.join(changes)} "
        f"(variance ₹{int(before['variance_inr']):,} → ₹{int(after['variance_inr']):,})"
    )
    with state._lock:
        c = state.conn()
        c.execute(
            """UPDATE delivery_checks SET received_crates=?, damaged_crates=?, shortage_crates=?,
               shortage_value_inr=?, damaged_value_inr=?, variance_inr=?, dispute_ta=?, dispute_hi=?,
               updated_at=? WHERE delivery_id=?""",
            (after["received_crates"], after["damaged_crates"], after["shortage_crates"],
             after["shortage_value_inr"], after["damaged_value_inr"], after["variance_inr"],
             after["dispute_ta"], after["dispute_hi"], after["updated_at"], DELIVERY_ID),
        )
        c.execute(
            """INSERT INTO delivery_audit (delivery_id, source, transcript, entry, variance_before_inr,
               variance_after_inr, created_at) VALUES (?,?,?,?,?,?,?)""",
            (DELIVERY_ID, source, transcript, entry, before["variance_inr"], after["variance_inr"], state.now_ist()),
        )
        c.commit()
    state.log_event("loop1_correct", source, transcript, {"audit": entry, "variance_before_inr": before["variance_inr"],
                                                          "variance_after_inr": after["variance_inr"]})
    state.log_causality(
        "Vendor check",
        f"FreshCrate correction · variance ₹{int(before['variance_inr']):,} → ₹{int(after['variance_inr']):,}",
        {"before": before["variance_inr"], "after": after["variance_inr"], "transcript": transcript},
        badge="Lie 3",
    )
    return {
        "before": {
            "received_crates": before["received_crates"],
            "damaged_crates": before["damaged_crates"],
            "variance_inr": before["variance_inr"],
            "saved_tonight_inr": before_saved,
        },
        "after_row": current_delivery(),
        "audit_entry": entry,
        "variance_before_inr": before["variance_inr"],
        "variance_after_inr": after["variance_inr"],
    }


def run_correction(audio=None, filename="note.webm", content_type="audio/webm", transcript=None,
                   source="browser_mic"):
    t0 = time.perf_counter()
    stt = None
    sample = not demo.live_mode()
    if audio is not None:
        if sample:
            raise demo.DemoModeError(
                "Demo mode: live correction audio needs SARVAM_API_KEY. "
                "Use the Voice Correction Demo button or type the correction."
            )
        stt = sarvam.transcribe(audio, filename=filename, content_type=content_type, mode="codemix")
        transcript = stt["transcript"]
    transcript = (transcript or "").strip()
    if not transcript:
        raise ValueError("No correction speech detected")
    before_saved = state.metrics()["procrastination_tax_saved_inr"]
    delta = extract_correction(transcript)
    applied = apply_correction(delta, source, transcript)
    after_saved = state.metrics()["procrastination_tax_saved_inr"]
    total = int((time.perf_counter() - t0) * 1000)
    cost = (stt["cost_inr"] if stt else 0) + (delta.get("cost_inr") or 0)
    state.log_telemetry({
        "loop": "loop1_correct", "source": source, "language": (stt or {}).get("language_code"),
        "stt_ms": stt["ms"] if stt else None, "llm_ms": delta.get("ms"), "total_ms": total,
        "audio_seconds": (stt or {}).get("audio_seconds"),
        "prompt_tokens": delta.get("prompt_tokens"), "completion_tokens": delta.get("completion_tokens"),
        "cost_inr": cost, "detail": {"transcript": transcript, "delta": delta, "audit": applied["audit_entry"]},
    })
    delivery = current_delivery()
    return {
        "kind": "delivery_correction",
        "transcript": transcript,
        "language_detected": (stt or {}).get("language_code"),
        "parser": delta.get("parser"),
        "corrected": {
            "received_crates": delta.get("received_crates"),
            "damaged_crates": delta.get("damaged_crates"),
        },
        "recalculation": {
            "variance_before_inr": applied["variance_before_inr"],
            "variance_after_inr": applied["variance_after_inr"],
            "saved_before_inr": before_saved,
            "saved_after_inr": after_saved,
            "damaged_before": applied["before"]["damaged_crates"],
            "damaged_after": delivery["damaged_crates"],
            "received_before": applied["before"]["received_crates"],
            "received_after": delivery["received_crates"],
            "banner": f"₹{int(applied['variance_before_inr']):,} → ₹{int(applied['variance_after_inr']):,}",
        },
        "audit_entry": applied["audit_entry"],
        "dispute_drafts": delivery["dispute_drafts"],
        "delivery": delivery,
        "timing": {"stt_ms": stt["ms"] if stt else None, "llm_ms": delta.get("ms"), "total_ms": total},
        "models": {"stt": stt["model"] if stt else None, "llm": delta.get("model")},
        "cost_inr": round(cost, 4),
        "source": source,
        "mode": "demo" if sample else "live",
        "state": state.snapshot(),
    }

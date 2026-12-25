"""Sample/demo mode used when SARVAM_API_KEY is not configured.

The published app must boot and the Day 1 demo buttons must still update the board
before a live Sarvam key is added. Fixture audio is recognised by SHA-256; typed
notes that match the locked demo script use the same deterministic updates.
"""
import hashlib
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures")

LOOP1_TRANSCRIPT = (
    "Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, "
    "Mutton Biryani khatam, Paneer 3 kg bacha hai."
)
LOOP1_TRANSCRIPT_LIVE = (
    "Indiranagar rooftop full for 8 PM, Koramangala Larundu 6-top free. "
    "Mutton Biryani khatam. Paneer 3 kg bacha hai."
)
LOOP3_QUESTION = "இன்னைக்கு நைட் எப்படி இருக்கு? How's tonight looking?"

LOOP1_UPDATES = [
    {"kind": "table_status", "outlet_id": "indiranagar", "zone": "rooftop", "slot": "20:00",
     "status": "booked", "capacity": None, "count": None, "scope": "zone_all"},
    {"kind": "table_status", "outlet_id": "koramangala", "zone": "rooftop", "slot": "20:00",
     "status": "free", "capacity": 6, "count": 2, "scope": "some"},
    {"kind": "stock_count", "outlet_id": "indiranagar", "item_id": "MB",
     "physical_count": 0, "unit": "portions", "mark_86": True},
    {"kind": "stock_count", "outlet_id": "indiranagar", "item_id": "PT",
     "physical_count": 3, "unit": "kg", "mark_86": False},
]

# Fixture hashes from the Day 1 bundle.
FIXTURE_TRANSCRIPTS = {
    "7879684c700f2027c25bb6933f08dcb6a29a42032a2acaaa562d62b3cdd5637d": {
        "transcript": LOOP1_TRANSCRIPT_LIVE, "language_code": "ta-IN", "kind": "loop1",
    },
    "e40b7668743576b5a2ddcae413071e041b632ebb272af3eebe9a4b7fda3685e9": {
        "transcript": LOOP1_TRANSCRIPT, "language_code": "en-IN", "kind": "loop1",
    },
    "890515ccc3cf71e274af48fdd0580b712c58db487fd6a6316aa50187ea47a6e3": {
        "transcript": LOOP1_TRANSCRIPT_LIVE, "language_code": "ta-IN", "kind": "loop1",
    },
    "9a9121fc7b6f4cf56b970c8689dada6b921d5fc7b577c103e6696a1a8dfa34b3": {
        "transcript": LOOP3_QUESTION, "language_code": "ta-IN", "kind": "loop3",
    },
    "75c3f7c2840abd50d9aa683605219b97129f98ac7bc5f3fb198ae09d9857918e": {
        "transcript": LOOP3_QUESTION, "language_code": "ta-IN", "kind": "loop3",
    },
}


class DemoModeError(ValueError):
    pass


def key_present():
    return bool((os.environ.get("SARVAM_API_KEY") or "").strip())


def live_mode():
    return key_present()


def fixture_bytes(name):
    path = os.path.join(FIXTURES, os.path.basename(name))
    with open(path, "rb") as f:
        return f.read()


def recognise_audio(audio):
    if not audio:
        return None
    digest = hashlib.sha256(audio).hexdigest()
    hit = FIXTURE_TRANSCRIPTS.get(digest)
    if hit:
        return dict(hit, sha256=digest, audio_seconds=None, ms=12, cost_inr=0.0, model="demo-fixture")
    return None


def transcribe_or_explain(audio, filename="note.webm"):
    hit = recognise_audio(audio)
    if hit:
        from normalize import normalize_transcript
        hit["transcript"] = normalize_transcript(hit.get("transcript") or "")
        return hit
    raise DemoModeError(
        "Demo mode: live microphone audio needs SARVAM_API_KEY. "
        "Use Play demo note / Play Tamil/English question, or type the note."
    )


def _norm(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def looks_like_loop1_demo(transcript):
    t = _norm(transcript)
    keys = ("indiranagar", "koramangala", "mutton", "paneer")
    return all(k in t for k in keys)


def extract_updates(transcript):
    """Deterministic extraction for demo/sample mode. Returns (updates, fake_llm_meta)."""
    t0 = time.perf_counter()
    text = transcript or ""
    if looks_like_loop1_demo(text):
        updates = [dict(u) for u in LOOP1_UPDATES]
    else:
        updates = _heuristic_updates(text)
    ms = int((time.perf_counter() - t0) * 1000) or 1
    meta = {
        "status": 200,
        "content": "",
        "tool_calls": [],
        "finish_reason": "stop",
        "ms": ms,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "cost_inr": 0.0,
        "model": "demo-sample",
    }
    return updates, meta


def _heuristic_updates(text):
    t = _norm(text)
    updates = []
    if "indiranagar" in t and "rooftop" in t and any(w in t for w in ("full", "booked", "no tables")):
        updates.append({"kind": "table_status", "outlet_id": "indiranagar", "zone": "rooftop",
                        "slot": "20:00", "status": "booked", "capacity": None, "count": None, "scope": "zone_all"})
    if "koramangala" in t and ("6-top" in t or "6 top" in t or "six top" in t) and "free" in t:
        updates.append({"kind": "table_status", "outlet_id": "koramangala", "zone": "rooftop",
                        "slot": "20:00", "status": "free", "capacity": 6, "count": 2, "scope": "some"})
    left = re.search(r"mutton biryani[^\d]{0,24}(\d+(?:\.\d+)?)\s*(?:portions?|left|bacha|than)?", t)
    if left and "86" not in t[left.start():left.end() + 8]:
        updates.append({"kind": "stock_count", "outlet_id": "indiranagar", "item_id": "MB",
                        "physical_count": float(left.group(1)), "unit": "portions", "mark_86": False})
    elif "mutton biryani" in t and any(w in t for w in ("khatam", "finished", "over", "86")):
        updates.append({"kind": "stock_count", "outlet_id": "indiranagar", "item_id": "MB",
                        "physical_count": 0, "unit": "portions", "mark_86": True})
    if ("paneer" in t or "पनीर" in text or "பன்னீர்" in text) and "86" in t:
        updates.append({"kind": "stock_count", "outlet_id": "indiranagar", "item_id": "PT",
                        "physical_count": 0, "unit": "kg", "mark_86": True})
    if ("butter chicken" in t or "बटर चिकन" in text or "பட்டர் சிக்கன்" in text) and "86" in t:
        updates.append({"kind": "stock_count", "outlet_id": "indiranagar", "item_id": "BC",
                        "physical_count": 0, "unit": "portions", "mark_86": True})
    m = re.search(r"paneer(?: tikka)?[^\d]{0,24}(\d+(?:\.\d+)?)\s*kg", t)
    if m:
        updates.append({"kind": "stock_count", "outlet_id": "indiranagar", "item_id": "PT",
                        "physical_count": float(m.group(1)), "unit": "kg", "mark_86": False})
    table_num = re.search(r"table\s*#?\s*(\d{1,2})", t)
    table_id = re.search(r"\b((?:ind|kor)-[ir]\d+)\b", t)
    if table_num or table_id or "sharma" in t:
        slot = "20:30" if ("8:30" in t or "20:30" in t) else "20:00"
        status = "held_walkin" if any(w in t for w in ("hold", "held")) else "booked"
        updates.append({
            "kind": "table_status", "outlet_id": "indiranagar", "zone": None, "slot": slot,
            "status": status, "capacity": None, "count": 1, "scope": "one",
            "table_number": int(table_num.group(1)) if table_num else None,
            "table_id": table_id.group(1).upper() if table_id else None,
            "guest_name": "Sharma" if "sharma" in t else None,
        })
    return updates


def brief_text(facts, language):
    saved = facts.get("procrastination_tax_saved_inr") or 0
    variance = facts.get("variance_caught_inr") or 0
    drafts = facts.get("supplier_restock_drafts_ready") or 0
    violations = facts.get("guardrail_violations") or 0
    rescued = facts.get("rescued_bookings_inr") or 0
    if language == "ta-IN":
        parts = ["இன்னைக்கு ரெண்டு Spice Courtyard outlet-ம் ஒழுங்கா இருக்கு."]
        if variance:
            parts.append(f"ஒரு variance பிடிக்கப்பட்டது, Mutton Biryani, {variance} rupees.")
        else:
            parts.append("இன்னும் stock variance எதுவும் பிடிக்கவில்லை.")
        if rescued:
            parts.append(f"Rescued bookings {rescued} rupees.")
        parts.append(f"{drafts} supplier restock drafts ரெடியா இருக்கு, நீங்க send பண்ணலாம்.")
        parts.append(f"Guardrail violations: {violations}.")
        parts.append(f"Procrastination tax saved tonight: {saved} rupees.")
        return " ".join(parts)
    if language == "hi-IN":
        v = (f"एक variance पकड़ा गया, कीमत {variance} rupees. " if variance
             else "अभी कोई stock variance नहीं पकड़ा गया. ")
        r = f"Rescued bookings {rescued} rupees. " if rescued else ""
        return (f"आज रात दोनों Spice Courtyard outlets ठीक चल रहे हैं. {v}{r}"
                f"{drafts} supplier restock drafts भेजने के लिए तैयार हैं. "
                f"Guardrail violations: {violations}. "
                f"Procrastination tax saved tonight: {saved} rupees.")
    v = (f"One variance was caught, worth {variance} rupees. "
         if variance else "No stock variance has been caught yet. ")
    r = f"Rescued bookings add {rescued} rupees. " if rescued else ""
    return (f"Tonight both Spice Courtyard outlets are on track. {v}{r}"
            f"{drafts} supplier restock drafts are ready for you to send. "
            f"Guardrail violations: {violations}. "
            f"Procrastination tax saved tonight: {saved} rupees.")


def brief_audio(language):
    if language == "hi-IN":
        name = "loop3_brief_text_hi.wav"
    elif language == "en-IN":
        name = "loop3_brief_text_en.wav"
    else:
        name = "loop3_brief_reply.wav"
    audio = fixture_bytes(name)
    return {
        "status": 200,
        "audio": audio,
        "ms": 8,
        "chars": 0,
        "cost_inr": 0.0,
        "model": "demo-fixture",
        "speaker": "gokul_ta_narration" if language == "ta-IN" else "shubh_enhi_companion",
    }

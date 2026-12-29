"""Thin Sarvam API client (stdlib only). The key is read from SARVAM_API_KEY and never logged."""
import base64
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid

from languages import CODES, speaker_for

BASE = "https://api.sarvam.ai"

STT_MODEL = "saaras:v4"
LLM_EXTRACT_MODEL = "sarvam-105b"            # reasoning_effort=none for fast structured extraction
LLM_BRIEF_MODEL = "sarvam-105b-conversations"  # low-latency dialogue model
TTS_MODEL = "bulbul:v4-flash"
TRANSLATE_MODEL = "mayura:v1"
TRANSLATE_FALLBACK_MODEL = "sarvam-translate:v1"
DOC_AI_MODEL = "sarvam-vision-v1"
PRISM_MODEL = "sarvam-prism"

PRISM_QUESTIONS = {
    "mid_note_undo": {
        "type": "noul",
        "instructions": "Does the speaker retract or undo an earlier item update mid-message?",
    },
    "escalate_telegram": {
        "type": "noul",
        "instructions": "Should this event immediately alert the floor manager on Telegram?",
    },
    "urgency": {
        "type": "choice",
        "instructions": "Classify operational urgency for dinner service.",
        "criteria": {
            "routine": "Normal dinner service update",
            "rush_hour_priority": "Needs attention during rush hour",
            "critical_vip_or_allergy": "VIP, allergy, or safety critical",
        },
    },
    "service_impact": {
        "type": "score",
        "instructions": "Rate immediate guest impact from 1 (low) to 5 (high).",
        "criteria": ["1 low", "2", "3", "4", "5 high"],
    },
}

# Published PAYG rates (sarvam-api-notes.md), excl. GST. Used only to price measured usage.
RATE_STT_PER_MIN = 0.49
RATE_TTS_FLASH_PER_1K_CHARS = 2.00
RATE_LLM_IN_PER_M = 10.0
RATE_LLM_OUT_PER_M = 25.0
RATE_TRANSLATE_PER_1K_CHARS = 0.50
RATE_DOC_AI_EXTRACT_PER_PAGE = 1.00

KEYTERMS = [
    "Indiranagar", "Koramangala", "Spice Courtyard", "rooftop", "indoor", "6-top", "10-top",
    "Mutton Biryani", "Paneer Tikka", "Paneer", "Chicken Biryani", "Butter Chicken", "Chicken 65",
    "Ghee Roast Mutton", "Meen Kuzhambu", "Dal Makhani", "Masala Dosa", "Filter Coffee",
    "khatam", "rendu", "bacha hai", "86", "kg", "KOR-R4", "restock", "supplier",
]


class SarvamError(Exception):
    pass


def _key():
    k = os.environ.get("SARVAM_API_KEY")
    if not k:
        raise SarvamError("SARVAM_API_KEY is not set in the environment")
    return k


def _post(path, data, headers, timeout=60):
    req = urllib.request.Request(BASE + path, data=data, headers={"api-subscription-key": _key(), **headers})
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")[:400]
        raise SarvamError(f"{path} HTTP {e.code}: {msg}")
    except urllib.error.URLError as e:
        raise SarvamError(f"{path} network error: {e.reason}")
    return status, body, int((time.perf_counter() - t) * 1000)


def _get(path, timeout=30):
    req = urllib.request.Request(BASE + path, headers={"api-subscription-key": _key()})
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")[:400]
        raise SarvamError(f"{path} HTTP {e.code}: {msg}")
    except urllib.error.URLError as e:
        raise SarvamError(f"{path} network error: {e.reason}")
    return status, body, int((time.perf_counter() - t) * 1000)


def audio_duration_seconds(data: bytes, suffix=".bin"):
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            f.write(data)
            p = f.name
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                             capture_output=True, text=True, timeout=15).stdout.strip()
        os.unlink(p)
        return round(float(out), 2)
    except Exception:
        return None


def dictate_clip(audio: bytes, filename="note.webm", content_type="audio/webm", names=(), output_rules=None, language_code=None):
    """Sarvam Dictate, for a clip of up to 30 seconds. Returns the finished text and, with output_rules, a second text made from it."""
    b = uuid.uuid4().hex
    fields = {"mode": "codemix"}
    words = list(dict.fromkeys(n for n in names if n))[:200]
    if words:
        fields["vocabulary"] = json.dumps([{"word": w} for w in words], ensure_ascii=False)
    if output_rules:
        fields["output_rules"] = output_rules
    if language_code in CODES:
        fields["language_code"] = language_code
    body = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'.encode() for n, v in fields.items())
    body += (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
             f'Content-Type: {content_type}\r\n\r\n').encode() + audio + f"\r\n--{b}--\r\n".encode()
    _, raw, ms = _post("/v2/dictate", body, {"Content-Type": f"multipart/form-data; boundary={b}"}, timeout=20)
    d = json.loads(raw)
    out = d.get("output") or {}
    return {
        "transcript": (d.get("text") or d.get("transcript") or "").strip(),
        "output": (out.get("text") or "").strip() if not out.get("degraded") else "",
        "language_code": d.get("language_code"),
        "model": d.get("model") or "dictate",
        "ms": ms,
    }


def transcribe(audio: bytes, filename="note.webm", content_type="audio/webm", mode="codemix", language_code="unknown"):
    if language_code not in CODES and language_code not in ("unknown", "auto"):
        language_code = "unknown"
    b = uuid.uuid4().hex
    parts = []

    def field(n, v):
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'.encode())

    field("model", STT_MODEL)
    field("mode", mode)
    field("language_code", language_code)
    field("keyterms", json.dumps(KEYTERMS))
    parts.append((f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                  f'Content-Type: {content_type}\r\n\r\n').encode() + audio + b"\r\n")
    body = b"".join(parts) + f"--{b}--\r\n".encode()
    status, raw, ms = _post("/speech-to-text", body, {"Content-Type": f"multipart/form-data; boundary={b}"})
    d = json.loads(raw)
    suffix = os.path.splitext(filename)[1] or ".bin"
    secs = audio_duration_seconds(audio, suffix)
    from normalize import normalize_transcript
    return {
        "status": status,
        "transcript": normalize_transcript(d.get("transcript") or ""),
        "language_code": d.get("language_code"),
        "language_probability": d.get("language_probability"),
        "ms": ms,
        "audio_seconds": secs,
        "cost_inr": round((secs or 0) / 60 * RATE_STT_PER_MIN, 4),
        "model": STT_MODEL,
    }


def chat(messages, model=LLM_EXTRACT_MODEL, max_tokens=800, temperature=0.1, reasoning_effort="none",
         response_format=None, tools=None, tool_choice=None):
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    if reasoning_effort is not None and model != "sarvam-105b-conversations":
        body["reasoning_effort"] = reasoning_effort
    if response_format:
        body["response_format"] = response_format
    if tools:
        body["tools"] = tools
    if tool_choice:
        body["tool_choice"] = tool_choice
    status, raw, ms = _post("/v2/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    d = json.loads(raw)
    ch = d["choices"][0]
    msg = ch.get("message", {})
    usage = d.get("usage") or {}
    pin = usage.get("prompt_tokens", 0) or 0
    pout = usage.get("completion_tokens", 0) or 0
    return {
        "status": status,
        "content": msg.get("content") or "",
        "tool_calls": msg.get("tool_calls") or [],
        "finish_reason": ch.get("finish_reason"),
        "ms": ms,
        "prompt_tokens": pin,
        "completion_tokens": pout,
        "cost_inr": round(pin / 1e6 * RATE_LLM_IN_PER_M + pout / 1e6 * RATE_LLM_OUT_PER_M, 5),
        "model": model,
    }


TTS_VOICES = {code: speaker_for(code) for code in CODES}


def tts(text, language_code="en-IN", speaker=None):
    lang = language_code if language_code in TTS_VOICES else "en-IN"
    chosen = speaker or TTS_VOICES.get(lang, "shubh_enhi_companion")
    body = {
        "text": text[:2400],
        "language_code": lang,
        "model": TTS_MODEL,
        "speaker": chosen,
        "speech_sample_rate": 22050,
        "pace": 1.15,
        "enable_preprocessing": True,
    }
    try:
        status, raw, ms = _post("/text-to-speech", json.dumps(body).encode(), {"Content-Type": "application/json"}, timeout=90)
    except SarvamError:
        if chosen == "shubh_enhi_ads":
            raise
        body["speaker"] = "shubh_enhi_ads"
        status, raw, ms = _post("/text-to-speech", json.dumps(body).encode(), {"Content-Type": "application/json"}, timeout=90)
    d = json.loads(raw)
    audio = base64.b64decode(d["audios"][0])
    return {
        "status": status,
        "audio": audio,
        "ms": ms,
        "chars": len(text),
        "cost_inr": round(len(text) / 1000 * RATE_TTS_FLASH_PER_1K_CHARS, 4),
        "model": TTS_MODEL,
        "speaker": body["speaker"],
        "language_code": lang,
    }


def translate(text, target_language_code, source_language_code="en-IN", model=None):
    """Translate supplier or floor text with Mayura, falling back to Sarvam Translate."""
    target = target_language_code if target_language_code in CODES else "en-IN"
    source = source_language_code if source_language_code in CODES or source_language_code == "auto" else "en-IN"
    chosen = model or TRANSLATE_MODEL
    payload = {
        "input": (text or "")[:1000 if chosen == TRANSLATE_MODEL else 2000],
        "source_language_code": source,
        "target_language_code": target,
        "model": chosen,
        "mode": "modern-colloquial" if chosen == TRANSLATE_MODEL else "formal",
        "numerals_format": "international",
    }
    t0 = time.perf_counter()
    try:
        status, raw, ms = _post("/translate", json.dumps(payload).encode(), {"Content-Type": "application/json"})
    except SarvamError:
        if chosen == TRANSLATE_FALLBACK_MODEL:
            raise
        payload["model"] = TRANSLATE_FALLBACK_MODEL
        payload["mode"] = "formal"
        payload["input"] = (text or "")[:2000]
        status, raw, ms = _post("/translate", json.dumps(payload).encode(), {"Content-Type": "application/json"})
        chosen = TRANSLATE_FALLBACK_MODEL
    data = json.loads(raw)
    translated = data.get("translated_text") or text
    return {
        "status": status,
        "translated_text": translated,
        "source_language_code": data.get("source_language_code") or source,
        "target_language_code": target,
        "ms": ms or int((time.perf_counter() - t0) * 1000),
        "chars": len(text or ""),
        "cost_inr": round(len(text or "") / 1000 * RATE_TRANSLATE_PER_1K_CHARS, 4),
        "model": chosen,
    }


DOC_AI_SCHEMA = {
    "type": "object",
    "properties": {
        "supplier_name": {"type": "string", "description": "Supplier name printed on the kitchen delivery slip"},
        "outlet_name": {"type": "string", "description": "Restaurant outlet that received the stock"},
        "items": {
            "type": "array",
            "description": "Delivered kitchen stock lines with item name, quantity, and unit",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Ingredient or stock item name"},
                    "quantity": {"type": "number", "description": "Delivered quantity"},
                    "unit": {"type": "string", "description": "Unit such as kg"},
                },
            },
        },
    },
}


def _multipart(fields, files):
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )
    for name, filename, content_type, data in files:
        parts.append(
            (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
             f'Content-Type: {content_type}\r\n\r\n').encode() + data + b"\r\n"
        )
    body = b"".join(parts) + f"--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def document_extract(file_bytes, filename="delivery-slip.png", content_type="image/png", language="en-IN"):
    """Run Sarvam Document AI extract on a kitchen delivery slip and poll until ready."""
    body, ctype = _multipart(
        {
            "schema": json.dumps(DOC_AI_SCHEMA),
            "language": language if language in CODES else "en-IN",
            "output_format": "json",
            "model": DOC_AI_MODEL,
            "mode": "basic",
            "instructions": (
                "This is a kitchen delivery slip for restaurant stock-in. "
                "Extract the supplier, outlet, and each delivered item name with quantity and unit."
            ),
        },
        [("file", filename, content_type, file_bytes)],
    )
    t0 = time.perf_counter()
    status, raw, _ms = _post("/doc-ai/v1/job/extract", body, {"Content-Type": ctype}, timeout=60)
    job = json.loads(raw)
    job_id = job.get("job_id")
    if not job_id:
        raise SarvamError("Document AI extract did not return a job_id")
    terminal = {"completed", "partially_completed", "failed", "rejected"}
    state = job.get("status") or "pending"
    for _ in range(40):
        if state in terminal:
            break
        time.sleep(1)
        _st, raw_status, _ = _get(f"/doc-ai/v1/job/{job_id}/status")
        state = (json.loads(raw_status) or {}).get("status") or state
    if state not in ("completed", "partially_completed"):
        raise SarvamError(f"Document AI job {state}")
    _st, raw_results, _ = _get(f"/doc-ai/v1/job/{job_id}/results")
    results = json.loads(raw_results)
    pages = ((results.get("usage") or {}).get("pages_processed")
             or (results.get("usage") or {}).get("pages_total") or 1)
    return {
        "status": status,
        "job_id": job_id,
        "job_status": state,
        "result": results.get("result") or {},
        "ms": int((time.perf_counter() - t0) * 1000),
        "pages": pages,
        "cost_inr": round(float(pages) * RATE_DOC_AI_EXTRACT_PER_PAGE, 4),
        "model": DOC_AI_MODEL,
    }


def chat_stream(messages, model=LLM_BRIEF_MODEL, max_tokens=220, temperature=0.2):
    """Yield content tokens from sarvam-105b-conversations as they arrive."""
    body = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
    }
    req = urllib.request.Request(
        BASE + "/v2/chat/completions",
        data=json.dumps(body).encode(),
        headers={"api-subscription-key": _key(), "Content-Type": "application/json"},
    )
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            for raw in response:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    data = json.loads(payload)
                except Exception:
                    continue
                delta = (((data.get("choices") or [{}])[0].get("delta") or {}).get("content")) or ""
                if delta:
                    yield delta
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")[:400]
        raise SarvamError(f"/v2/chat/completions stream HTTP {e.code}: {msg}")
    except urllib.error.URLError as e:
        raise SarvamError(f"/v2/chat/completions stream network error: {e.reason}")
    chat_stream.last_ms = int((time.perf_counter() - t) * 1000)


def _noul_prob(answer):
    if not isinstance(answer, dict):
        return None
    if answer.get("noul") is not None:
        return float(answer["noul"])
    probs = answer.get("probabilities") or {}
    if "yes" in probs:
        return float(probs["yes"])
    if "true" in probs:
        return float(probs["true"])
    return None


def parse_prism_response(payload, latency_ms):
    data = payload if isinstance(payload, dict) else {}
    answers = data.get("answers") or {}
    usage = data.get("usage") or {}
    undo = answers.get("mid_note_undo") or {}
    escalate = answers.get("escalate_telegram") or {}
    urgency = answers.get("urgency") or {}
    impact = answers.get("service_impact") or {}
    return {
        "live": True,
        "model": data.get("model") or PRISM_MODEL,
        "latency_ms": int(latency_ms),
        "answers": answers,
        "mid_note_undo": _noul_prob(undo),
        "escalate_telegram": _noul_prob(escalate),
        "urgency": urgency.get("choice"),
        "urgency_confidence": urgency.get("confidence"),
        "urgency_probabilities": urgency.get("probabilities") or {},
        "service_impact": impact.get("score"),
        "service_impact_confidence": impact.get("confidence"),
        "usage": {
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
        },
    }


def prism_fallback(state_text_or_dict):
    return {
        "live": False,
        "model": PRISM_MODEL,
        "latency_ms": 0,
        "answers": {},
        "mid_note_undo": None,
        "escalate_telegram": None,
        "urgency": None,
        "urgency_confidence": None,
        "urgency_probabilities": {},
        "service_impact": None,
        "service_impact_confidence": None,
        "usage": {"input_tokens": None, "output_tokens": None},
        "detail": "SARVAM_API_KEY is not set; Prism fallback is active",
        "state": state_text_or_dict,
    }


def prism_triage(state_text_or_dict):
    """Call Sarvam Prism Decisions API. Fallback only when the key is unset."""
    if not (os.environ.get("SARVAM_API_KEY") or "").strip():
        return prism_fallback(state_text_or_dict)
    body = {
        "model": PRISM_MODEL,
        "state": state_text_or_dict,
        "questions": PRISM_QUESTIONS,
    }
    status, raw, ms = _post(
        "/v2/systemone",
        json.dumps(body, ensure_ascii=False).encode(),
        {"Content-Type": "application/json"},
        timeout=60,
    )
    parsed = parse_prism_response(json.loads(raw), ms)
    parsed["status"] = status
    return parsed


def ping():
    if not (os.environ.get("SARVAM_API_KEY") or "").strip():
        return {"status": 200, "content": "demo", "ms": 0, "model": "demo-sample",
                "mode": "demo", "detail": "SARVAM_API_KEY is not set; sample mode is active"}
    r = chat([{"role": "user", "content": "Reply with the single word ok"}], model="sarvam-105b", max_tokens=200)
    return {"status": r["status"], "content": r["content"].strip(), "ms": r["ms"], "model": r["model"], "mode": "live"}

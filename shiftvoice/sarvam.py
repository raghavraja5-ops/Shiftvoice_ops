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

BASE = "https://api.sarvam.ai"

STT_MODEL = "saaras:v4"
LLM_EXTRACT_MODEL = "sarvam-105b"            # reasoning_effort=none for fast structured extraction
LLM_BRIEF_MODEL = "sarvam-105b-conversations"  # low-latency dialogue model
TTS_MODEL = "bulbul:v4-flash"

# Published PAYG rates (sarvam-api-notes.md), excl. GST. Used only to price measured usage.
RATE_STT_PER_MIN = 0.49
RATE_TTS_FLASH_PER_1K_CHARS = 2.00
RATE_LLM_IN_PER_M = 10.0
RATE_LLM_OUT_PER_M = 25.0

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


def transcribe(audio: bytes, filename="note.webm", content_type="audio/webm", mode="codemix", language_code="unknown"):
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


TTS_VOICES = {
    "ta-IN": "gokul_ta_narration",
    "kn-IN": "chaitra_kn_conversation",
    "hi-IN": "shubh_enhi_companion",
    "en-IN": "shubh_enhi_companion",
}


def tts(text, language_code="en-IN", speaker=None):
    body = {
        "text": text[:2400],
        "language_code": language_code if language_code in TTS_VOICES else "en-IN",
        "model": TTS_MODEL,
        "speaker": speaker or TTS_VOICES.get(language_code, "shubh_enhi_companion"),
        "speech_sample_rate": 22050,
        "pace": 1.1,
    }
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


def ping():
    if not (os.environ.get("SARVAM_API_KEY") or "").strip():
        return {"status": 200, "content": "demo", "ms": 0, "model": "demo-sample",
                "mode": "demo", "detail": "SARVAM_API_KEY is not set; sample mode is active"}
    r = chat([{"role": "user", "content": "Reply with the single word ok"}], model="sarvam-105b", max_tokens=200)
    return {"status": r["status"], "content": r["content"].strip(), "ms": r["ms"], "model": r["model"], "mode": "live"}

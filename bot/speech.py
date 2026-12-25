"""Sarvam calls. The key stays on the server and is never logged or sent to a browser."""
import base64
import json
import os
import re

import requests

from .config import AMBIGUOUS, DISHES, ITEMS, LANGS

BASE = "https://api.sarvam.ai"
HTTP = requests.Session()
HTTP.mount("https://", requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=24))
VOICES = {"ta-IN": "gokul_ta_narration", "kn-IN": "chaitra_kn_conversation", "hi-IN": "shubh_enhi_companion", "en-IN": "shubh_enhi_companion"}
KEYTERMS = ([v["name"] for v in DISHES.values()] + [v["name"] for v in ITEMS.values()] +
            ["khatam", "khatam ho gaya", "do plate bacha hai", "aa gaya", "aadha ghanta", "band hai", "theendhu pochu", "khaali aaytu",
             "Swiggy", "Zomato", "Indiranagar", "Koramangala", "sold out"])[:50]


class SpeechError(Exception):
    pass


def ready():
    return bool(os.environ.get("SARVAM_API_KEY"))


def _call(path, timeout, **kw):
    if not ready():
        raise SpeechError("Voice isn't connected yet. You can still type.")
    try:
        r = HTTP.post(BASE + path, headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]}, timeout=(5, timeout), **kw)
    except requests.RequestException:
        raise SpeechError("I couldn't reach the voice service. Try again, or type it.")
    if r.status_code != 200:
        print("sarvam", path, r.status_code, r.text[:200], flush=True)
        raise SpeechError("The voice service is busy. Try again, or type it.")
    return r.json()


def hear(audio, filename, mime):
    d = _call("/speech-to-text", 25, files={"file": (filename, audio, mime)},
              data={"model": "saaras:v4", "mode": "codemix", "language_code": "unknown", "keyterms": json.dumps(KEYTERMS)})
    return (d.get("transcript") or "").strip(), d.get("language_code") or "en-IN"


def chat(messages, max_tokens=300, temperature=0.01):
    d = _call("/v2/chat/completions", 20, json={"model": "sarvam-105b-conversations", "messages": messages, "max_tokens": max_tokens, "temperature": temperature})
    return (d["choices"][0]["message"].get("content") or "").strip()


def ask_json(system, examples, text, max_tokens=320):
    msgs = [{"role": "system", "content": system}]
    for u, a in examples:
        msgs += [{"role": "user", "content": u}, {"role": "assistant", "content": json.dumps(a, ensure_ascii=False)}]
    raw = chat(msgs + [{"role": "user", "content": text}], max_tokens)
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except ValueError:
        return {}


def speak(text, lang):
    lang = lang if lang in LANGS else "en-IN"
    text = text.replace("₹", " rupees ").replace("*", "").replace("•", "")
    d = _call("/text-to-speech", 40, json={"text": text[:900], "language_code": lang, "model": "bulbul:v4-flash", "speaker": VOICES[lang],
                                           "speech_sample_rate": 22050, "pace": 1.1, "output_audio_codec": "mp3"})
    return base64.b64decode(d["audios"][0])


def translate(text, lang):
    if lang == "en-IN" or lang not in LANGS:
        return text
    try:
        d = _call("/translate", 12, json={"input": text[:900], "source_language_code": "en-IN", "target_language_code": lang,
                                          "model": "mayura:v1", "mode": "modern-colloquial"})
        return d.get("translated_text") or text
    except SpeechError:
        return text


def script_lang(text):
    for lo, hi, lang in (("\u0900", "\u097f", "hi-IN"), ("\u0b80", "\u0bff", "ta-IN"), ("\u0c80", "\u0cff", "kn-IN")):
        if any(lo <= c <= hi for c in text):
            return lang
    return None

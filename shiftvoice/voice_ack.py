"""Cached language-matched acknowledgement clips for live voice turns.

The clips are static WAV files. Playing one never calls Bulbul, so a live turn
can start speaking while Sarvam 105B is still writing the reply.
"""
import os
import threading
import time
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ACK_DIR = os.path.join(ROOT, "bot", "static", "ack")
RATE = 24000

PHRASES = {
    "en-IN": "One moment.",
    "hi-IN": "एक पल।",
    "ta-IN": "ஒரு நிமிஷம்.",
    "te-IN": "ఒక్క క్షణం.",
    "kn-IN": "ಒಂದು ಕ್ಷಣ.",
}

_lock = threading.Lock()
_cache = {}
_latest_ttfa_ms = None


def phrase(language):
    lang = language if language in PHRASES else "en-IN"
    return lang, PHRASES[lang]


def _load(lang):
    path = os.path.join(ACK_DIR, lang + ".wav")
    with wave.open(path, "rb") as handle:
        if handle.getnchannels() != 1 or handle.getsampwidth() != 2 or handle.getframerate() != RATE:
            raise ValueError("ack clip must be 24 kHz mono 16-bit")
        pcm = handle.readframes(handle.getnframes())
    with open(path, "rb") as handle:
        wav = handle.read()
    return {"language": lang, "text": PHRASES[lang], "pcm": pcm, "wav": wav, "cached": True, "live_tts": False}


def clip(language=None):
    """Return the cached ack for this language. The second call is served from memory."""
    lang, _ = phrase(language)
    with _lock:
        found = _cache.get(lang)
        if found is None:
            found = _load(lang)
            _cache[lang] = found
        return found


def warm():
    for lang in PHRASES:
        clip(lang)


def note_ttfa(ms):
    global _latest_ttfa_ms
    _latest_ttfa_ms = int(ms)


def latest_ttfa_ms():
    return _latest_ttfa_ms


def elapsed_ms(started):
    return int((time.perf_counter() - started) * 1000)


warm()

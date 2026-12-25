"""Sarvam language catalog for ShiftVoice OS.

Ten Indian languages plus Indian English. Odia uses od-IN on REST STT, TTS,
Translate, and Document AI.
"""

LANGUAGES = (
    {"code": "hi-IN", "name": "Hindi", "script": "Devanagari"},
    {"code": "ta-IN", "name": "Tamil", "script": "Tamil"},
    {"code": "kn-IN", "name": "Kannada", "script": "Kannada"},
    {"code": "te-IN", "name": "Telugu", "script": "Telugu"},
    {"code": "ml-IN", "name": "Malayalam", "script": "Malayalam"},
    {"code": "mr-IN", "name": "Marathi", "script": "Devanagari"},
    {"code": "gu-IN", "name": "Gujarati", "script": "Gujarati"},
    {"code": "bn-IN", "name": "Bengali", "script": "Bengali"},
    {"code": "pa-IN", "name": "Punjabi", "script": "Gurmukhi"},
    {"code": "od-IN", "name": "Odia", "script": "Odia"},
    {"code": "en-IN", "name": "English", "script": "Latin"},
)

CODES = tuple(item["code"] for item in LANGUAGES)
INDIAN_CODES = tuple(code for code in CODES if code != "en-IN")

# bulbul:v4-flash persona IDs. Odia speaker tags use `or`; language_code stays od-IN.
TTS_SPEAKERS = {
    "hi-IN": "shubh_enhi_companion",
    "en-IN": "shubh_enhi_companion",
    "ta-IN": "gokul_ta_narration",
    "kn-IN": "chaitra_kn_conversation",
    "te-IN": "kavitha_te_conversation",
    "ml-IN": "sreejith_ml_customer",
    "mr-IN": "ishita_mr_conversational",
    "gu-IN": "bhavik_gu_conversation",
    "bn-IN": "arnab_bn_conversation",
    "pa-IN": "anand_pa_conversation",
    "od-IN": "ipsita_or_customer",
}

LANG_PROMPT = {
    "hi-IN": "Hindi, Hinglish is fine",
    "ta-IN": "Tamil, code-mixed with English is fine",
    "kn-IN": "Kannada, code-mixed with English is fine",
    "te-IN": "Telugu, code-mixed with English is fine",
    "ml-IN": "Malayalam, code-mixed with English is fine",
    "mr-IN": "Marathi, code-mixed with English is fine",
    "gu-IN": "Gujarati, code-mixed with English is fine",
    "bn-IN": "Bengali, code-mixed with English is fine",
    "pa-IN": "Punjabi, code-mixed with English is fine",
    "od-IN": "Odia, code-mixed with English is fine",
    "en-IN": "Indian English",
}

SCRIPT_RANGES = (
    ("ta-IN", "\u0B80", "\u0BFF"),
    ("te-IN", "\u0C00", "\u0C7F"),
    ("kn-IN", "\u0C80", "\u0CFF"),
    ("ml-IN", "\u0D00", "\u0D7F"),
    ("gu-IN", "\u0A80", "\u0AFF"),
    ("bn-IN", "\u0980", "\u09FF"),
    ("pa-IN", "\u0A00", "\u0A7F"),
    ("od-IN", "\u0B00", "\u0B7F"),
)


def normalize_code(value, default="en-IN"):
    code = (value or "").strip()
    if code in ("or-IN", "od"):
        code = "od-IN"
    if code in CODES:
        return code
    return default


def is_supported(value):
    return normalize_code(value, default="") in CODES


def speaker_for(language_code):
    return TTS_SPEAKERS.get(normalize_code(language_code), TTS_SPEAKERS["en-IN"])


def detect_from_text(text, stt_lang=None, preferred=None):
    raw = text or ""
    for code, start, end in SCRIPT_RANGES:
        if any(start <= ch <= end for ch in raw):
            return code
    if any("\u0900" <= ch <= "\u097F" for ch in raw):
        if preferred == "mr-IN" or stt_lang == "mr-IN":
            return "mr-IN"
        return "hi-IN"
    if preferred in CODES:
        return preferred
    if stt_lang in CODES:
        return stt_lang
    return "en-IN"


def catalog():
    return [dict(item) for item in LANGUAGES]

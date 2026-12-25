"""Domain normalization for saaras:v4 transcripts.

Key-term biasing happens in the STT request. This pass only repairs safe,
restaurant-specific spellings after transcription so Loop 1 and Loop 2 see the
same board language.
"""
import re

KEYTERMS = [
    "Indiranagar", "Koramangala", "Spice Courtyard", "rooftop", "indoor",
    "6-top", "10-top", "Mutton Biryani", "Chicken Biryani", "Butter Chicken",
    "Paneer", "Paneer Tikka", "kg", "86", "KOR-R4", "Chicken 65",
]

_REPLACEMENTS = (
    (r"\bindira[\s\-]?nagar\b", "Indiranagar"),
    (r"\bindiranagar\b", "Indiranagar"),
    (r"\bkora[\s\-]?mangala\b", "Koramangala"),
    (r"\bkoramangla\b", "Koramangala"),
    (r"\bkoramangala\b", "Koramangala"),
    (r"\b(?:six|6)\s*tops?\b", "6-top"),
    (r"\b(?:ten|10)\s*tops?\b", "10-top"),
    (r"\bmutton\s+biriyani\b", "Mutton Biryani"),
    (r"\bmutton\s+briyani\b", "Mutton Biryani"),
    (r"\bmutton\s+biryani\b", "Mutton Biryani"),
    (r"\bchicken\s+biriyani\b", "Chicken Biryani"),
    (r"\bchicken\s+biryani\b", "Chicken Biryani"),
    (r"\bbutter\s+chicken\b", "Butter Chicken"),
    (r"\bpaneer\s+tikka\b", "Paneer Tikka"),
    (r"\bpaneer\b", "Paneer"),
    (r"\b(?:kilo|kilos|kilogram|kilograms)\b", "kg"),
    (r"\b(?:eighty[\s\-]?six|atey[\s\-]?six|86ed|86'd)\b", "86"),
    (r"\b(?:kor|k\.?o\.?r\.?)[\s\-]*r[\s\-]*4\b", "KOR-R4"),
    (r"\broof[\s\-]?top\b", "rooftop"),
    (r"\brooftop\b", "rooftop"),
)


def normalize_transcript(text):
    out = text or ""
    for pattern, repl in _REPLACEMENTS:
        out = re.sub(pattern, repl, out, flags=re.I)
    return re.sub(r"\s+", " ", out).strip()


def clean_brief_script(text):
    """Keep English phrases in Latin script instead of Tamil/Hindi transliteration."""
    out = text or ""
    fixes = (
        ("ஹௌஸ் டுநைட் லுக்கிங்?", "How's tonight looking?"),
        ("ஹௌஸ் டுநைட் லுக்கிங்", "How's tonight looking?"),
        ("ஹவ்ஸ் டுநைட் லுக்கிங்", "How's tonight looking?"),
        ("हाउज़ टुनाइट लुकिंग", "How's tonight looking?"),
    )
    for bad, good in fixes:
        out = out.replace(bad, good)
    return out

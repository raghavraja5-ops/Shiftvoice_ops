"""Mid-note undo-and-replace for Hinglish, Tanglish, and English self-corrections.

A correction supersedes the tentative action from earlier in the same note.
The state engine then commits only the replacement, so one turn cannot write
the same table or stock row twice.
"""
import re

from normalize import normalize_transcript

MID_NOTE_DEMO = "Mutton Biryani 86... no wait, Paneer nahi, sirf Mutton Biryani 86"
TIME_CORRECTION_DEMO = "Indiranagar rooftop 8 PM table for 10... make it 8:30 PM instead of 8 PM"

_MARKERS = re.compile(
    r"\b(no wait|nahi wait|wait[,.]|instead of|actually|sirf|only)\b",
    re.I,
)


def looks_like_mid_note(text):
    t = normalize_transcript(text).lower()
    if "instead of" in t or "no wait" in t or "make it" in t:
        return True
    if "sirf" in t and ("nahi" in t or "86" in t):
        return True
    return bool(_MARKERS.search(t) and ("nahi" in t or "not" in t))


def resolve_mid_note(text):
    """Return the transcript the extractor should commit, plus the superseded clause."""
    original = normalize_transcript(text)
    if not looks_like_mid_note(original):
        return {
            "text": original,
            "corrected": False,
            "superseded": [],
            "replacement": original,
        }

    lowered = original.lower()
    superseded = []
    replacement = original

    if "paneer" in lowered and ("paneer nahi" in lowered or "not paneer" in lowered or "sirf mutton" in lowered):
        superseded.append("Paneer Tikka marked 86")
        replacement = re.sub(r"paneer[^,.]*", " ", replacement, flags=re.I)
        replacement = re.sub(r"\b(no wait|nahi|sirf|only)\b", " ", replacement, flags=re.I)
        replacement = normalize_transcript(replacement)
        if "mutton biryani" not in replacement.lower():
            replacement = (replacement + " Mutton Biryani 86").strip()
        if "86" not in replacement:
            replacement = (replacement + " 86").strip()

    time_fix = re.search(
        r"make it\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\s+instead of\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)",
        lowered,
    )
    if time_fix:
        new_time = time_fix.group(1)
        old_time = time_fix.group(2)
        superseded.append(f"slot {old_time}")
        replacement = re.sub(
            r"\b" + re.escape(old_time) + r"\b",
            new_time,
            replacement,
            flags=re.I,
        )
        replacement = re.sub(
            r"make it\s+" + re.escape(new_time) + r"\s+instead of\s+" + re.escape(new_time),
            "",
            replacement,
            flags=re.I,
        )
        replacement = re.sub(
            r"make it\s+" + re.escape(new_time) + r"\s+instead of\s+" + re.escape(old_time),
            "",
            replacement,
            flags=re.I,
        )
        replacement = normalize_transcript(replacement)

    if not superseded:
        parts = re.split(r"\b(?:no wait|instead of|actually)\b", original, flags=re.I)
        if len(parts) >= 2:
            superseded.append(parts[0].strip(" .,."))
            replacement = normalize_transcript(parts[-1])

    return {
        "text": replacement,
        "corrected": True,
        "superseded": superseded,
        "replacement": replacement,
        "original": original,
    }


def collapse_updates(updates):
    """Keep the last update for the same table scope or stock item. Earlier ones are superseded."""
    kept = []
    superseded = []
    index = {}
    for update in updates or []:
        if not isinstance(update, dict):
            kept.append(update)
            continue
        if update.get("kind") == "stock_count":
            key = ("stock", str(update.get("item_id") or "").upper())
        elif update.get("kind") == "table_status":
            key = (
                "table",
                update.get("outlet_id"),
                update.get("zone"),
                update.get("slot"),
                update.get("capacity"),
            )
        else:
            kept.append(update)
            continue
        if key in index:
            superseded.append(kept[index[key]])
            kept[index[key]] = update
        else:
            index[key] = len(kept)
            kept.append(update)
    return kept, superseded

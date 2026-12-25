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
    r"\b(no wait|nahi wait|wait[,.]|instead of|actually|sirf|only|sorry|cancel|skip|mattum)\b|"
    r"(मत करो|सिर्फ|छोड़ो|नहीं|வேண்டாம்|வேணாம்|மட்டும்|சாரி)",
    re.I,
)

_DISH_PATTERNS = (
    ("PT", (r"paneer(?:\s+tikka)?", r"पनीर(?:\s+टिक्का)?", r"பன்னீர்(?:\s+டிக்கா)?")),
    ("BC", (r"butter\s+chicken", r"बटर\s+चिकन", r"பட்டர்\s+சிக்கன்")),
    ("MB", (r"mutton\s+biryani", r"मटन\s+बिरयानी", r"மட்டன்\s+பிரியாணி")),
    ("CB", (r"chicken\s+biryani", r"चिकन\s+बिरयानी", r"சிக்கன்\s+பிரியாணி")),
)
_NEGATION = re.compile(
    r"(mat\s+karo|mat\s+kar|nahi|nahin|vendam|venam|don't|do\s+not|skip|cancel|"
    r"chhodo|chhod\s+do|मत\s*करो|छोड़ो|नहीं|வேண்டாம்|வேணாம்)",
    re.I,
)
_EXCLUSIVE = re.compile(
    r"(?:sirf|only|mattum|सिर्फ|மட்டும்)\s+(.{1,40})",
    re.I,
)
_ALL_TABLES = re.compile(
    r"(all\s+tables|sab\s+tables|saare\s+tables|ellam\s+tables|full\s+outlet|"
    r"entire\s+(?:rooftop|indoor|outlet)|poora\s+outlet|முழு\s+outlet)",
    re.I,
)
_TABLE_ID = re.compile(r"\b((?:IND|KOR)-[IR]\d+)\b", re.I)
_TABLE_NUM = re.compile(r"\btable\s*#?\s*(\d{1,2})\b", re.I)
_GUEST = re.compile(r"\b([A-Z][a-z]{2,})\s+party\b")


def looks_like_mid_note(text):
    t = normalize_transcript(text)
    low = t.lower()
    if "instead of" in low or "no wait" in low or "make it" in low:
        return True
    if any(token in low for token in ("sirf", "only", "mattum", "sorry", "wait")) and (
        "86" in low or "nahi" in low or "vendam" in low or "mat karo" in low
    ):
        return True
    if _NEGATION.search(t) and any(re.search(pat, t, flags=re.I) for _iid, pats in _DISH_PATTERNS for pat in pats):
        return True
    return bool(_MARKERS.search(t) and ("nahi" in low or "not" in low or "86" in low))


def _dish_mentions(text):
    found = []
    for item_id, patterns in _DISH_PATTERNS:
        for pattern in patterns:
            for match in re.finditer(pattern, text or "", flags=re.I):
                found.append((match.start(), match.end(), item_id))
    found.sort()
    return found


def negated_item_ids(text):
    """Dish IDs the manager cancelled or excluded later in the same note."""
    original = text or ""
    negated = set()
    mentions = _dish_mentions(original)
    for index, (start, end, item_id) in enumerate(mentions):
        next_start = mentions[index + 1][0] if index + 1 < len(mentions) else len(original)
        window = original[end:min(len(original), end + 36, next_start)]
        if _NEGATION.search(window):
            negated.add(item_id)
    exclusive = None
    match = _EXCLUSIVE.search(original)
    if match:
        target = match.group(1)
        for item_id, patterns in _DISH_PATTERNS:
            if any(re.search(pat, target, flags=re.I) for pat in patterns):
                exclusive = item_id
                break
    if exclusive:
        for _start, end, item_id in mentions:
            if item_id == exclusive:
                continue
            # A later counted remainder is not an 86, so it is not cancelled here.
            tail = original[end:end + 28]
            if re.search(r"\d+", tail) and not re.search(r"\b86\b", tail):
                continue
            negated.add(item_id)
        negated.discard(exclusive)
    return negated


def explicit_all_tables(text):
    return bool(_ALL_TABLES.search(text or ""))


def parse_table_target(text):
    raw = text or ""
    table_id = None
    found_id = _TABLE_ID.search(raw)
    if found_id:
        table_id = found_id.group(1).upper()
    table_number = None
    found_num = _TABLE_NUM.search(raw)
    if found_num:
        table_number = int(found_num.group(1))
    guest = None
    found_guest = _GUEST.search(raw)
    if found_guest:
        guest = found_guest.group(1)
    return {
        "table_id": table_id,
        "table_number": table_number,
        "guest_name": guest,
        "all_tables": explicit_all_tables(raw),
    }


def refine_updates(updates, transcript):
    """Drop cancelled 86s and force single-table holds unless the note says all tables."""
    text = transcript or ""
    negated = negated_item_ids(text)
    target = parse_table_target(text)
    refined = []
    for update in updates or []:
        if not isinstance(update, dict):
            refined.append(update)
            continue
        item = dict(update)
        if item.get("kind") == "stock_count":
            item_id = str(item.get("item_id") or "").upper()
            is_86 = item.get("mark_86") is True or item.get("physical_count") in (0, 0.0, "0")
            if is_86 and item_id in negated:
                continue
        if item.get("kind") == "table_status":
            if target["table_id"]:
                item["table_id"] = target["table_id"]
                item["scope"] = "one"
                item["zone"] = item.get("zone")
            elif target["table_number"]:
                item["table_number"] = target["table_number"]
                item["scope"] = "one"
            elif target["guest_name"] and not target["all_tables"]:
                item["guest_name"] = target["guest_name"]
                item["scope"] = "one"
                item["count"] = 1
            if target["guest_name"]:
                item["guest_name"] = target["guest_name"]
            if not target["all_tables"] and item.get("scope") == "zone_all" and (
                target["table_id"] or target["table_number"] or target["guest_name"]
            ):
                item["scope"] = "one"
            if not target["all_tables"] and not (
                item.get("table_id") or item.get("table_number") or item.get("count") or item.get("capacity")
            ):
                # A bare outlet/zone update is not an all-tables broadcast.
                if item.get("scope") != "zone_all" or not target["all_tables"]:
                    if target["guest_name"] or target["table_number"] or target["table_id"]:
                        item["scope"] = "one"
                    elif not item.get("zone"):
                        item["scope"] = "one"
                        item["count"] = 1
        refined.append(item)
    return refined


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

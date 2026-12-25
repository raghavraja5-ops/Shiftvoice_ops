"""Turns kitchen talk into actions.

Short, certain sentences are read by the word lists below (instant). Anything else goes to Sarvam.
Either way, code decides which dish was meant. An unclear dish is never guessed.
"""
import difflib
import re

from . import speech
from .config import AMBIGUOUS, DISHES, ITEMS

SAY = sorted(((s.lower(), k) for src in (DISHES, ITEMS, AMBIGUOUS) for k, v in src.items() for s in v["say"]), key=lambda x: -len(x[0]))

VERBS = {
    "finished": ["khatam", "khatm", "khattam", "over", "finished", "finish", "gone", "sold out", "ran out", "run out", "zero", "eighty six", "86", "khali", "khaali",
                 "nahi hai", "nahin hai", "no more", "none left", "nothing left", "theendhu", "theernthu", "mudinju", "mugidide", "mugitu", "illa", "illai", "pochu",
                 "खत्म", "ख़त्म", "खतम", "ख़तम", "समाप्त", "खाली", "नहीं है", "नही है", "ज़ीरो", "जीरो",
                 "தீந்து", "தீர்ந்து", "முடிஞ்சு", "முடிந்து", "காலி", "இல்ல", "ಖಾಲಿ", "ಮುಗಿ", "ಇಲ್ಲ", "అయిపోయింది", "లేదు"],
    "back": ["aa gaya", "aa gayi", "aa gaye", "aagaya", "aagayi", "aaya", "mil gaya", "mil gayi", "chalu", "chaalu", "back", "available", "arrived", "restocked", "working again",
             "vandhuduchu", "vandhachu", "vandhudhu", "bandide", "bantu", "आ गया", "आ गई", "आ गयी", "आ गए", "आया", "मिल गया", "मिल गई", "चालू", "வந்து", "வந்தா", "வந்திரு",
             "ಬಂತು", "ಬಂದಿ", "ಬಂದಾಯ್ತು", "ಸಿಕ್ಕಿ", "వచ్చింది"],
    "broken": ["not working", "stopped working", "band", "bandh", "broken", "down", "kharab", "बंद", "बन्द", "खराब", "ख़राब", "பழுது", "வேலை செய்யல", "ಕೆಟ್ಟಿ", "ಕೆಲಸ ಮಾಡ್ತಿಲ್ಲ"],
    "low": ["left", "bacha", "bachi", "bache", "baki", "baaki", "remaining", "irukku", "ide", "bacha hai", "बचा", "बची", "बचे", "बाकी", "बाक़ी", "மீதி", "இருக்கு", "ಉಳಿದಿ", "ಇದೆ", "ಇವೆ", "ಬಾಕಿ"],
}
NUMS = {"ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "ten": 10,
        "onnu": 1, "rendu": 2, "moonu": 3, "naalu": 4, "ondu": 1, "eradu": 2, "mooru": 3, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5,
        "ஒரு": 1, "ஒண்ணு": 1, "ரெண்டு": 2, "இரண்டு": 2, "மூணு": 3, "மூன்று": 3, "நாலு": 4, "அஞ்சு": 5, "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5}
FILL = set("""ho gaya gayi gaye hai hain he is are was the a now bhai bhaiya sir anna boss ab abhi all only sirf just plate plates portion portions please ji ok okay has have run
pochu aaytu aagide hogide tha hi of stock kitchen se done for today aaj tonight again phir saab chef hey hello haan han got we we're it its and pls ive
हो गया गई गयी गए है हैं भाई सर अब अभी सब सिर्फ प्लेट जी आज फिर से किचन पूरा स्टॉक चुका चुकी चुके ஆச்சு போச்சு பிளேட் பிளேட்டு தான் இப்போ அண்ணா ஆயிடுச்சு போயிடுச்சு
ಆಯ್ತು ಆಯಿತು ಆಗಿದೆ ಹೋಯ್ತು ಈಗ ಪ್ಲೇಟ್ ಮಾತ್ರ ಅಣ್ಣ ಸರ್ ಬಿಟ್ಟಿದೆ""".split())
FIX = re.compile(r"(?:nahi+n?[\s,.]+nahi+n?|नहीं?[\s,.]+नहीं?|\bno[\s,.]+no\b|\bsorry\b|\bwait\b|\bi mean\b|\bmatlab\b|இல்ல[\s,.]+இல்ல|ಇಲ್ಲ[\s,.]+ಇಲ್ಲ|ಅಲ್ಲ[\s,.]+ಅಲ್ಲ)", re.I)
INDIC = re.compile(r"[\u0900-\u0dff]")


def _norm(t):
    t = t.lower().replace("biriyani", "biryani").replace("briyani", "biryani").replace("’", "'")
    return re.sub(r"\s+", " ", t).strip()


def _pattern(word):
    # Indian-script words take endings ("மட்டனும்"), so only their start must match. English letters need the whole word.
    return re.compile(r"(?:(?<=\s)|^)" + re.escape(word) + (r"\S*" if INDIC.search(word) else r"(?=\s|$)"))


SAY_RE = [(_pattern(s), k) for s, k in SAY]
VERB_RE = sorted(((_pattern(w), k, len(w)) for k, ws in VERBS.items() for w in ws), key=lambda x: -x[2])


def find_items(text):
    """Every dish or ingredient named, longest name first. Returns ids in the order spoken."""
    t, hits = " " + re.sub(r"[.,!?;:।()\"“”…-]", " ", _norm(text)) + " ", []
    t = re.sub(r"\s+", " ", t)
    for rx, k in SAY_RE:
        for m in list(rx.finditer(t)):
            hits.append((m.start(), k))
            t = t[:m.start()] + "\x00" * (m.end() - m.start()) + t[m.end():]
    return [k for _, k in sorted(hits)]


def resolve(mention):
    got = find_items(mention or "")
    if got:
        return got[0]
    words = [s for s, _ in SAY if not INDIC.search(s)]
    near = difflib.get_close_matches(_norm(mention or ""), words, 1, 0.84)
    return dict(SAY)[near[0]] if near else None


def quick(text):
    """The word-list reader. Returns actions, or None when it isn't certain about every word."""
    if "?" in text:
        return None
    t = _norm(text)
    cut = list(FIX.finditer(t))
    if cut:
        head, t = t[:cut[-1].start()], t[cut[-1].end():]
        if find_items(t) and not any(rx.search(" " + re.sub(r"[.,!।]", " ", t)) for rx, _, _ in VERB_RE):
            verb = next((m.group(0) for rx, _, _ in VERB_RE for m in [rx.search(" " + re.sub(r"[.,!।]", " ", head))] if m), "")
            t += " " + verb
        if not find_items(t):
            return None
    out, carry = [], []
    for part in re.split(r"[.,!;।]|\s(?:and|aur|और|tatha|mattum|matthu|மற்றும்|ಮತ್ತು|but|lekin)\s", t):
        s = " " + re.sub(r"[:()\"“”…-]", " ", part) + " "
        s = re.sub(r"\s+", " ", s)
        if not s.strip():
            continue
        items = []
        for rx, k in SAY_RE:
            for m in list(rx.finditer(s)):
                items.append((m.start(), k))
                s = s[:m.start()] + "\x00" * (m.end() - m.start()) + s[m.end():]
        items = carry + [k for _, k in sorted(items)]
        s = re.sub(r"\x00+", " ", s)
        minutes = None
        if re.search(r"aadha ghanta|aadhe ghante|half an hour|half hour|आधा घंटा|आधे घंटे|அரை மணி|ಅರ್ಧ ಗಂಟೆ", s):
            minutes, s = 30, re.sub(r"(?:for )?(?:aadha ghanta|aadhe ghante|half an hour|half hour)|आधा घंटा|आधे घंटे|அரை மணி\S*(?: நேரம்)?|ಅರ್ಧ ಗಂಟೆ\S*", " ", s)
        m = re.search(r"(\d+|" + "|".join(NUMS) + r")\s*(?:minutes?|mins?|मिनट|நிமிஷம்|நிமிடம்|ನಿಮಿಷ)", s)
        if m:
            minutes = int(m.group(1)) if m.group(1).isdigit() else NUMS[m.group(1)]
            s = s[:m.start()] + " " + s[m.end():]
        verbs = set()
        for rx, k, _ in VERB_RE:
            if rx.search(s):
                verbs.add(k)
                s = rx.sub(" ", s)
        nums = []
        rest = []
        for w in s.split():
            if w.isdigit():
                nums.append(int(w))
            elif w in NUMS:
                nums.append(NUMS[w])
            elif w not in FILL:
                rest.append(w)
        if rest or len(nums) > 1 or (minutes is not None and not items and not out):
            return None
        if not items:
            if minutes and out and not verbs:
                out[-1]["minutes"] = minutes
                continue
            if verbs or nums:
                return None
            continue
        if nums and nums != [0] and (verbs == {"low"} or not verbs):
            kind = "low"
        elif not verbs and nums == [0]:
            kind = "finished"
        elif not verbs:
            carry = items
            continue
        elif len(verbs) == 1 and verbs != {"low"} and not (nums and nums != [0]):
            kind = verbs.pop()
        elif verbs == {"low"} and nums == [0]:
            kind = "finished"
        else:
            return None
        carry = []
        for k in items:
            out.append({"type": "finished" if kind == "broken" and k not in ITEMS else ("broken" if kind == "finished" and k in ITEMS and ITEMS[k]["kind"] == "equipment" else kind),
                        "item": k, "left": nums[0] if kind == "low" else None, "minutes": minutes})
    return out if out and not carry else None


SYSTEM = """You read messages from Indian restaurant staff (Hindi, Tamil, Kannada, Telugu, English, or mixed) and return JSON only, on one line:
{"actions":[{"type":"...","mention":"...","left":null,"minutes":null}]}
type is one of:
finished = nothing left. low = some plates left (put the number in left). back = it arrived or is available again. broken = equipment stopped working (minutes if they say how long).
done = they took dishes off a delivery app (mention = swiggy, zomato or both).
ask = a question about whether a dish is available, or about the night, orders, bookings, stock or staff. rule = an instruction for how things should always work from now on. other = anything else, such as a greeting.
mention = only the food or equipment name, exactly as they said it. One action per item. If someone corrects themselves, keep only the final version. "nahi hai", "nahi aaya", "did not come" = finished. "khatam nahi hua", "not finished yet" = back."""
EXAMPLES = [
    ("Paneer aa gaya hai fridge mein rakh diya", {"actions": [{"type": "back", "mention": "Paneer", "left": None, "minutes": None}]}),
    ("Mutton khatam nahi hua hai abhi", {"actions": [{"type": "back", "mention": "Mutton", "left": None, "minutes": None}]}),
    ("Sabzi wala aaya par chicken nahi laaya, chicken nahi hai", {"actions": [{"type": "finished", "mention": "chicken", "left": None, "minutes": None}]}),
    ("Bas teen hi plate bachi hai chicken biryani ki, aur fish toh gaya", {"actions": [{"type": "low", "mention": "chicken biryani", "left": 3, "minutes": None}, {"type": "finished", "mention": "fish", "left": None, "minutes": None}]}),
    ("Is the mutton biryani still available?", {"actions": [{"type": "ask", "mention": "mutton biryani", "left": None, "minutes": None}]}),
    ("Swiggy pe band kar diya", {"actions": [{"type": "done", "mention": "swiggy", "left": None, "minutes": None}]}),
    ("How's tonight looking?", {"actions": [{"type": "ask", "mention": "", "left": None, "minutes": None}]}),
    ("When two plates are left, take it off delivery", {"actions": [{"type": "rule", "mention": "", "left": None, "minutes": None}]}),
    ("If mutton biryani finishes offer chicken biryani", {"actions": [{"type": "rule", "mention": "", "left": None, "minutes": None}]}),
]
TYPES = {"finished", "low", "back", "broken", "done", "ask", "rule", "other"}


NOT = re.compile(r"\b(nahi+n?|not|no|never|illa|illai|without|isn't|didn't|hasn't|haven't)\b|नहीं|नही|இல்ல|வரல|ಇಲ್ಲ|లేదు", re.I)


def understand(text):
    q = quick(text)
    if q is not None:
        return q, "words"
    d = speech.ask_json(SYSTEM, EXAMPLES, text)
    out = []
    for a in (d.get("actions") or [])[:6]:
        if not isinstance(a, dict) or a.get("type") not in TYPES:
            continue
        num = lambda v, hi: int(v) if isinstance(v, (int, float)) and 0 <= v <= hi else None
        item = resolve(str(a.get("mention") or ""))
        kind = a["type"]
        if item and kind == "finished" and item in ITEMS and ITEMS[item]["kind"] == "equipment":
            kind = "broken"
        out.append({"type": kind, "item": item, "mention": str(a.get("mention") or "")[:60], "left": num(a.get("left"), 200), "minutes": num(a.get("minutes"), 720),
                    "unsure": bool(item and kind in ("finished", "back") and NOT.search(text))})
    return out or [{"type": "other", "item": None, "mention": "", "left": None, "minutes": None}], "sarvam"


RULE_SYSTEM = """A restaurant owner is setting a rule. Return JSON only, on one line. Pick one kind:
{"kind":"low_off","value":<plates left>} take a dish off delivery when this many plates are left
{"kind":"remind_min","value":<minutes>} remind the counter if a dish is still on Swiggy or Zomato
{"kind":"alert_min","value":<minutes>} tell the manager if a dish is still on Swiggy or Zomato
{"kind":"spend_limit","value":<rupees>} the largest supplier order a manager can approve alone
{"kind":"swap","dish":"<dish that finishes>","to":"<dish to offer>"} what to offer instead
{"kind":"none"} if it is something else."""
RULE_EXAMPLES = [
    ("Jab do plate bache toh delivery band kar do", {"kind": "low_off", "value": 2}),
    ("Managers can approve up to twenty thousand", {"kind": "spend_limit", "value": 20000}),
    ("If butter chicken is over give them paneer butter masala", {"kind": "swap", "dish": "butter chicken", "to": "paneer butter masala"}),
    ("Tell Karthik if Swiggy is still on after 5 minutes", {"kind": "alert_min", "value": 5}),
    ("Close the restaurant on Mondays", {"kind": "none"}),
]


def read_rule(text):
    d = speech.ask_json(RULE_SYSTEM, RULE_EXAMPLES, text, 120)
    if d.get("kind") == "swap":
        d["dish"], d["to"] = resolve(str(d.get("dish"))), resolve(str(d.get("to")))
    return d

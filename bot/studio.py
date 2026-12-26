"""Content Studio: a manager's rough words become a brief of about 30 seconds that each person hears in their own language.

There are two kinds: how a job is done, and what someone needs to know before their first shift. A brief says only what the
manager said, plus what the app knows for certain (the shift's hours, who the manager is). Every number in it is compared
with those, and with every translation, and anything that doesn't match is shown to the manager before it's sent."""
import functools
import hashlib
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import access, engine, kitchen, push, speech
from .config import LANGS, NEED, OUTLETS, OWN_OUTLET, PLACES, SPELT, STATIONS
from .engine import Refuse, js
from .store import bump, db, new_id

KINDS = {"job": "How to do a job", "first": "First shift"}
TARGET = ("ta-IN", "hi-IN", "kn-IN", "te-IN")  # voiced as soon as a brief is written; English is voiced when someone plays it
PACE = 14  # letters the voices read in a second
LONGEST = 40  # seconds
LINES = 9
MOST = 40  # briefs one restaurant keeps
NEW = 14  # days someone counts as new
READY = os.path.join(kitchen.SAMPLES, "briefs")

# Words a translation gets wrong on its own, and the stations as the staff screens spell them.
KITCHEN = {
    "ta-IN": {"dough": "மாவு", "balls": "உருண்டை", "knead": "பிசையுங்க", "tawa": "தவா", "wet cloth": "ஈரத் துணி", "prep": "தயாரிப்பு", "raw chicken": "பச்சை சிக்கன்", "cooked": "சமைச்ச"},
    "hi-IN": {"dough": "आटा", "balls": "लोई", "knead": "गूँथिए", "tawa": "तवा", "wet cloth": "गीला कपड़ा", "prep": "तैयारी", "raw chicken": "कच्चा चिकन", "cooked": "पका हुआ"},
    "kn-IN": {"dough": "ಹಿಟ್ಟು", "balls": "ಉಂಡೆ", "knead": "ನಾದಿ", "tawa": "ಕಾವಲಿ", "wet cloth": "ಒದ್ದೆ ಬಟ್ಟೆ", "prep": "ತಯಾರಿ", "raw chicken": "ಹಸಿ ಚಿಕನ್", "cooked": "ಬೇಯಿಸಿದ"},
    "te-IN": {"dough": "పిండి", "balls": "ఉండలు", "knead": "కలపండి", "tawa": "పెనం", "wet cloth": "తడి గుడ్డ", "prep": "తయారీ", "raw chicken": "పచ్చి చికెన్", "cooked": "వండిన"},
}
AT = {
    "ta-IN": {"parotta": "பரோட்டா", "tandoor": "தந்தூரி", "curry": "கறி", "biryani": "பிரியாணி", "dosa": "தோசை", "meals": "மீல்ஸ்", "prep": "கிச்சன் உதவி", "counter": "கவுண்டர்", "service": "சர்வீஸ்", "cleaning": "சுத்தம்"},
    "hi-IN": {"parotta": "परोटा", "tandoor": "तंदूर", "curry": "सब्ज़ी", "biryani": "बिरयानी", "dosa": "डोसा", "meals": "मील्स", "prep": "तैयारी", "counter": "काउंटर", "service": "सर्विस", "cleaning": "सफ़ाई"},
    "kn-IN": {"parotta": "ಪರೋಟ", "tandoor": "ತಂದೂರಿ", "curry": "ಕರ್ರಿ", "biryani": "ಬಿರಿಯಾನಿ", "dosa": "ದೋಸೆ", "meals": "ಮೀಲ್ಸ್", "prep": "ತಯಾರಿ", "counter": "ಕೌಂಟರ್", "service": "ಸರ್ವಿಸ್", "cleaning": "ಸ್ವಚ್ಛತೆ"},
    "te-IN": {"parotta": "పరోటా", "tandoor": "తందూరి", "curry": "కర్రీ", "biryani": "బిర్యానీ", "dosa": "దోశ", "meals": "మీల్స్", "prep": "కిచెన్ పని", "counter": "కౌంటర్", "service": "సర్వీస్", "cleaning": "శుభ్రం"},
}

# How each language asks politely, and how a line that forgot to ends.
POLITE = {"ta-IN": ("end what they must do in -ங்க, like பண்ணுங்க", r"(?!)"), "hi-IN": ("speak with आप: कीजिए, रखिए, मत डालिए, never कर दो or मत डालना", r"(?:दो|लो|रो|ओ|ना)[।.!]?$"),
          "kn-IN": ("end what they must do in -ಿ, like ಮಾಡಿ, never ಮಾಡು", r"(?:ಮಾಡು|ಇಡು|ಒರೆಸು|ಮುಗಿಸು|ಹಾಕು)[.!]?$"), "te-IN": ("end what they must do in -ండి, like చేయండి", r"(?!)")}

# What the two buttons say on that person's phone: arriving, and not being able to come.
BUTTONS = {"ta-IN": ("வந்துட்டேன்", "வர முடியாது"), "hi-IN": ("आ गए, हाज़िरी लगाइए", "नहीं आ पाऊँगा/पाऊँगी"), "kn-IN": ("ಬಂದಿದ್ದೀನಿ", "ಬರೋಕೆ ಆಗಲ್ಲ"), "te-IN": ("వచ్చేశాను", "రాలేను")}


# ---------- numbers ----------

_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 20 + 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}


# Two to ten as people say them, for a number that was spoken as a word.
COUNT = {
    "ta-IN": ("ரெண்டு|இரண்டு", "மூணு|மூன்று", "நாலு|நான்கு", "அஞ்சு|ஐந்து", "ஆறு", "ஏழு", "எட்டு", "ஒன்பது|ஒம்பது", "பத்து"),
    "hi-IN": ("दो", "तीन", "चार", "पाँच|पांच", "छह|छः|छे", "सात", "आठ", "नौ", "दस"),
    "kn-IN": ("ಎರಡು|ಎರಡ|ಇಬ್ಬರು", "ಮೂರು|ಮೂವರು", "ನಾಲ್ಕು|ನಾಲ್ಕ", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು", "ಹತ್ತು"),
    "te-IN": ("రెండు|ఇద్దరు", "మూడు|ముగ్గురు", "నాలుగు", "ఐదు", "ఆరు", "ఏడు", "ఎనిమిది", "తొమ్మిది", "పది"),
}


def numbers(text):
    """Every amount and time in a text. "One" is left out, because people also say it when they aren't counting."""
    text = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", text or "")
    out, n = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)}, None
    for w in re.findall(r"[a-z]+", text.lower()) + [""]:
        if w in _ONES or w in _TENS:
            v = _ONES.get(w, _TENS.get(w))
            n = v if n is None else n + v if n % 10 == 0 and v < 10 else v
        elif w in ("hundred", "thousand") and n:
            n *= 100 if w == "hundred" else 1000
        elif n is not None:
            out.add(float(n))
            n = None
    return out - {0.0, 1.0}


CLOCK = re.compile(r"\b(\d{1,2}(?::\d\d)?) ?([ap])\.?m\b\.?", re.I)
HALF = re.compile(r"morning|noon|evening|night|midnight|\d ?[ap]\.?m\b|காலை|மதிய|சாயங்கால|மாலை|ராத்திரி|இரவு|सुबह|दोपहर|शाम|रात|ಬೆಳ|ಮಧ್ಯಾಹ್ನ|ಸಂಜೆ|ರಾತ್ರಿ|ఉదయ|పొద్దు|మధ్యాహ్న|సాయంత్ర|రాత్రి", re.I)


def _show(ns):
    return ", ".join(f"{x:g}" for x in sorted(ns))


# ---------- writing ----------

def _ask(rules, text, most=700):
    q = [{"role": "system", "content": rules}, {"role": "user", "content": text}]
    for wait in (2, 4, 0):  # every language is written at once, so a busy moment is waited out
        try:
            return "".join(v for k, v in speech.stream_chat(q, None, max_tokens=most, temperature=0.2) if k == "text").strip()
        except speech.SpeechError:
            time.sleep(wait)
    raise Refuse("Couldn’t write that just now. Try again.")


def _clean(line):
    line = re.sub(r"(\S\u0bcd)-(?=\1)", "", line)  # கார்த்திக்-க்கு has one க் when joined
    line = re.sub(r"(?<=[\u0900-\u0d7f])-(?=[\u0900-\u0d7f])(?!.\u0bcd)", "", line)  # ஃப்ரிட்ஜ்-ல is one word
    return re.sub(r"\s+", " ", re.sub(r"^\s*(?:[-*•]|\d+\s*[.)|:]\s)\s*", "", re.sub(r"[*_#`]", "", line))).strip(" |")


def _stop(line):
    line = re.sub(r"(\d):00\b", r"\1", line)
    return line if re.search(r"[.!?]$", line) else line + "."


def _seconds(t):
    return round((len(t["title"]) + sum(len(x) for x in t["lines"])) / PACE)


def known(ws, kind, outlet, station):
    """What the app itself can vouch for in a brief about a first shift."""
    if kind != "first":
        return {}
    h, lead = engine.hours(ws, outlet, station), db().one("select * from people where ws=? and role='manager' and outlet=? and active=1 order by rowid", ws, outlet)
    return {"start": h["start"], "end": h["end"], "lead": lead and lead["name"], "own": lead and lead["own"]}


WRITE = ("You write what restaurant staff listen to on their phone. {what} "
         "The first line is a title of 2 to 5 words that names the whole job, like 'Parotta dough' or 'Closing the counter'. After it come up to 7 lines, each one short spoken sentence, in the order things are done. "
         "Together they are at most {most} words. Plain everyday English that a cook would use. "
         "Speak straight to the one person doing it, as if you stood beside them. Never say 'the manager said' or 'tell the team to'. "
         "Put in everything you are told to, above all every amount, time, warning and thing they must not do. Add nothing else: no step, amount, time, temperature, safety rule or reason of your own, and no general reminder at the end. Write numbers in digits (5 kg, 15 minutes, 11 am). "
         "It's kept and played on many days, so never say today, now or a date. No bullets, no numbering, no word like brief or steps in the title. "
         "After every line except the title write || and then the exact words you were given that the line comes from, copied as they stand.")
JOB = "This one tells someone {station}at {place}, {outlet}, how one job is done, from the manager’s rough words."
NOTES = "This is part of what someone hears before their first {name} shift at {place}, {outlet}: only the things their manager wants them to know, from the manager’s rough words. The hours, the greeting and who to ask are said elsewhere, so leave them out."


def _frame(b, f):
    """What the app says itself in a brief about a first shift. These lines are the same for everyone, so nothing in them can be wrong."""
    return [f"Welcome to {engine.place(b['ws']).name}, {OUTLETS[b['outlet']]}.", f"Your shift is {engine.hour(f['start'])} to {engine.hour(f['end'])}.", "When you arrive, open ShiftVoice and press the Check in button."], [
        "If you can’t come, press the I can’t come button in ShiftVoice as early as you can.", f"For anything else, ask {f['lead'] or 'the owner'}."]


CANT = re.compile(r"\b(?:do ?n[o’']?t|never|not|no|without|avoid|ca ?n[o’']?t|cannot|closed|stop)\b", re.I)
ME = re.compile(r"\b(call|tell|ask|inform|show|give|bring|message) me\b", re.I)
SMALL = set("the and for you are can its it's out off all one don clock with them then when your that this have from into must should before after always very also make sure some they once done until while".split())
ABOUT = re.compile(r"\b(?:the manager|the team|your team)\b", re.I)


def _stems(text):
    """The words that carry the meaning, cut short so that wipe and wiping are the same, and the numbers."""
    return {w[:4] for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in SMALL and w not in _ONES and w not in _TENS} | numbers(text)


WHEN = re.compile(r"\b(?:week|month|day|dai|morning|noon|evening|night|hour|minute|second)", re.I)


def _plain(text, name):
    """What someone said, in plain English."""
    if not speech.script(text):
        return text
    return _ask("Put what a restaurant manager said into plain English, sentence for sentence. Keep every step, amount, time and thing not to do. Add nothing and explain nothing. Write numbers in digits. If they give a time without morning or night, don't add one. " + (f"It's about the {name} station. " if name else "") + "Answer with the English only.", text)


def _parts(text):
    return [x.strip() for x in re.split(r"[.,;\n]+(?!\d)", text) if len(x.split()) > 1]


def _near(a, b):
    """True if a third of what a says is in b."""
    return not _stems(a) or len(_stems(a) & _stems(b)) >= 0.34 * len(_stems(a))


def _check(t, told, must):
    """What's wrong with a draft, compared with what was said: lines nobody asked for, and words, amounts and don'ts that got lost."""
    have = " ".join([t["title"], *t["lines"]])
    return {"extra": numbers(have) - numbers(told), "gone": numbers(must) - numbers(have), "added": [x for x in t["lines"] if not _near(x, told)], "lost": [x for x in _parts(must) if not _near(x, have) or {y.lower() for y in WHEN.findall(x)} - {y.lower() for y in WHEN.findall(have)}],
            "cant": len(CANT.findall(must)) > len(CANT.findall(have)), "about": bool(ABOUT.search(have)) and not ABOUT.search(told), "long": _seconds(t) > LONGEST}


def _worse(a, b):
    return a["gone"] > b["gone"] or len(a["lost"]) > len(b["lost"]) or a["cant"] > b["cant"]


def _which_half(t, h):
    """Nobody said morning or night, so the station's hours decide: at a station open from 3 pm to 11 pm, "by eleven" is 11 pm."""
    def right(m):
        n, half = m[1], m[2].lower()
        hour, _, mins = n.partition(":")
        at = {k: int(hour) % 12 * 60 + int(mins or 0) + (720 if k == "p" else 0) for k in "ap"}
        fits = [k for k, x in at.items() if h["start"] - 60 <= x <= h["end"] + 60 or x + 1440 <= h["end"] + 60]
        return f"{n} {(fits[0] if len(fits) == 1 else half)}m" + ("." if m[0].endswith(".") and m.end() == len(m.string) else "")
    return {**t, "lines": [CLOCK.sub(right, x) for x in t["lines"]]}


def _english(b, said, by, ask=None, now=None):
    """The English of a brief, and what the manager should look at before sending it."""
    f, place, hours, name = js(b["facts"], {}), engine.place(b["ws"]), None, STATIONS[b["station"]][0].lower() if b["station"] else ""
    first = b["kind"] == "first"
    top, end = _frame(b, f) if first else ([], [])
    title = f"Your first {name} shift"
    if first and not ask and now:  # only the shift's hours or the manager have changed
        was = dict(zip(sum(_frame(b, js(b["was"], {})), []), top + end))
        return {"title": now["title"], "lines": [was.get(x, x) for x in now["lines"]]}, []
    if first and not said and not ask:
        return {"title": title, "lines": top + end}, []
    if first and not ask:
        what = NOTES.format(name=name, place=place.name, outlet=OUTLETS[b["outlet"]])
    else:
        hours = b["station"] and engine.hours(b["ws"], b["outlet"], b["station"])
        what = JOB.format(station=f"on the {name} station " if name else "", place=place.name, outlet=OUTLETS[b["outlet"]])
    said, ask = _plain(said, name), ask and _plain(ask, name)
    given = f"What the manager said:\n{said}"
    if now:
        given += "\n\nWhat it says now:\n" + "\n".join([now["title"], *now["lines"]])
    if ask:
        given += f"\n\nThe manager wants this changed, so write it again with this done and everything else kept: {ask}"
    told, must, note, best = f"{given}\n{by}", "" if now else said, "", None
    for _ in range(3):
        raw = _ask(WRITE.format(what=what, most=30 if first and not ask else 65), given + note, 900)
        rows = [x for x in (r.partition("||") for r in raw.splitlines()) if _clean(x[0])]
        if len(rows) < 2:
            continue
        t = {"title": re.sub(r"^(?:title|heading)\s*:\s*", "", _clean(rows[0][0]), flags=re.I).rstrip(".:")[:60], "lines": list(dict.fromkeys(ME.sub(rf"\1 {by}", _stop(_clean(x[0]))) for x in rows[1:]))[:LINES - len(top + end)]}
        c = _check(t, told, must)
        for x in c["added"]:  # a line nobody asked for goes, as long as nothing that was said goes with it
            less = {**t, "lines": [y for y in t["lines"] if y != x]}
            if less["lines"] and not _worse(n := _check(less, told, must), c):
                t, c = less, n
        bad = sum(len(v) if isinstance(v, (set, list)) else v for v in c.values())
        if best is None or bad < best[0]:
            best = bad, t, c
        if not bad:
            break
        note = "\n\nYour last answer:\n" + "\n".join([t["title"], *t["lines"]]) + "\nWhat was wrong with it: " + " ".join(x for x in (
            c["extra"] and f"Nobody said {_show(c['extra'])}.", c["gone"] and f"{_show(c['gone'])} is missing.", c["lost"] and f"These words were left out: {'; '.join(c['lost'])}.", c["cant"] and "Something they must not do was left out.",
            c["added"] and f"These aren't from what you were given: {' / '.join(c['added'])}", c["about"] and "It talks about the manager or the team instead of to the person.", c["long"] and "It's too long.") if x) + " Write it again with that put right."
    if not best:
        raise Refuse("Couldn’t turn that into a brief. Say it in a little more detail.")
    _, t, c = best
    if first and not ask:
        t = {"title": title, "lines": [*top, *t["lines"], *end]}
    open_ = not first and not HALF.search(given)
    if open_ and hours:
        t = _which_half(t, hours)
    half = [f"{x[0]} {x[1].lower()}m" for x in CLOCK.findall(" ".join(t["lines"]))] if open_ else []
    return t, [x for x in (
        half and f"You didn’t say morning or night, so this says {' and '.join(half)}.", c["extra"] and f"You didn’t mention {_show(c['extra'])}.", c["gone"] and f"You said {_show(c['gone'])}, and it isn’t here.",
        c["lost"] and f"This may be missing: {'; '.join(c['lost'])}.", c["cant"] and not c["lost"] and "Something they must not do may be missing.", c["added"] and f"You may not have said this: {' '.join(c['added'])}") if x]


def _names(ws, outlet, lang, facts, text):
    """The restaurant's own names in the language's letters, and those of the people a brief mentions."""
    at, who = engine.place(ws), {facts["lead"]: facts.get("own")} if facts.get("lead") else {}
    who |= {p["name"]: p["own"] for p in db().rows("select name, own from people where ws=?", ws) if re.search(rf"\b{re.escape(p['name'])}\b", text)}
    who = {k: SPELT.get(k, {}).get(lang) or (v if v and speech.script(v) == lang else None) or _spell(k, lang) for k, v in who.items()}
    return {at.name: at.own[lang], OUTLETS[outlet]: OWN_OUTLET[outlet][lang]}, {k: v for k, v in who.items() if v}


@functools.lru_cache(2000)
def _spell(word, lang):
    return speech.spell(word, lang, "en-IN")


def _letters(text, lang):
    """A word left in English letters, like fridge, in the letters the person reads."""
    return re.sub(r"\b(?!ShiftVoice\b)[A-Za-z]{2,}\b", lambda m: m[0] if m[0].isupper() else _spell(m[0].lower(), lang) or m[0], text)


def _into(ws, outlet, station, en, lang, facts):
    """The brief in one language, line for line, with the same numbers."""
    name, rows = LANGS[lang][0], [en["title"], *en["lines"]]
    rules = (f"You turn a short English brief for restaurant staff into {name} that will be read aloud. Write it the way a kitchen colleague really says it: everyday spoken {name}, polite ({POLITE[lang][0]}), with the English words kitchens use (fridge, gas, tray) in {name} letters. "
             f"Every line starts with its number and |. Answer with the same numbers, one line each, in the same order. Line 0 is the title: translate it too. Use only {name} letters and digits, no English letters except ShiftVoice. "
             f"Keep every number in digits, exactly as given: 5 stays 5. Add nothing and leave nothing out.")
    places, who = _names(ws, outlet, lang, facts, " ".join(rows))
    here = {k: v for k, v in {**KITCHEN[lang], **{STATIONS[k][0].lower(): v for k, v in AT[lang].items() if k == station}, **places, **who}.items() if re.search(rf"\b{re.escape(k)}\b", " ".join(rows), re.I)}
    if here:
        rules += " When one of these comes up, write it like this, with the ending the sentence needs: " + ", ".join(f"{k} = {v}" for k, v in here.items()) + "."
    times = {f"{x[1]} {x[2].lower()}m": speech.local(f"{x[1]} {x[2]}m", lang) for x in CLOCK.finditer(" ".join(rows))}
    if times:
        rules += " Clock times: " + ", ".join(f"{k} = {v}" for k, v in times.items()) + "."
    if facts:  # the buttons are called what that person's phone calls them
        rows = [re.sub(r"[‘'“\"]?I can[’']?t come[’'”\"]?(?= button)", f"“{BUTTONS[lang][1]}”", re.sub(r"[‘'“\"]?\bCheck in\b[’'”\"]?", f"“{BUTTONS[lang][0]}”", x)) for x in rows]
        rules += f" Words inside “ ” are the name of a button and are already in {name}: keep them and the marks exactly as they are."
    want, note, best = numbers(" ".join(rows)), "", None
    for _ in range(3):
        got = {}
        for r in _ask(rules, "\n".join(f"{i}| {x}" for i, x in enumerate(rows)) + note, 1100).splitlines():
            m = re.match(r"\s*(\d+)\s*[|.)]\s*(.+)", r)
            if m:
                got[int(m[1])] = _clean(m[2])
        if set(got) != set(range(len(rows))):
            note = f"\n\nAnswer with exactly {len(rows)} numbered lines, 0 to {len(rows) - 1}."
            continue
        t = {"title": got[0].rstrip(".।")[:80], "lines": [got[i] for i in range(1, len(rows))]}
        all_ = " ".join([t["title"], *t["lines"]])
        off = numbers(all_) ^ want
        off -= {n for n in off & want if 2 <= n <= 10 and n == int(n) and re.search(COUNT[lang][int(n) - 2], all_)}
        odd = sum(speech.strange(x, lang) or not speech.script(x) for x in [t["title"], *t["lines"]])
        rude = sum(bool(re.search(POLITE[lang][1], x)) for x in t["lines"])
        lost = [v for k, v in who.items() for i, x in enumerate(rows) if re.search(rf"\b{re.escape(k)}\b", x) and v[:3] not in got[i]]
        grown = sum(len(got[i]) > 2 * len(x) + 25 or len(got[i]) < 0.3 * len(x) for i, x in enumerate(rows))
        if best is None or (grown, bool(off or lost), odd + rude) < best[0]:
            best = (grown, bool(off or lost), odd + rude), t
        if not (off or lost or odd or rude or grown):
            break
        note = "\n\n" + " ".join(x for x in (off and f"These numbers must appear in digits, and no others: {_show(want) or 'none'}.", lost and f"Write these names exactly like this: {', '.join(lost)}.", odd and f"Write every word in {name} letters.", rude and f"Be polite in every line: {POLITE[lang][0]}.", grown and "Say only what each line says, no more and no less.") if x)
    if not best or best[0][0]:
        return None
    (_, off, _), t = best
    t = {"title": _letters(t["title"], lang), "lines": [_letters(x, lang) for x in t["lines"]]}
    return {**t, **({"check": True} if off else {})}


def _all(b, en, facts):
    with ThreadPoolExecutor(4) as ex:
        got = dict(zip(TARGET, ex.map(lambda k: _into(b["ws"], b["outlet"], b["station"], en, k, facts), TARGET)))
    if not all(got.values()):
        raise Refuse("Couldn’t finish every language. Try again.")
    return {"en-IN": en, **got}


def _mine(actor, i):
    b = db().one("select * from briefs where id=? and ws=?", str(i or ""), actor["ws"])
    if not b:
        raise Refuse("I can’t find that brief.")
    access.need(actor, "studio.make", b["outlet"])
    return b


def write(actor, d, pay):
    """A new brief, or one written again: with a change the manager asked for, or because the shift's hours moved."""
    ask, said = (" ".join(str(d.get(k) or "").split()) for k in ("ask", "said"))
    if d.get("id"):
        b = _mine(actor, d["id"])
        said, ask, now, b["was"] = b["said"], ask[:300], js(b["text"], {}).get("en-IN"), b["facts"]
        if not ask and b["kind"] == "job":
            now = None  # written afresh from the same words
    else:
        outlet, kind, station = actor["outlet"] or str(d.get("outlet") or ""), d.get("kind"), d.get("station") or None
        access.need(actor, "studio.make", outlet)
        if outlet not in engine.place(actor["ws"]).outlets or kind not in KINDS:
            raise Refuse("Pick an outlet and a kind of brief.")
        if station not in NEED[outlet] and (station or kind == "first"):
            raise Refuse("Pick the station this is for.")
        if kind == "job" and len(said) < 12:
            raise Refuse("Say how the job is done, step by step.")
        if len(said) > 900:
            raise Refuse("That’s more than 30 seconds can hold. Split it into two briefs.")
        if db().one("select count(*) n from briefs where ws=?", actor["ws"])["n"] >= MOST:
            raise Refuse(f"You can keep {MOST} briefs. Remove one you don’t use first.")
        b, now = {"id": None, "ws": actor["ws"], "outlet": outlet, "station": station, "kind": kind}, None
    if not speech.ready():
        raise Refuse("Writing briefs isn’t connected on this server.")
    pay()
    facts = known(b["ws"], b["kind"], b["outlet"], b["station"])
    b["facts"] = json.dumps(facts, ensure_ascii=False)
    en, check = _english(b, said, actor["name"], ask or None, now)
    if check:
        en["check"] = check
    text = json.dumps(_all(b, en, facts), ensure_ascii=False)
    with db().tx():
        if b["id"]:
            _mine(actor, b["id"])  # it may have been removed meanwhile
            db().run("update briefs set text=?, facts=?, at=?, sent=null where id=?", text, b["facts"], time.time(), b["id"])
        else:
            b["id"] = new_id()
            db().put("briefs", id=b["id"], ws=b["ws"], outlet=b["outlet"], station=b["station"], kind=b["kind"], said=said, facts=b["facts"], text=text, who="new" if b["kind"] == "first" else "team", by=actor["id"], at=time.time(), sent=None)
            engine.log(b["ws"], b["outlet"], actor, f"Wrote a brief: {en['title']}")
        bump(b["ws"])
    return look(actor, b["id"])


def edit(actor, i, lang, title, lines, pay):
    """Words changed by hand. A change to the English is carried into the other languages."""
    b = _mine(actor, i)
    title, lines = " ".join(str(title or "").split())[:80], [" ".join(str(x).split())[:300] for x in lines if str(x).strip()] if isinstance(lines, list) else []
    if lang not in LANGS or not title or not 1 <= len(lines) <= LINES:
        raise Refuse(f"A brief needs a title and 1 to {LINES} lines.")
    t = {"title": title, "lines": lines}
    if _seconds(t) > LONGEST + 10:
        raise Refuse("That’s too long to listen to in one go. Take something out.")
    if lang == "en-IN":
        pay()
        text = _all(b, t, js(b["facts"], {}))
    with db().tx():
        b = _mine(actor, i)
        text = text if lang == "en-IN" else {**js(b["text"], {}), lang: t}
        db().run("update briefs set text=?, sent=null where id=?", json.dumps(text, ensure_ascii=False), b["id"])
        bump(b["ws"])
    return look(actor, b["id"])


def remove(actor, i):
    b = _mine(actor, i)
    with db().tx():
        for t, k in (("clips", "brief"), ("heard", "brief"), ("briefs", "id")):
            db().run(f"delete from {t} where {k}=?", b["id"])
        engine.log(b["ws"], b["outlet"], actor, f"Removed a brief: {js(b['text'], {})['en-IN']['title']}")
        bump(b["ws"])


def hear(audio, kind, pay):
    """What the manager said into the phone, written down for them to check."""
    pay()
    try:
        text = kitchen.sarvam.transcribe(audio, filename="brief." + kitchen.AUDIO[kind], content_type=kind)["transcript"].strip()
    except Exception as e:
        print("studio", type(e).__name__, flush=True)
        raise Refuse("Couldn’t write that down. Try again.")
    if not text:
        raise Refuse("I didn’t hear anything. Try again, a little closer to the phone.")
    return text[:900]


# ---------- the voice ----------

def _mark(t, lang):
    return hashlib.sha256(json.dumps([lang, LANGS[lang][3], t["title"], t["lines"]], ensure_ascii=False).encode()).hexdigest()[:20]


_making, _one = {}, threading.Lock()


def _may_hear(p, i):
    if access.can(p, "studio.make"):
        return _mine(p, i)
    b = db().one("select * from briefs where id=? and ws=? and sent is not null", str(i or ""), p["ws"])
    if not b or not _fits(b, p):
        raise Refuse("I can’t find that brief.")
    return b


def clip(p, i, lang, pay):
    """The recording of a brief in one language. It's made once, and again only after its words change."""
    b = _may_hear(p, i)
    t = js(b["text"], {}).get(lang)
    if not t:
        raise Refuse("I don’t speak that one yet.")
    mark, key = _mark(t, lang), f"{b['id']}.{lang}"
    with _one:
        lock = _making.setdefault(key, threading.Lock())
    try:
        with lock:
            c = db().one("select * from clips where id=? and mark=?", key, mark)
            if c and c["data"]:
                return bytes(c["data"])
            if c and os.path.exists(ready := os.path.join(READY, mark + ".mp3")):  # it came with the sample restaurant
                with open(ready, "rb") as f:
                    return f.read()
            if not speech.ready():
                raise Refuse("Voice isn’t connected on this server.")
            pay()
            data, ends = speech.record([t["title"], *t["lines"]], lang)
            if not data:
                raise Refuse("Couldn’t record that just now. Try again.")
            db().run("insert into clips(id,ws,brief,lang,mark,ends,data) values(?,?,?,?,?,?,?) on conflict(id) do update set mark=excluded.mark, ends=excluded.ends, data=excluded.data", key, b["ws"], b["id"], lang, mark, json.dumps(ends), data)
            bump(b["ws"])
            return data
    finally:
        with _one:
            if not lock.locked():
                _making.pop(key, None)


# ---------- who gets it ----------

def _fits(b, p, who=None, sent=None):
    """Whether a brief is for this person. Someone who joins later gets what their station was sent before."""
    who, sent = who or b["who"], sent or b["sent"] or time.time()
    if p["role"] != "staff" or not p["active"] or p["outlet"] != b["outlet"]:
        return False
    if who not in ("team", "new"):
        return p["id"] == who
    since = (engine.now() - engine.dt.timedelta(seconds=time.time() - sent, days=NEW)).date().isoformat()
    return (not b["station"] or b["station"] in js(p["skills"], [])) and (who == "team" or (p["since"] or "") >= since)


def people(b, who=None, sent=None, staff=None):
    return [p for p in (db().rows("select * from people where ws=? order by rowid", b["ws"]) if staff is None else staff) if _fits(b, p, who, sent)]


def send(actor, i, who):
    b = _mine(actor, i)
    who = str(who or b["who"])
    ppl = people(b, who, time.time())
    if who != "new" and not ppl:
        raise Refuse("There’s nobody to send that to.")
    with db().tx():
        db().run("update briefs set who=?, sent=?, by=? where id=?", who, time.time(), actor["id"], b["id"])
        db().run("delete from heard where brief=?", b["id"])
        text = js(b["text"], {})
        for p in ppl:
            push.staff(p["id"], "brief", body=(text.get(p["lang"]) or text["en-IN"])["title"])
        engine.log(b["ws"], b["outlet"], actor, f"Sent a brief: {text['en-IN']['title']}")
        bump(b["ws"])
    return len(ppl)


def learned(p, i, how):
    """They listened to the end, or read it and said so. The first of the two is kept."""
    b = _may_hear(p, i)
    if p["role"] != "staff":
        return
    with db().tx():
        db().run("insert into heard(id,ws,brief,person,how,at) values(?,?,?,?,?,?) on conflict(id) do nothing", f"{b['id']}.{p['id']}", b["ws"], b["id"], p["id"], "read" if how == "read" else "heard", time.time())
        bump(b["ws"])


# ---------- for the screens ----------

def _clips(b, text):
    have = {c["lang"]: c for c in db().rows("select lang, mark, ends from clips where brief=?", b["id"])}
    return {k: js(have[k]["ends"], []) for k, t in text.items() if k in have and have[k]["mark"] == _mark(t, k)}


def look(p, i=None):
    """Every brief at the outlets this person runs, or one of them."""
    outs, staff = [p["outlet"]] if p["outlet"] else engine.place(p["ws"]).outlets, db().rows("select * from people where ws=? order by rowid", p["ws"])
    out, names = [], {x["id"]: x["name"] for x in staff}
    for b in db().rows("select * from briefs where ws=? order by coalesce(sent,at) desc", p["ws"]) if not i else [_mine(p, i)]:
        if b["outlet"] not in outs:
            continue
        text, f = js(b["text"], {}), js(b["facts"], {})
        now, ppl = known(b["ws"], b["kind"], b["outlet"], b["station"]), people(b, staff=staff)
        seen = {x["person"]: x["how"] for x in db().rows("select person, how from heard where brief=?", b["id"])}
        out.append({"id": b["id"], "kind": b["kind"], "name": KINDS[b["kind"]], "outlet": b["outlet"], "outlet_name": OUTLETS[b["outlet"]], "station": b["station"], "who": b["who"], "by": names.get(b["by"]), "at": b["at"], "sent": b["sent"], "text": text, "clips": _clips(b, text),
                    "secs": _seconds(text["ta-IN"]), "old": f"The shift is now {engine.hour(now['start'])} to {engine.hour(now['end'])}, and {now['lead'] or 'the owner'} is who to ask." if any(f.get(k) != now[k] for k in ("start", "end", "lead") if k in now) else None,
                    "people": [{"id": x["id"], "name": x["name"], "lang": LANGS[x["lang"]][0], "how": seen.get(x["id"])} for x in ppl] if b["sent"] else [],
                    "sizes": {"team": len(people(b, "team", time.time(), staff)), "new": len(people(b, "new", time.time(), staff))}})
    return out[0] if i else out


def feed(p):
    """The briefs one member of staff has been sent, newest first, in their language."""
    if not p["outlet"]:
        return []
    out, seen = [], {x["brief"] for x in db().rows("select brief from heard where person=?", p["id"])}
    for b in db().rows("select * from briefs where ws=? and outlet=? and sent is not null order by sent desc", p["ws"], p["outlet"]):
        if _fits(b, p):
            text = js(b["text"], {})
            t = text.get(p["lang"]) or text["en-IN"]
            by = db().one("select name from people where id=?", b["by"])
            out.append({"id": b["id"], "kind": b["kind"], "title": t["title"], "lines": t["lines"], "by": by and by["name"], "at": b["sent"], "seen": b["id"] in seen, "ends": _clips(b, {p["lang"]: t}).get(p["lang"]), "secs": _seconds(t)})
    return out[:12]


# ---------- the one each sample restaurant starts with ----------

def example(ws, place):
    try:
        with open(os.path.join(READY, place + ".json"), encoding="utf-8") as f:
            x = json.load(f)
    except FileNotFoundError:
        return
    lead, i, at = next(p for p in PLACES[place].people if p[2] == "manager" and p[3] == x["outlet"]), new_id(), time.time() - 2 * 86400
    db().put("briefs", id=i, ws=ws, outlet=x["outlet"], station=x["station"], kind="job", said=x["said"], facts="{}", text=json.dumps(x["text"], ensure_ascii=False), who="team", by=f"{ws}.{lead[0]}", at=at, sent=at)
    for lang, ends in x["ends"].items():
        db().put("clips", id=f"{i}.{lang}", ws=ws, brief=i, lang=lang, mark=_mark(x["text"][lang], lang), ends=json.dumps(ends), data=None)
    for k in x["heard"]:
        db().put("heard", id=f"{i}.{ws}.{k}", ws=ws, brief=i, person=f"{ws}.{k}", how="heard", at=at + 3600)

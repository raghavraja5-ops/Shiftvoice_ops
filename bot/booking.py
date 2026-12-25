"""The guest side: answers about dishes and books real, free tables. Code decides; Sarvam only reads the sentence."""
import calendar
import json
import re
import time

from . import engine, speech, understand
from .config import DISHES, OUTLETS
from .store import bump, db, js, new_id

IST = 19800
OPEN, LAST = 12, 22  # first and last booking hour
STAY = 90 * 60
YES = re.compile(r"\b(yes|yeah|yep|ok|okay|sure|confirm|book it|please do|haan?|haa|ji haan|theek hai|thik hai|sari|aama|howdu|haudu)\b|हाँ|हां|ठीक|ஆமா|சரி|ಹೌದು|ಸರಿ", re.I)
NO = re.compile(r"\b(no|nope|nahi|nahin|cancel|don't|dont|change|wait|vendam|beda)\b|नहीं|வேண்டாம்|ಬೇಡ", re.I)

SYSTEM = """You read what a restaurant guest says and return JSON only, on one line:
{"intent":"book|menu|other","party":<number or null>,"date":"YYYY-MM-DD or null","time":"HH:MM 24h or null","name":"<or null>","phone":"<digits or null>","dish":"<or null>"}
Fill only what this message says. Never guess. Convert words to numbers (chaar log = 4, family of six = 6). Times without am/pm between 1 and 11 are evening for dinner, afternoon for lunch.
intent menu = asking whether a dish is available. A bare name, number, date or time answers the question they were asked."""


def _today(t=None):
    return time.gmtime((t or time.time()) + IST)


def day_of(ts):
    return time.strftime("%Y-%m-%d", time.gmtime(ts + IST))


def _stamp(date, hm):
    return calendar.timegm(time.strptime(f"{date} {hm}", "%Y-%m-%d %H:%M")) - IST


def nice(ts):
    t = time.gmtime(ts + IST)
    day = "tonight" if day_of(ts) == day_of(time.time()) and t.tm_hour >= 17 else "today" if day_of(ts) == day_of(time.time()) else time.strftime("%a ", t) + str(t.tm_mday) + time.strftime(" %b", t)
    return f"{day}, {engine.clock(ts)}"


def on(ts):
    n = nice(ts).replace(", ", " at ")
    return n if n.startswith(("today", "tonight")) else "on " + n


def people(n):
    return "1 person" if n == 1 else f"{n} people"


def free_table(ws, outlet, starts, party):
    busy = {b["tbl"] for b in db().rows("select tbl from bookings where ws=? and outlet=? and state='booked' and starts<? and starts>?", ws, outlet, starts + STAY, starts - STAY)}
    fits = sorted((cap, t) for t, cap in OUTLETS[outlet]["tables"].items() if cap >= party and t not in busy)
    return fits[0][1] if fits else None


def options(ws, outlet, starts, party):
    """Nearest free times the same evening, then the other outlet at the time they asked for."""
    out = []
    for mins in (30, -30, 60, -60, 90, -90, 120):
        s = starts + mins * 60
        t = time.gmtime(s + IST)
        if day_of(s) == day_of(starts) and OPEN <= t.tm_hour <= LAST and (t.tm_hour < LAST or t.tm_min == 0) and s > time.time() and free_table(ws, outlet, s, party):
            out.append({"outlet": outlet, "starts": s, "label": engine.clock(s)})
        if len(out) == 2:
            break
    for o in OUTLETS:
        if o != outlet and free_table(ws, o, starts, party):
            out.append({"outlet": o, "starts": starts, "label": f"{engine.clock(starts)} at {OUTLETS[o]['name']}"})
    return out


def read(text, asked):
    now = _today()
    ctx = f"Today is {time.strftime('%A %Y-%m-%d', now)}, time {time.strftime('%H:%M', now)}. They were just asked for: {asked or 'nothing'}."
    ex = [("Today is Friday 2026-12-25, time 18:00. They were just asked for: nothing.\nGuest: table for four tomorrow at 8, mutton biryani milega?",
           {"intent": "book", "party": 4, "date": "2026-12-26", "time": "20:00", "name": None, "phone": None, "dish": "mutton biryani"}),
          ("Today is Friday 2026-12-25, time 18:00. They were just asked for: name and phone.\nGuest: Asha, 98450 55501",
           {"intent": "book", "party": None, "date": None, "time": None, "name": "Asha", "phone": "9845055501", "dish": None}),
          ("Today is Friday 2026-12-25, time 18:00. They were just asked for: day and time.\nGuest: aaj raat saadhe aath baje",
           {"intent": "book", "party": None, "date": "2026-12-25", "time": "20:30", "name": None, "phone": None, "dish": None})]
    return speech.ask_json(SYSTEM, ex, f"{ctx}\nGuest: {text}", 200)


DAY = re.compile(r"today|tonight|tomorrow|day|week|\baaj\b|\bkal\b|parso|naalai|naalaikku|innaiku|naale|ivattu|\b\d{1,2}(st|nd|rd|th)\b|\d/\d|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
                 r"|\b(mon|tue|wed|thu|fri|sat|sun)\b|आज|कल|परसों|वार|तारीख|இன்ன|இன்று|நாளை|கிழமை|ಇವತ್ತು|ಇಂದು|ನಾಳೆ|ವಾರ|ದಿನ", re.I)


def merge(s, d, text):
    """Copy only values that pass a check in code."""
    p = d.get("party")
    if isinstance(p, (int, float)) and 1 <= p <= 60:
        s["party"] = int(p)
    # "Make it 9 PM" must not move the day, so a known date changes only when they name one.
    if re.fullmatch(r"\d{4}-\d\d-\d\d", str(d.get("date") or "")) and (not s.get("date") or DAY.search(text)):
        s["date"] = d["date"]
    if re.fullmatch(r"\d\d:\d\d", str(d.get("time") or "")):
        h, m = map(int, d["time"].split(":"))
        if h < 24 and m < 60:
            if 1 <= h < 11 and not re.search(r"\b(am|morning|subah)\b|सुबह", text, re.I):
                h += 12
            s["time"] = f"{h:02d}:{m:02d}"
    n = re.sub(r"[^\w\s.\u0900-\u0dff-]", "", str(d.get("name") or "")).strip()
    if n and n.lower() not in ("null", "none", "guest"):
        s["name"] = n[:40]
    ph = re.sub(r"\D", "", str(d.get("phone") or ""))[-10:]
    if len(ph) == 10 and ph[-4:] in re.sub(r"\D", "", text):
        s["phone"] = ph
    dish = understand.resolve(str(d.get("dish") or "")) if d.get("dish") else None
    if dish in DISHES:
        s["dish"] = dish
    elif dish:
        s["about"] = dish


def turn(ws, chat, text, heard_lang=None, choice=None):
    g = db().one("select * from guests where id=? and ws=?", chat, ws)
    if not g:
        raise engine.Refuse("This chat has ended. Refresh to start again.")
    s, log = js(g["slots"], {}), js(g["log"], [])
    text = re.sub(r"\s+", " ", text or "").strip()[:400]
    lang = speech.script_lang(text) or (heard_lang if heard_lang in ("hi-IN", "ta-IN", "kn-IN") else None) or (s.get("lang") if len(re.findall("[a-z]{2,}", text, re.I)) < 5 else None) or "en-IN"
    s["lang"] = lang
    if text:
        log.append({"who": "guest", "text": text})
    elif choice is not None and s.get("offers") and 0 <= choice < len(s["offers"]):
        log.append({"who": "guest", "text": s["offers"][choice]["label"]})
    elif choice is not None and s.get("ready"):
        log.append({"who": "guest", "text": "Yes, book it" if choice == 1 else "Change something"})
    reply, card = _step(ws, g, s, text, choice)
    shown = speech.translate(reply, lang) if lang != "en-IN" and speech.ready() else reply
    log.append({"who": "bot", "text": shown, "card": card, "lang": lang})
    db().run("update guests set slots=?, log=?, at=?, outlet=? where id=?", json.dumps(s), json.dumps(log[-60:], ensure_ascii=False), time.time(), s.get("outlet", g["outlet"]), chat)
    return {"text": shown, "lang": lang, "log": log[-60:]}


def _step(ws, g, s, text, choice):
    s.setdefault("outlet", g["outlet"])
    if choice is not None and s.get("offers"):
        if not 0 <= choice < len(s["offers"]):
            raise engine.Refuse("Pick one of the choices.")
        o = s.pop("offers")[choice]
        s["outlet"], s["date"] = o["outlet"], day_of(o["starts"])
        s["time"] = time.strftime("%H:%M", time.gmtime(o["starts"] + IST))
        return _next(ws, s)
    if choice is not None and s.get("ready"):
        return _book(ws, s) if choice == 1 else _change(s)
    if s.get("ready"):
        if NO.search(text):
            s.pop("ready")
            if not re.search(r"\d", text) and len(text.split()) < 5:
                return _change(s)
        elif YES.search(text) and len(text.split()) <= 6:
            return _book(ws, s)
    s.pop("offers", None)
    s.pop("ready", None)
    if s.get("booked") and re.search(r"thank|shukriya|dhanyavaad|nandri|bye", text, re.I):
        return "You're welcome. See you soon.", None
    d = read(text, s.get("asked"))
    had = s.get("dish")
    for k in ("dish", "about"):
        s.pop(k, None)
    for o, v in OUTLETS.items():
        if v["name"].lower() in text.lower():
            s["outlet"] = o
    if s.get("booked"):
        for k in ("booked", "date", "time", "party", "asked"):
            s.pop(k, None)
    merge(s, d, text)
    first = _dish_line(ws, s, s.get("dish"), s.get("about"), g["id"])
    s["dish"] = s.get("dish") or had
    if d.get("intent") != "book" and not any(d.get(k) for k in ("party", "date", "time", "name", "phone")):
        if s.get("party") or s.get("date"):  # part-way through a booking: answer, then carry on
            if re.search(r"discount|offer|free|kam kar|छूट|डिस्काउंट|தள்ளுபடி|ರಿಯಾಯಿತಿ", text, re.I):
                first = "I can't change prices or give discounts. Please ask the manager at the restaurant."
            reply, card = _next(ws, s)
            return (first or "I can only help with tables and tonight's menu.") + " " + reply, card
        s["asked"] = None
        if first:
            return first + " Shall I book you a table?", None
        return "I can tell you what's cooking tonight, or book you a table. How many people, and when?", None
    reply, card = _next(ws, s)
    return (first + " " + reply if first else reply), card


def _dish_line(ws, s, dish, about, chat=None):
    today = s.get("date") in (None, day_of(time.time()))
    m = engine.menu(ws, s["outlet"])
    if about and not dish:
        have = [v["name"] for k, v in m.items() if about in DISHES[k]["needs"] and v["sell"]]
        return f"Yes, we have {' and '.join(have[:3])}." if have else f"Sorry, {engine.label(about)} dishes are finished tonight."
    if not dish:
        return ""
    if not today:
        return f"{m[dish]['name']} is on our menu. I can't promise it for another day."
    if m[dish]["sell"]:
        return f"Yes, we have {m[dish]['name']}" + (f", but only {m[dish]['left']} plates." if m[dish]["left"] else ".")
    if chat:
        engine.asked(ws, s["outlet"], dish, chat, "guest chat")
    alt = engine.swaps(ws, s["outlet"], dish, False)
    return f"Sorry, {m[dish]['name']} is finished tonight." + (f" {m[alt[0]]['name']} is available." if alt else "")


def _next(ws, s):
    if not s.get("party"):
        s["asked"] = "number of people"
        return "For how many people?", None
    if s["party"] > 10:
        s["asked"] = None
        if not s.get("name") or not s.get("phone"):
            s["asked"] = "name and phone"
            return f"For {s['party']} people, the manager will call you back. Please tell me your name and phone number.", None
        if not s.get("called"):
            s["called"] = True
            db().put("bookings", id=new_id(), ws=ws, outlet=s["outlet"], party=s["party"], name=s["name"], phone=s["phone"], at=time.time(), state="call", source="guest chat")
            engine.log(ws, s["outlet"], None, f"{s['name']} asked for a table for {s['party']}")
            bump(ws)
        return f"Thank you, {s['name']}. The manager will call you about a table for {s['party']}.", None
    if not s.get("date") or not s.get("time"):
        if s.get("time") and not s.get("date"):
            s["asked"] = "day"
            return "Which day?", None
        s["asked"] = "day and time"
        return "Which day, and what time?" if not s.get("date") else "What time?", None
    try:
        starts = _stamp(s["date"], s["time"])
    except ValueError:
        s.pop("date")
        s["asked"] = "day"
        return "Which day is that?", None
    t = time.gmtime(starts + IST)
    if starts < time.time():
        s.pop("time")
        s["asked"] = "time"
        return "That time has passed. What time later on?", None
    if starts > time.time() + 60 * 86400:
        s.pop("date")
        s["asked"] = "day"
        return "I can only book up to two months ahead. Which day?", None
    if not OPEN <= t.tm_hour <= LAST or (t.tm_hour == LAST and t.tm_min):
        s.pop("time")
        s["asked"] = "time"
        return "We take bookings from 12 noon to 10 PM. What time suits you?", None
    if not free_table(ws, s["outlet"], starts, s["party"]):
        s["offers"] = options(ws, s["outlet"], starts, s["party"])
        if not s["offers"]:
            s.pop("offers")
            s.pop("time")
            s["asked"] = "time"
            return "Sorry, we're full then. Would another day work?", None
        return f"Sorry, there is no free table for {s['party']} people {on(starts)}. These are free:", {"kind": "pick", "options": [o["label"] for o in s["offers"]]}
    if not s.get("name") or not s.get("phone"):
        s["asked"] = "name and phone"
        return f"We have a free table for {people(s['party'])} {on(starts)} in {OUTLETS[s['outlet']]['name']}. " + ("Please tell me your name and phone number." if not s.get("name") and not s.get("phone") else "What name?" if not s.get("name") else "And a 10-digit phone number?"), None
    s["ready"], s["asked"] = True, "yes or no"
    return "Shall I book this?", {"kind": "confirm", "party": s["party"], "when": nice(starts), "outlet": OUTLETS[s["outlet"]]["name"], "name": s["name"], "phone": s["phone"]}


def _change(s):
    s.pop("ready", None)
    s["asked"] = "what to change"
    return "Okay. What should I change?", None


def _book(ws, s):
    starts = _stamp(s["date"], s["time"])
    with db().tx():
        table = free_table(ws, s["outlet"], starts, s["party"])
        if table:
            db().put("bookings", id=new_id(), ws=ws, outlet=s["outlet"], tbl=table, starts=starts, party=s["party"], name=s["name"], phone=s["phone"],
                     note=engine.label(s["dish"]) if s.get("dish") else None, at=time.time(), state="booked", source="guest chat")
            engine.log(ws, s["outlet"], None, f"Booked {s['name']}, {s['party']} people, {nice(starts)}, table {table}")
            bump(ws)
    s.pop("ready", None)
    if not table:
        return _next(ws, s)
    s["booked"] = True
    return f"Your table for {people(s['party'])} is booked {on(starts)} in {OUTLETS[s['outlet']]['name']}. See you, {s['name']}.", {"kind": "booked", "party": s["party"], "when": nice(starts), "outlet": OUTLETS[s["outlet"]]["name"], "name": s["name"]}

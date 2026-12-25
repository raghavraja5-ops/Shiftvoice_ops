"""One conversation turn: hear, understand, check permission, act, answer."""
import json
import re

from . import access, engine, speech, understand
from .config import CHANNELS, DISHES, ITEMS, LANGS, OUTLETS
from .store import bump, db, js

SCRIPT = {"hi-IN": ("\u0900", "\u097f"), "ta-IN": ("\u0b80", "\u0bff"), "kn-IN": ("\u0c80", "\u0cff")}

# Kitchen replies are written out per language so they are instant and always say the same thing.
SAY = {
    "off": {"en-IN": "{x} is off. {n} stopped. I've told the counter.", "hi-IN": "{x} बंद कर दिया। {n} हटा दीं। काउंटर को बता दिया।",
            "ta-IN": "{x} நிறுத்தியாச்சு. {n} எடுத்தாச்சு. கவுண்டர்ல சொல்லியாச்சு.", "kn-IN": "{x} ನಿಲ್ಲಿಸಿದ್ದೇನೆ. {n} ತೆಗೆದಿದ್ದೇನೆ. ಕೌಂಟರ್‌ಗೆ ಹೇಳಿದ್ದೇನೆ."},
    "low": {"en-IN": "{x}, {left} left. Noted.", "hi-IN": "{x}, {left} बचे हैं। लिख लिया।", "ta-IN": "{x}, {left} இருக்கு. குறிச்சாச்சு.", "kn-IN": "{x}, {left} ಉಳಿದಿದೆ. ಬರೆದುಕೊಂಡೆ."},
    "lowoff": {"en-IN": "{x}, {left} left. Kept for tables, coming off delivery.", "hi-IN": "{x}, {left} बचे हैं। टेबल के लिए रखे, डिलीवरी से हटा रहे हैं।",
               "ta-IN": "{x}, {left} இருக்கு. டேபிளுக்கு மட்டும், டெலிவரில எடுக்கிறோம்.", "kn-IN": "{x}, {left} ಉಳಿದಿದೆ. ಟೇಬಲ್‌ಗೆ ಮಾತ್ರ, ಡೆಲಿವರಿಯಿಂದ ತೆಗೆಯುತ್ತಿದ್ದೇವೆ."},
    "broken": {"en-IN": "{x} is down. {n} paused. I've told the counter.", "hi-IN": "{x} बंद है। {n} रोक दीं। काउंटर को बता दिया।",
               "ta-IN": "{x} வேலை செய்யல. {n} நிறுத்தியாச்சு. கவுண்டர்ல சொல்லியாச்சு.", "kn-IN": "{x} ಕೆಲಸ ಮಾಡ್ತಿಲ್ಲ. {n} ನಿಲ್ಲಿಸಿದ್ದೇನೆ. ಕೌಂಟರ್‌ಗೆ ಹೇಳಿದ್ದೇನೆ."},
    "back": {"en-IN": "{x} is back on.", "hi-IN": "{x} वापस चालू कर दिया।", "ta-IN": "{x} திரும்ப வந்தாச்சு.", "kn-IN": "{x} ಮತ್ತೆ ಶುರು ಮಾಡಿದ್ದೇನೆ."},
    "already": {"en-IN": "{x} is already marked.", "hi-IN": "{x} पहले से लिखा है।", "ta-IN": "{x} ஏற்கனவே குறிச்சாச்சு.", "kn-IN": "{x} ಆಗಲೇ ಬರೆದಿದ್ದೇನೆ."},
    "wasnt": {"en-IN": "{x} was never marked finished.", "hi-IN": "{x} बंद नहीं था।", "ta-IN": "{x} நிறுத்தவே இல்லை.", "kn-IN": "{x} ನಿಲ್ಲಿಸಿರಲಿಲ್ಲ."},
    "undone": {"en-IN": "Undone. {x} is on again.", "hi-IN": "वापस लिया। {x} चालू है।", "ta-IN": "மாத்தியாச்சு. {x} இருக்கு.", "kn-IN": "ವಾಪಸ್ ತೆಗೆದುಕೊಂಡೆ. {x} ಇದೆ."},
    "have": {"en-IN": "Good. {x} stays on.", "hi-IN": "ठीक है। {x} चालू रहेगा।", "ta-IN": "சரி. {x} இருக்கும்.", "kn-IN": "ಸರಿ. {x} ಇರುತ್ತೆ."},
    "which": {"en-IN": "Which one?", "hi-IN": "कौन सा?", "ta-IN": "எது?", "kn-IN": "ಯಾವುದು?"},
    "sure": {"en-IN": "Is it finished, or do you have it?", "hi-IN": "खत्म है, या अभी है?", "ta-IN": "தீந்துச்சா, இல்ல இருக்கா?", "kn-IN": "ಖಾಲಿ ಆಯ್ತಾ, ಇಲ್ಲ ಇದೆಯಾ?"},
    "yes_out": {"en-IN": "{x} is finished", "hi-IN": "{x} खत्म", "ta-IN": "{x} தீந்துச்சு", "kn-IN": "{x} ಖಾಲಿ"},
    "yes_have": {"en-IN": "We have {x}", "hi-IN": "{x} है", "ta-IN": "{x} இருக்கு", "kn-IN": "{x} ಇದೆ"},
    "howmany": {"en-IN": "How many plates are left?", "hi-IN": "कितनी प्लेट बची हैं?", "ta-IN": "எத்தனை பிளேட் இருக்கு?", "kn-IN": "ಎಷ್ಟು ಪ್ಲೇಟ್ ಉಳಿದಿದೆ?"},
    "again": {"en-IN": "I didn't catch a dish. Say it once more?", "hi-IN": "डिश समझ नहीं आई। एक बार फिर बोलिए?", "ta-IN": "டிஷ் புரியல. இன்னொரு தடவை சொல்லுங்க?", "kn-IN": "ಡಿಶ್ ಗೊತ್ತಾಗಲಿಲ್ಲ. ಇನ್ನೊಮ್ಮೆ ಹೇಳಿ?"},
}
COUNT = {"en-IN": ("1 dish", "{} dishes"), "hi-IN": ("1 डिश", "{} डिश"), "ta-IN": ("1 டிஷ்", "{} டிஷ்"), "kn-IN": ("1 ಡಿಶ್", "{} ಡಿಶ್")}


def local(item, lang):
    if lang in SCRIPT:
        lo, hi = SCRIPT[lang]
        for s in (DISHES.get(item) or ITEMS[item])["say"]:
            if any(lo <= c <= hi for c in s):
                return s
    return engine.label(item)


def line(kind, lang, item=None, n=0, left=None):
    lang = lang if lang in LANGS else "en-IN"
    c = COUNT[lang]
    return SAY[kind][lang].format(x=local(item, lang) if item else "", n=c[0] if n == 1 else c[1].format(n), left=left)


def speak_result(r, lang):
    k, item = r["kind"], r.get("item")
    if k == "off":
        return line("off", lang, item, len(r["stopped"]))
    if k == "broken":
        return line("broken", lang, item, len(r["stopped"]))
    if k == "low":
        return line("lowoff" if r["off_delivery"] else "low", lang, item, left=r["left"])
    if k in SAY:
        return line(k, lang, item)
    if k == "asked":
        return f"I've asked the kitchen about {engine.label(item)}. You'll see the answer on the menu."
    if k == "taskdone":
        return f"{CHANNELS[r['channel']]['name']} done in {engine.took(r['seconds'])}. Thank you."
    return "Done."


def pick_lang(person, heard_lang, text):
    return speech.script_lang(text) or (heard_lang if heard_lang in LANGS else None) or person["lang"]


def turn(person, outlet, text, heard_lang=None, rid=None, choice=None):
    """Returns {text, lang}. Every reply is also stored in the conversation."""
    ws = person["ws"]
    text = re.sub(r"\s+", " ", (text or "").replace("’", "'")).strip()[:500]
    lang, th = pick_lang(person, heard_lang, text), person["id"]
    if rid:
        seen = db().one("select id from messages where ws=? and rid=?", ws, rid)
        if seen:
            r = db().one("select text,lang from messages where ws=? and thread=? and who='bot' and text<>'' and id>? order by id limit 1", ws, th, seen["id"])
            return r or {"text": "", "lang": lang}
    if text:
        engine.say(person, outlet, text, who="person", lang=lang, rid=rid)
        bump(ws)
    waiting = db().one("select * from pending where ws=? and person=? and thread=?", ws, person["id"], th)
    db().run("delete from pending where ws=? and person=? and thread=?", ws, person["id"], th)
    out = []
    try:
        if waiting and engine.now() - waiting["at"] < 180:
            p = js(waiting["data"])
            got = choice if choice is not None else match(p, text)
            if got is not None:
                out.append(resume(person, p, got, lang))
                return finish(outlet, person, out, lang)
        if choice is not None:
            raise engine.Refuse("That question has expired. Please say it again.")
        acts, _ = understand.understand(text)
        for a in acts:
            out.append(act(person, outlet, a, text, lang))
    except engine.Ask as q:
        out.append(ask(person, th, q, text, lang))
    except access.Denied as e:
        engine.log(ws, outlet, person, f"Not allowed: {access.PERMS[e.perm][0]}", False)
        out.append((str(e), None, "en-IN"))
    except (engine.Refuse, speech.SpeechError) as e:
        out.append((str(e), None, "en-IN"))
    return finish(outlet, person, out, lang)


def finish(outlet, person, out, lang):
    texts = []
    for text, card, l in out:
        if text or card:
            engine.say(person, outlet, text, card, lang=l or lang)
            texts.append((text, l or lang))
    bump(person["ws"])
    return {"text": " ".join(t for t, _ in texts if t), "lang": texts[0][1] if texts else lang}


def ask(person, th, q, text, lang):
    data = {"then": q.then, "options": q.options, "heard": text}
    db().run("insert or replace into pending(ws,person,thread,data,at) values(?,?,?,?,?)", person["ws"], person["id"], th, json.dumps(data), engine.now())
    said = line(q.key, lang) if q.key in SAY else q.text
    opts = [{"id": o["id"], "label": local(o["id"], lang) if o["id"] in DISHES else o["label"]} for o in q.options]
    return said, {"kind": "ask", "options": opts, "for": person["id"]}, lang if q.key in SAY else "en-IN"


def match(p, text):
    ids = [o["id"] for o in p["options"]]
    found = [i for i in understand.find_items(text) if i in ids]
    if len(set(found)) == 1:
        return found[0]
    words = set(understand._norm(text).split())
    # "Mutton" answers "Mutton or Chicken Biryani?"
    if p["then"]["do"] == "sure":
        q = understand.quick(text)
        if q and len(q) == 1:
            return "finished" if q[0]["type"] in ("finished", "broken") else "have"
    near = [i for i in ids if i in DISHES and set(understand.find_items(text)) & set(DISHES[i]["needs"])]
    if len(near) == 1:
        return near[0]
    nums = [int(w) if w.isdigit() else understand.NUMS.get(w) for w in words if w.isdigit() or w in understand.NUMS]
    if p["then"].get("action") == "low" and "item" in p["then"] and len(nums) == 1:
        return nums[0]
    if "no" in ids:
        if words & {"no", "nahi", "नहीं", "illa", "இல்ல", "ಇಲ್ಲ"}:
            return "no"
        if words & {"yes", "haan", "haa", "han", "हाँ", "हां", "aama", "ஆமா", "haudu", "ಹೌದು"}:
            return next(i for i in ids if i != "no")
    if set(ids) <= set(OUTLETS):
        return next((o for o in OUTLETS if o in understand._norm(text)), None)
    return None


def resume(person, p, got, lang):
    then = p["then"]
    if got not in [o["id"] for o in p["options"]] and not (then.get("action") == "low" and isinstance(got, int)):
        raise engine.Refuse("Pick one of the choices.")
    if got == "no":
        return "Okay. Nothing changed.", None, "en-IN"
    if then["do"] == "ask_kitchen":
        return speak_result(engine.ask_kitchen(person, then["outlet"], got), lang), None, "en-IN"
    if then["do"] == "sure":
        if got == "have" and not any(s["item"] == then["item"] for s in engine.stops(person["ws"], then["outlet"])):
            return line("have", lang, then["item"]), None, lang
        return speak_result(engine.report(person, then["outlet"], "finished" if got == "finished" else "back", then["item"], heard=p["heard"]), lang), None, lang
    if then["do"] == "outlet":
        return act(person, got, then["act"], p["heard"], lang)
    item, left = then.get("item") or got, then.get("left")
    if "item" in then:
        left = got
    return speak_result(engine.report(person, then["outlet"], then["action"], item, left, then.get("minutes"), p["heard"]), lang), None, lang


def act(person, outlet, a, text, lang):
    kind, item, ws = a["type"], a["item"], person["ws"]
    if kind in ("finished", "low", "back", "broken"):
        if not item:
            return line("again", lang), None, lang
        if outlet == "all":
            raise engine.Ask("At which outlet?", [{"id": o, "label": v["name"]} for o, v in OUTLETS.items()], {"do": "outlet", "act": a}, "outlet")
        if a.get("unsure") and access.can(person, "stock.report", outlet):  # "not finished" and "none left" sound alike, so ask
            raise engine.Ask("Is it finished, or do you have it?", [{"id": "finished", "label": line("yes_out", lang, item)}, {"id": "have", "label": line("yes_have", lang, item)}],
                             {"do": "sure", "item": item, "outlet": outlet}, "sure")
        if not access.can(person, "stock.report", outlet):
            if access.can(person, "stock.ask", outlet) and kind in ("finished", "low", "broken"):
                return speak_result(engine.ask_kitchen(person, outlet, item), lang), None, "en-IN"
            raise access.Denied("stock.report", "Only the kitchen or a manager can change that.")
        return speak_result(engine.report(person, outlet, kind, item, a["left"], a["minutes"], text), lang), None, lang
    if kind == "done":
        access.need(person, "task.done")
        said = a["mention"].lower() + " " + text.lower()
        chans = [c for c in ("swiggy", "zomato") if c in said] or ["swiggy", "zomato"]
        outs = [outlet] if outlet != "all" else list(OUTLETS)
        ks = [k for o in outs for k in db().rows("select id,channel from tasks where ws=? and outlet=? and done is null and cancelled is null", ws, o) if k["channel"] in chans]
        if not ks:
            return "Nothing is waiting there.", None, "en-IN"
        return " ".join(speak_result(engine.task_done(person, k["id"]), lang) for k in ks), None, "en-IN"
    if kind == "rule":
        access.need(person, "rules.change")
        rid, back = engine.propose_rule(person, understand.read_rule(text), text)
        return "Here's how I understood it. Switch it on?", {"kind": "rule", "id": rid}, "en-IN"
    return answer(person, outlet, a, text, lang)


# ---------- answering questions, from facts the person is allowed to see ----------

NIGHT = re.compile(r"how('?s| is| are| was)\b.*\b(night|tonight|things|today|going|it)\b|kaisa|kaise|status|summary|update|brief|कैसा|कैसे|எப்படி|ಹೇಗಿ", re.I)


def facts(person, outlet):
    ws, out = person["ws"], {}
    outs = [o for o in OUTLETS if (person["outlet"] in (None, o)) and outlet in ("all", o)]
    for o in outs:
        m = engine.menu(ws, o)
        f = {"sold out": [v["name"] for v in m.values() if not v["sell"]], "running low": [f"{v['name']}: {v['left']} left" for v in m.values() if v["left"]],
             "available": [v["name"] for v in m.values() if v["sell"]]}
        t = engine.tonight(ws, o)
        if access.can(person, "report.view", o):
            f["things the kitchen ran out of tonight"] = [f"{s['item']} at {engine.clock(s['at'])}" for s in t["ran_out"]]
            f["average time to get off Swiggy and Zomato"] = engine.took(t["off_seconds"]) if t["off_seconds"] is not None else "nothing to measure yet"
            f["still on sale by mistake"] = [f"{', '.join(k['dishes'])} on {k['app']}" for k in t["still_on_sale"]]
            f["supplier orders waiting for approval"] = t["supplier_waiting"]
            f["sales kept from affected orders (rupees)"], f["sales lost from affected orders (rupees)"], f["sales at risk now (rupees)"] = t["kept"], t["lost"], t["risk"]
            f["affected orders kept"], f["affected orders cancelled"] = t["kept_n"], t["lost_n"]
            f["requests for a dish after it finished"] = {x["name"]: x["n"] for r in t["ran_out"] for x in r["asked_for"]}
            f["total sales or profit for the night"] = "not known to this app"
        if person["role"] != "cook":
            f["open orders"], f["orders that need a swap"] = t["orders_open"], t["risk_n"]
            f["bookings made tonight"], f["guests in those bookings"] = t["bookings"]["n"], t["bookings"]["p"]
        out[OUTLETS[o]["name"]] = f
    return out


def both(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def plain_brief(person, outlet):
    """The night in a few sentences, written by code so it can't drift from the facts."""
    out = []
    for name, f in facts(person, outlet).items():
        s = f"At {name}, " + ("nothing is sold out." if not f["sold out"] else f"{both(f['sold out'])} {'is' if len(f['sold out']) == 1 else 'are'} sold out.")
        late = sorted({k.rsplit(" on ", 1)[1] for k in f.get("still on sale by mistake", [])})
        if late:
            s += f" {both(late)} {'is' if len(late) == 1 else 'are'} still selling {'it' if len(f['sold out']) == 1 else 'them'}."
        if f.get("orders that need a swap"):
            n = f["orders that need a swap"]
            s += f" {n} order{'s' if n != 1 else ''} need{'s' if n == 1 else ''} an answer."
        if f.get("affected orders kept"):
            s += f" {engine.plural(f['affected orders kept'], 'affected order')} kept, worth ₹{f['sales kept from affected orders (rupees)']:,}."
        if f.get("sales lost from affected orders (rupees)"):
            s += f" ₹{f['sales lost from affected orders (rupees)']:,} lost."
        if f.get("requests for a dish after it finished"):
            s += f" {engine.plural(sum(f['requests for a dish after it finished'].values()), 'request')} came after a dish finished."
        if f.get("supplier orders waiting for approval"):
            n = f["supplier orders waiting for approval"]
            s += f" {n} supplier order{'s need' if n != 1 else ' needs'} approval."
        if f.get("bookings made tonight"):
            n = f["bookings made tonight"]
            s += f" {n} new booking{'s' if n != 1 else ''}."
        out.append(s)
    return " ".join(out)


def answer(person, outlet, a, text, lang):
    item = a["item"]
    if a["type"] == "ask" and item in DISHES and outlet != "all":
        v = engine.menu(person["ws"], outlet)[item]
        if not v["sell"]:
            alt = engine.swaps(person["ws"], outlet, item, False)
            return f"No. {v['name']} is finished." + (f" Offer {engine.label(alt[0])}." if alt else ""), None, "en-IN"
        return f"Yes, {v['name']} is available" + (f". {v['left']} left." if v["left"] else "."), None, "en-IN"
    if a["type"] == "other" and not speech.ready():
        return line("again", lang), None, lang
    if NIGHT.search(text) and person["role"] in ("manager", "owner"):
        said = plain_brief(person, outlet)
        return (speech.translate(said, lang), None, lang) if lang != "en-IN" and speech.ready() else (said, None, "en-IN")
    f = facts(person, outlet)
    nums = lambda s: set(re.findall(r"\d+", s.replace(",", "")))
    data = json.dumps(f, ensure_ascii=False)
    want = LANGS.get(lang, "English")
    try:
        said = speech.chat([{"role": "system", "content":
                             f"You are ShiftVoice, a calm assistant inside a restaurant app, talking to {person['name']} ({access.ROLES[person['role']]}). "
                             f"Answer in {want}, in at most three short spoken sentences, using only the facts given. Answer exactly what they asked and nothing else. Zero or an empty list means none, so say none. If the facts don't cover it, say you can't see that. "
                             "Never claim you did something. No lists, no markdown."},
                            {"role": "user", "content": f"Facts right now: {data}\n\nThey said: {text}"}], 220, 0.2)
        said = re.sub(r"[*#`]", "", said).strip()
        if said and nums(said) <= nums(data) | nums(text):
            return said[:600], None, lang
    except speech.SpeechError:
        pass
    return plain_brief(person, outlet), None, "en-IN"


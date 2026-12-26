"""Sarvam, live. Speech comes in and goes out over open connections, so nobody waits for a recording to upload.

The key stays on the server and is never logged or sent to a browser."""
import base64
import collections
import difflib
import json
import os
import re
import threading
import time
import unicodedata
from urllib.parse import urlencode

import requests
from websockets.sync.client import connect

from .config import LANGS, STATIONS

HTTP = requests.Session()
HTTP.mount("https://", requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=32))
TERMS = ["shift", "leave", "extra pay", "advance", "limit", "salary", "rupees"]
RATE = 24000  # samples a second of the voice going out
KBPS = 64  # size of a recording that's kept


class SpeechError(Exception):
    pass


def key():
    return os.environ.get("SARVAM_API_KEY", "")


def ready():
    return bool(key())


def _head():
    return {"api-subscription-key": key()}


# ---------- thinking ----------

def stream_chat(messages, tools, hold=None, max_tokens=260, temperature=0.6):
    """Yields ("text", piece) while the answer is being written, then ("tools", [...]) if it wants to do something."""
    body = {"model": "sarvam-105b-conversations", "messages": messages, "stream": True, "temperature": temperature, "max_tokens": max_tokens}
    if tools:
        body["tools"] = tools
    for wait in (0.3, 0.7, 1.5, 0):
        try:
            r = HTTP.post("https://api.sarvam.ai/v2/chat/completions", headers=_head(), json=body, stream=True, timeout=(4, 12))
        except requests.RequestException:
            raise SpeechError("The assistant can't be reached.")
        if r.status_code != 429 or not wait:
            break
        r.close()
        time.sleep(wait)
    if r.status_code != 200:
        print("sarvam chat", r.status_code, r.text[:200], flush=True)
        r.close()
        raise SpeechError("The assistant is busy.")
    if hold is not None:
        hold.append(r)
    calls = {}
    try:
        for raw in r.iter_lines():
            if not raw.startswith(b"data: ") or raw == b"data: [DONE]":
                continue
            choice = (json.loads(raw[6:]).get("choices") or [None])[0]
            d = (choice or {}).get("delta") or {}
            if d.get("content"):
                yield "text", d["content"]
            for c in d.get("tool_calls") or []:
                x, f = calls.setdefault(c.get("index", 0), {"id": "", "name": "", "args": ""}), c.get("function") or {}
                x["id"] = c.get("id") or x["id"]
                x["name"] += f.get("name") or ""
                x["args"] += f.get("arguments") or ""
    except (requests.RequestException, ValueError, AttributeError, OSError):
        if not calls:
            raise SpeechError("The answer was cut off.")
    finally:
        r.close()
    if calls:
        yield "tools", list(calls.values())


def translate(text, lang, to="en-IN"):
    """From one supported language into another, the way people speak it."""
    if not ready() or lang == to or not text:
        return None
    try:
        r = HTTP.post("https://api.sarvam.ai/translate", headers=_head(), timeout=(4, 10),
                      json={"input": text[:900], "source_language_code": lang, "target_language_code": to, "model": "mayura:v1", "mode": "modern-colloquial"})
        return r.json().get("translated_text") if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        return None


def into(text, lang):
    """A sentence that came out in the wrong language, put right as well as it can be."""
    if script(text) == lang:  # only some letters are off: respell those pieces
        span = LANGS[lang][2]
        bad = r"[^\W\d_A-Za-zÀ-ɏ" + (f"{span[0]}-{span[1]}" if span else "") + r"][\u0900-\u0dff]*?(?=[\s\d.,!?]|$|[" + (f"{span[0]}-{span[1]}" if span else "") + "])"
        return re.sub(bad, lambda m: spell(m[0], lang) or "", text)
    return (translate(text, script(text) or "en-IN", lang) or text).strip()


def spell(text, to, src="auto"):
    """The same sounds in another script, for names."""
    try:
        r = HTTP.post("https://api.sarvam.ai/transliterate", headers=_head(), timeout=(3, 5), json={"input": text[:80], "source_language_code": script(text) or "en-IN" if src == "auto" else src, "target_language_code": to})
        return (r.json().get("transliterated_text") or "").strip(" .") or None if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        return None


def english(text, about="Speaker: a restaurant worker. Listener: the manager.", before=()):
    """Someone's words in plain English. The lines before it decide what "when will it come?" is about."""
    if not script(text):
        return text
    q = [{"role": "system", "content": f"You translate into natural, everyday English, line by line from a phone call about work shifts. {about} Keep every fact, name, amount and question, and add nothing. "
          "Read the earlier lines to see what a short line is about: after pay is mentioned, 'when will it come' means the money. 'कल' about a coming shift is 'tomorrow'. Words for looking after a shift mean taking that shift. 'கணக்கு', 'हिसाब', 'ಲೆಕ್ಕ' and 'లెక్క' are their pay record. " + ("Said at the end of a call, 'வெச்சிடறேன்' or 'रखता हूँ' means 'I'll hang up now'. " if re.search(r"வெச்சி|வச்சி|रखत", text) else "") + "Your whole reply is the English of the last line only."},
         {"role": "user", "content": ("Earlier lines:\n" + "\n".join(before) + "\n\nTranslate only this line:\n" if before else "") + text}]
    try:
        t = "".join(v for k, v in stream_chat(q, None, max_tokens=160, temperature=0) if k == "text").strip().strip('"')
    except SpeechError:
        t = ""
    return t or translate(text, script(text)) or text


# ---------- which language ----------

# English words every kitchen uses in any language. They say nothing about which one is being spoken.
BORROWED = set("ok okay yes yeah yep no thanks thank hello hi hey bye sorry please sure super fine shift leave pay salary money extra advance off day today tomorrow work working call late time manager owner limit sir madam boss one two three am pm rupees kitchen delivery supplier crates damaged stock".split())
ENGLISH = set("i you we he she it they is are was be do does did have has can can't could will won't would should not don't didn't i'm it's the a an my your his her their our me us them to for from in on at of and but or if what what's when where who who's why how much many come coming came get got give need want that this these there then because back tell ask know think just more than really about with list show put make change add up down any some all like speak talk every running low left finished".split())
HINDI = set("main mein mai nahi nahin hai hain hoon hun kal aaj kya kaise kab aap mujhe mera meri aaunga paunga raha rahi theek thik karo karna bolo".split())
WANTS = {"en-IN": r"\b(in|speak|talk) english\b|english[- ]?(la|le|ல|லே|mein|me|में|நல்லா)|இங்கிலீஷ்\s?(ல|லே|லயே|ல்|இல்)|अंग्रेज़?ी में|இன் இங்கிலீஷ்|ఇంగ్లీష్\s?లో|ಇಂಗ್ಲಿಷ್\s?(ನಲ್ಲಿ|ಅಲ್ಲಿ)", "ta-IN": r"\b(in|speak|talk) tamil\b|tamil[- ]?(la|le|ல|லே)|தமிழ்\s?(ல|லே|லயே|ல்|இல்)|தமிழில்|तमिल में|తమిళంలో|ತಮಿಳಲ್ಲಿ",
         "hi-IN": r"\b(in|speak|talk) hindi\b|hindi[- ]?(la|le|ல|mein|me|में)|ஹிந்தி\s?(ல|லே|யில்)|இந்தி\s?(ல|யில்)|हिंदी में|हिन्दी में|హిందీలో|ಹಿಂದಿಯಲ್ಲಿ|ಹಿಂದಿಲಿ", "kn-IN": r"\b(in|speak|talk) kannada\b|kannada[- ]?(la|dalli|ல)|கன்னட\S*\s?(ல|த்துல|த்தில்)|ಕನ್ನಡದಲ್ಲಿ|कन्नड़? में|కన్నడలో",
         "te-IN": r"\b(in|speak|talk) telugu\b|telugu[- ]?(lo|la|mein|me)|తెలుగులో|தெலுங்கு\s?(ல|லே)|तेलुगु में|ತೆಲುಗಿನಲ್ಲಿ|ತೆಲುಗಲ್ಲಿ"}
SPEAK = re.compile(r"speak|talk|reply|say|பேசு|பேச|சொல்லு|ஸ்பீக்|டாக்|बोल|बात|ಮಾತ|మాట్లాడ|చెప్ప", re.I)


def script(text):
    """The language whose letters make up most of the text, or None if it's in English letters."""
    n = collections.Counter()
    for c in text or "":
        for lang, (_, _, span, _) in LANGS.items():
            if span and span[0] <= c <= span[1]:
                n[lang] += 1
    return n.most_common(1)[0][0] if n else None


OTHER = re.compile(r"[^\W\d_A-Za-zÀ-ɏ]")


def strange(text, lang):
    """True if any letter belongs neither to this language nor to English."""
    span = LANGS[lang][2]
    return any(not (span and span[0] <= c <= span[1]) for c in OTHER.findall(text))


def is_english(text):
    """A sentence that can only be English. "Illa, thanks" and "ok bye" are not."""
    if script(text):
        return False
    w = re.findall(r"[a-z']+", (text or "").lower())
    core = sum(x in ENGLISH for x in w)
    return core >= 2 and (core + sum(x in BORROWED for x in w)) / len(w) >= 0.6


def asked_for(text):
    """The language someone asks to be spoken to in, if they do."""
    return next((k for k, x in WANTS.items() if SPEAK.search(text or "") and re.search(x, text, re.I)), None)


# Words a sentence doesn't end on. After one of these, the person has only paused.
HANGING = set("i my his her their our the a an and but or so because if is for with to at um uh erm name "
              "मैं मेरा मेरी मेरे मुझे उनका उनकी उनके उसका उसकी उसके इनका इसका नाम और या लेकिन मगर कि क्योंकि अगर मतलब जो वो अरे "
              "நான் என் என்னோட எனக்கு அவர் அவரு அவரோட அவங்க அவங்களோட பேர் பேரு ஆனா அப்புறம் வந்து ஏன்னா ஒரு அந்த "
              "ನಾನು ನನ್ನ ನನಗೆ ಅವರು ಅವರ ಅವನ ಹೆಸರು ಆದ್ರೆ ಮತ್ತೆ ಮತ್ತು ಯಾಕಂದ್ರೆ ಒಂದು ಆ "
              "నేను నా నాకు అతని ఆమె వాళ్ళ అతను పేరు కానీ మరి ఎందుకంటే ఒక ఆయన".split())
# One-letter answers that do mean something.
SHORT = set("ஆ ம் ஓ ஆம் हा हाँ हां ना जी ಹಾ ಹಾಂ ನಾ ಹೂ ఆ ఊ హా ok no".split())


def words(t):
    return re.findall(r"[^\s.,!?।|\"'…-]+", (t or "").lower())


def unfinished(text):
    """True if they've stopped in the middle of a sentence: "his name…" and then, a moment later, "…is Raj"."""
    w = words(text)  # a short piece is often written down with a question mark it didn't have
    return bool(w) and w[-1] in HANGING and not (len(w) > 3 and (text or "").rstrip().endswith("?"))


def scrap(text):
    """True for a stray sound that was written down as a letter. It's never an answer."""
    w = words(text)
    letters = sum(unicodedata.category(c)[0] == "L" for c in "".join(w))
    return not w or (letters <= 1 and not any(c.isdigit() for c in text) and not any(x in SHORT for x in w))


def apart(a, b):
    """True if two hearings of the same words disagree enough for it to matter."""
    a, b = " ".join(words(a)), " ".join(words(b))
    return bool(a and b) and difflib.SequenceMatcher(None, a, b).ratio() < 0.75


def choose(own, auto, home, now=None, sure=None):
    """Two transcripts of the same words: one expecting the person's language, one listening for any.

    The first is trusted. Languages change only on clear proof, because the second hears "illa, thanks" as English.
    Returns the words and the language to answer in."""
    own, auto, now = own or "", auto or "", now or home
    want, heard, w = asked_for(auto) or asked_for(own), script(auto), re.findall(r"[a-z']+", auto.lower())
    if want:
        return own or auto, want
    if heard == home:
        return own or auto, home
    if heard:
        return (auto, heard) if len(auto.split()) >= 3 and (sure is None or sure >= 0.8) else (own or auto, now)
    if is_english(auto):
        return auto, "en-IN"
    if home != "hi-IN" and len(w) >= 3 and sum(x in HINDI for x in w) / len(w) >= 0.4:
        return auto, "hi-IN"
    if now == "en-IN" and any(x in ENGLISH for x in w):
        return auto, now  # already talking in English
    if home != "en-IN" and len(w) >= 2 and not all(x in BORROWED or x in ENGLISH for x in w):
        return own or auto, home  # their own language, spelt in English letters
    return ((own or auto) if now == home else (auto or own)), now


# ---------- hearing ----------

class Ears:
    """Two live transcripts side by side. Tells its owner when someone starts talking, what it hears so far, and the finished sentence."""

    def __init__(self, lang, now, names, words, on_start, on_partial, on_final):
        self.now, self.terms, self.sure = now, (list(words) + TERMS + list(names))[:50], None
        self.lang, self.on_start, self.on_partial, self.on_final = lang, on_start, on_partial, on_final
        self.lock, self.socks, self.got, self.timer, self.closed, self.retries = threading.Lock(), {}, {}, None, False, 0
        self.kept, self.strayed = 0, None  # sentences so far in the call's language, and the other one heard just now
        for k in ("own", "auto"):
            threading.Thread(target=self._open, args=(k,), daemon=True).start()

    def _open(self, k):
        q = urlencode({"language_code": self.lang if k == "own" else "auto", "model": "saaras:v4", "stream_type": "fast", "mode": "transcribe", "sample_rate": 16000,
                       "silence_duration_ms": 420, "min_speech_duration_ms": 160, "threshold": 0.4, "keyterms": json.dumps(self.terms)})
        try:
            s = connect("wss://api.sarvam.ai/speech-to-text-realtime/ws?" + q, additional_headers=_head(), open_timeout=6)
        except Exception as e:
            print("ears", type(e).__name__, flush=True)
            return
        with self.lock:
            if self.closed:
                return s.close()
            self.socks[k] = s
        try:
            for raw in s:
                d = json.loads(raw)
                e = d.get("event")
                if e == "vad.speech_start" and k == "own":
                    self.on_start()
                elif e == "transcript.partial" and d.get("text"):
                    self.on_partial(d["text"], k)
                elif e == "transcript.final":
                    if k == "auto":
                        self.sure = d.get("language_confidence")
                    self._final(k, (d.get("text") or "").strip())
                elif e == "error":
                    print("ears", d.get("code"), str(d.get("message"))[:120], flush=True)
        except Exception:
            pass
        with self.lock:
            gone = self.socks.get(k) is s
            if gone:
                del self.socks[k]
            again = gone and not self.closed and self.retries < 4
            self.retries += again
        if again:
            self._open(k)

    def _final(self, k, text):
        with self.lock:
            if k in self.got:
                self.got[k] = (self.got[k] + " " + text).strip()
            else:
                self.got[k] = text
            if len(self.got) < len(self.socks):
                if not self.timer:
                    self.timer = threading.Timer(0.3, self._settle)
                    self.timer.daemon = True
                    self.timer.start()
                return
        self._settle()

    def _settle(self):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            got, self.got = self.got, {}
        if not any(got.values()):
            return
        self.on_final(*self.pick(got.get("own") or "", got.get("auto") or ""))

    def pick(self, own, auto):
        """The words, the language to answer in, and the other hearing if the two disagree.

        Once a call has settled in a language, one sentence in another doesn't move it: that's often someone else in the room. Two in a row do, and so does asking."""
        now = self.now()
        text, lang = choose(own, auto, self.lang, now, self.sure)
        if lang != now and self.kept >= 2 and self.strayed != lang and not (asked_for(auto) or asked_for(own)):
            self.strayed = lang
            return (own if now == self.lang else "") or text, now, auto if apart(own, auto) else None
        self.kept, self.strayed = (self.kept + 1 if lang == now else 1), None
        other = auto if text == own else own
        return text, lang, other if apart(text, other) and not scrap(other) else None

    def feed(self, pcm):
        for s in list(self.socks.values()):
            try:
                s.send(pcm)
            except Exception:
                pass

    def close(self):
        with self.lock:
            self.closed, socks = True, list(self.socks.values())
        for s in socks:
            threading.Thread(target=s.close, daemon=True).start()


# ---------- speaking ----------

RUPEES = {"hi-IN": "रुपये", "ta-IN": "ரூபாய்", "kn-IN": "ರೂಪಾಯಿ", "te-IN": "రూపాయలు"}


# How each language says a time of day: the part of the day by the hour it starts, the word for o'clock, and what joins two times.
DAY = {"hi-IN": ("सुबह", "दोपहर", "शाम", "रात", "बजे", " से ", " तक"), "kn-IN": ("ಬೆಳಿಗ್ಗೆ", "ಮಧ್ಯಾಹ್ನ", "ಸಂಜೆ", "ರಾತ್ರಿ", "ಗಂಟೆ", "ಯಿಂದ ", "ವರೆಗೆ"), "te-IN": ("ఉదయం", "మధ్యాహ్నం", "సాయంత్రం", "రాత్రి", "గంటల", " నుంచి ", " వరకు")}


def _part(h):
    return "காலை" if 4 <= h < 12 else "மதியம்" if 12 <= h < 16 else "சாயங்காலம்" if 16 <= h < 19 else "ராத்திரி"


def _clock(m):
    h = int(m[1]) % 12 + (12 if m[3].lower().startswith("p") else 0)
    return f"{_part(h)} {m[1]}{m[2] or ''} மணி"


STATION = re.compile("|".join([k for k in STATIONS] + ["தந்தூரி", "கறி", "பரோட்டா", "பிரியாணி", "தோசை", "மீல்ஸ்", "கவுண்டர்", "சர்வீஸ்", "கிளீனிங்", "shift-க்கு", "ஷிஃப்ட்"]), re.I)


def local(text, lang):
    """Clock times the way people say them. "2 pm to 10 pm" is how a screen talks, not a person."""
    if lang == "ta-IN":
        text = re.sub(r"\s?(அவர்களே|அவர்களுக்கு வணக்கம்)", "", text)
        text = re.sub(r"\s?எப்படி(ங்க| இருக்கீங்க)\s?[?!.]", "", text).replace("hisaab", "கணக்கு").replace("Hisaab", "கணக்கு")
        # "Nobody came" is what it says when it means nobody is missing. About one station it can be true; about everyone it never is.
        if not STATION.search(text):
            text = re.sub(r"யாரும(?:ே|்)?\s?வரல(ை)?(ங்க)?(?![\u0b80-\u0bff])", "எல்லாரும் வராங்க", text)
            text = re.sub(r"(எல்லாரும் வராங்க)([,. ]+(மத்தபடி )?எல்லாரும் வராங்க)+", r"\1", text)
    if lang == "en-IN" or not re.search(r"\d\s?[ap]\.?m", text, re.I):
        return text
    if lang in DAY:
        *parts, oclock, since, till = DAY[lang]

        def at(m):
            h = int(m[1]) % 12 + (12 if m[3].lower().startswith("p") else 0)
            return f"{parts[0 if 4 <= h < 12 else 1 if h < 16 and h >= 12 else 2 if 16 <= h < 19 else 3]} {m[1]}{m[2] or ''} {oclock}"
        one = r"(\d{1,2})(:\d\d)?\s?([ap]\.m\.|[ap]m\b)"
        said = "|".join(parts)
        text = re.sub(rf"(?:{said}|morning|afternoon|evening|night)\s+(?=\d{{1,2}}(?::\d\d)?\s?[ap]\.?m)", "", text, flags=re.I)  # it's about to be said by the time itself
        text = re.sub(one + r"\s*(?:to|-|–)\s*" + one, lambda m: at(m) + since + at([None, m[4], m[5], m[6]]) + till, text, flags=re.I)
        return re.sub(one, at, text, flags=re.I)
    t = r"(\d{1,2})(:\d\d)?\s?([ap]\.m\.|[ap]m\b)"
    text = re.sub(t + r"\s*(?:to|-|–|முதல்)\s*" + r"(?=\d{1,2}(?::\d\d)?\s?[ap]\.?m)", lambda m: _clock(m) + "யில இருந்து ", text, flags=re.I)
    text = re.sub(r"(இருந்து )" + t + r"(?!\s*(?:வரை|மணி))", lambda m: m[1] + _clock([None, m[2], m[3], m[4]]) + " வரைக்கும்", text, flags=re.I)
    text = re.sub(t, _clock, text, flags=re.I)
    text = re.sub(r"(காலையில|காலை|மதியம்|சாயங்காலம்|ராத்திரி|மணி) (காலை|மதியம்|சாயங்காலம்|ராத்திரி|மணி)(?=\s|$)", r"\2", text)
    text = re.sub(r"\b(morning|afternoon|evening|night)[- ]?(?=காலை|மதியம்|சாயங்காலம்|ராத்திரி)", "", text, flags=re.I)
    return re.sub(r"மணி\s?-\s?(?=[\u0b80-\u0bff])", "மணி", text)


def tidy(text, lang="en-IN"):
    """What the voice should read. Numbers stay as digits, which it reads in the right language."""
    text = re.sub(r"₹\s?([\d,]+)", lambda m: m.group(1).replace(",", "") + " " + RUPEES.get(lang, "rupees"), text)
    return re.sub(r"[*_#•`\[\]]|[\U0001F000-\U0001FAFF\u2600-\u27BF]", "", text).strip()


def record(lines, lang):
    """Reads a few lines into one MP3. Returns it with the second at which each line ends, or None if it didn't work.

    Every line is asked for on its own, so its length is known exactly: at a fixed rate, bytes are time."""
    say = [tidy(local(x, lang), lang) for x in lines]
    for _ in range(2):
        out, ends = b"", []
        try:
            with connect("wss://api.sarvam.ai/text-to-speech/ws?model=bulbul:v4-flash&send_completion_event=true", additional_headers=_head(), open_timeout=6, max_size=None) as s:
                s.send(json.dumps({"type": "config", "data": {"language_code": lang, "speaker": LANGS[lang][3], "speech_sample_rate": RATE, "output_audio_codec": "mp3", "output_audio_bitrate": f"{KBPS}k", "pace": 1.0, "min_buffer_size": 30}}))
                for x in say:
                    s.send(json.dumps({"type": "text", "data": {"text": x if re.search(r"[.!?।]$", x) else x + "."}}))
                    s.send('{"type":"flush"}')
                while len(ends) < len(say):
                    d = json.loads(s.recv(timeout=15))
                    if d["type"] == "audio":
                        out += base64.b64decode(d["data"]["audio"])
                    elif d["type"] == "error":
                        print("record", str(d.get("data"))[:160], flush=True)
                        break
                    elif d["type"] == "event":
                        ends.append(round(len(out) / (KBPS * 125), 2))
        except Exception as e:
            print("record", type(e).__name__, flush=True)
        if len(ends) == len(say) and all(b > a for a, b in zip([0, *ends], ends)):
            return out, ends
    return None, None


class Mouth:
    """A voice connection that stays open, with a second one waiting so an interruption never causes a gap."""

    def __init__(self, on_audio, on_idle):
        self.on_audio, self.on_idle = on_audio, on_idle
        self.lock, self.cur, self.spare, self.closed = threading.Lock(), None, None, False
        threading.Thread(target=self._warm, daemon=True).start()
        threading.Thread(target=self._keep, daemon=True).start()

    def _new(self):
        s = connect("wss://api.sarvam.ai/text-to-speech/ws?model=bulbul:v4-flash&send_completion_event=true", additional_headers=_head(), open_timeout=6, max_size=None)
        m = {"s": s, "lang": None, "turns": collections.deque()}
        threading.Thread(target=self._read, args=(m,), daemon=True).start()
        return m

    def _warm(self):
        try:
            m = self._new()
        except Exception as e:
            return print("mouth", type(e).__name__, flush=True)
        with self.lock:
            if self.closed or self.spare:
                return m["s"].close()
            self.spare = m

    def _keep(self):
        while not self.closed:
            time.sleep(20)
            for m in (self.cur, self.spare):
                try:
                    m and m["s"].send('{"type":"ping"}')
                except Exception:
                    pass

    def _read(self, m):
        try:
            for raw in m["s"]:
                d = json.loads(raw)
                if d["type"] == "audio" and m["turns"]:
                    self.on_audio(m["turns"][0], base64.b64decode(d["data"]["audio"]))
                elif d["type"] in ("event", "error"):
                    if d["type"] == "error":
                        print("mouth", str(d.get("data"))[:160], flush=True)
                    if m["turns"]:
                        t = m["turns"].popleft()
                        if not m["turns"]:
                            self.on_idle(t)
        except Exception:
            pass
        with self.lock:
            m["dead"] = True
            if self.cur is m:
                self.cur = None
            if self.spare is m:
                self.spare = None
        if m["turns"] and not m.get("dropped"):
            self.on_idle(m["turns"][-1])

    def say(self, turn, text, lang):
        lang = script(text) or (lang if lang in LANGS else "en-IN")  # one voice for the whole call, also for a short "okay"
        text = tidy(text, lang)
        if not re.search(r"\w", text):
            return False
        for _ in range(2):
            with self.lock:
                if not self.cur:
                    self.cur, self.spare = self.spare, None
                m = self.cur
            try:
                if not m:
                    m = self._new()
                    with self.lock:
                        self.cur = m
                if m["lang"] != lang:
                    m["s"].send(json.dumps({"type": "config", "data": {"language_code": lang, "speaker": LANGS[lang][3], "speech_sample_rate": RATE, "output_audio_codec": "linear16", "pace": 1.08, "min_buffer_size": 30}}))
                    m["lang"] = lang
                m["turns"].append(turn)
                m["s"].send(json.dumps({"type": "text", "data": {"text": text}}))
                m["s"].send('{"type":"flush"}')
                return True
            except Exception as e:
                print("mouth", type(e).__name__, flush=True)
                with self.lock:
                    self.cur = None
        return False

    def busy(self):
        m = self.cur
        return bool(m and m["turns"])

    def drop(self):
        """Stop talking now. There's no way to cancel a sentence, so the connection is swapped for the spare."""
        with self.lock:
            m, self.cur = self.cur, None
            if m:
                m["dropped"] = True
                m["turns"].clear()
        if m:
            threading.Thread(target=m["s"].close, daemon=True).start()
            if not self.spare:
                threading.Thread(target=self._warm, daemon=True).start()

    def close(self):
        with self.lock:
            self.closed, ms = True, [x for x in (self.cur, self.spare) if x]
        for m in ms:
            m["dropped"] = True
            threading.Thread(target=m["s"].close, daemon=True).start()

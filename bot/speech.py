"""Sarvam, live. Speech comes in and goes out over open connections, so nobody waits for a recording to upload.

The key stays on the server and is never logged or sent to a browser."""
import base64
import collections
import json
import os
import re
import threading
import time
from urllib.parse import urlencode

import requests
from websockets.sync.client import connect

from .config import LANGS, PEOPLE, STATIONS

HTTP = requests.Session()
HTTP.mount("https://", requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=32))
TERMS = ([p[1] for p in PEOPLE if p[2] != "owner"] + [s[0].lower() for s in STATIONS.values()] + ["shift", "leave", "extra", "advance", "hisaab", "chhutti", "rupees"])[:50]
RATE = 24000  # samples a second of the voice going out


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


def translate(text, lang):
    """Any supported language into English, for the manager's view of a call."""
    if not ready() or lang == "en-IN" or not text:
        return None
    try:
        r = HTTP.post("https://api.sarvam.ai/translate", headers=_head(), timeout=(4, 10),
                      json={"input": text[:900], "source_language_code": lang, "target_language_code": "en-IN", "model": "mayura:v1", "mode": "modern-colloquial"})
        return r.json().get("translated_text") if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        return None


def english(text, about="Speaker: a restaurant worker. Listener: the manager."):
    """Someone's words in plain English."""
    if not script(text):
        return text
    q = [{"role": "system", "content": f"You translate into natural, everyday English, line by line from a phone call about work shifts. {about} Keep every fact, name, amount and question, and add nothing. Your whole reply is the English line."}, {"role": "user", "content": text}]
    try:
        t = "".join(v for k, v in stream_chat(q, None, max_tokens=160, temperature=0) if k == "text").strip().strip('"')
    except SpeechError:
        t = ""
    return t or translate(text, script(text)) or text


# ---------- which language ----------

ENGLISH = set("i you we he she it they is are am was be do does did have has can can't could will won't would should not no yes yeah yep okay ok sure the a an my your me to for from in on at of and but or if so what when where who why how much many tomorrow today day off come coming work working shift pay money please thanks thank hello hi hey sorry get give need want that this there then because leave late early call back tell ask know think just more than really not".split())


def script(text):
    """The language whose letters make up most of the text, or None if it's in English letters."""
    n = collections.Counter()
    for c in text or "":
        for lang, (_, _, span, _) in LANGS.items():
            if span and span[0] <= c <= span[1]:
                n[lang] += 1
    return n.most_common(1)[0][0] if n else None


def is_english(text):
    w = re.findall(r"[a-z']+", (text or "").lower())
    return bool(w) and sum(x in ENGLISH for x in w) / len(w) >= 0.4


def choose(own, auto, expected):
    """Two transcripts of the same words: one expecting this language, one listening for any. Pick the one that heard right."""
    if not own or not auto:
        t = own or auto or ""
        return t, script(t) or ("en-IN" if is_english(t) else expected)
    heard = script(auto)
    if heard and heard != expected:
        return auto, heard
    if expected != "en-IN" and not heard and is_english(auto):
        return auto, "en-IN"
    return own, script(own) or ("en-IN" if expected == "en-IN" or is_english(own) else expected)


# ---------- hearing ----------

class Ears:
    """Two live transcripts side by side. Tells its owner when someone starts talking, what it hears so far, and the finished sentence."""

    def __init__(self, lang, on_start, on_partial, on_final):
        self.lang, self.on_start, self.on_partial, self.on_final = lang, on_start, on_partial, on_final
        self.lock, self.socks, self.got, self.timer, self.closed, self.retries = threading.Lock(), {}, {}, None, False, 0
        for k in ("own", "auto"):
            threading.Thread(target=self._open, args=(k,), daemon=True).start()

    def _open(self, k):
        q = urlencode({"language_code": self.lang if k == "own" else "auto", "model": "saaras:v4", "stream_type": "fast", "mode": "transcribe", "sample_rate": 16000,
                       "silence_duration_ms": 420, "min_speech_duration_ms": 160, "threshold": 0.4, "keyterms": json.dumps(TERMS)})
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
        text, lang = choose(got.get("own"), got.get("auto"), self.lang)
        self.on_final(text, lang)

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

RUPEES = {"hi-IN": "रुपये", "ta-IN": "ரூபாய்", "kn-IN": "ರೂಪಾಯಿ"}


def tidy(text, lang="en-IN"):
    """What the voice should read. Numbers stay as digits, which it reads in the right language."""
    text = re.sub(r"₹\s?([\d,]+)", lambda m: m.group(1).replace(",", "") + " " + RUPEES.get(lang, "rupees"), text)
    return re.sub(r"[*_#•`\[\]]|[\U0001F000-\U0001FAFF\u2600-\u27BF]", "", text).strip()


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
        lang = script(text) or ("en-IN" if is_english(text) or lang not in LANGS else lang)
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

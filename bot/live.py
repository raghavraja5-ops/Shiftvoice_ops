"""One live call: the browser on one side, Sarvam on the other, the agent in between."""
import json
import queue
import re
import struct
import threading
import time

import simple_websocket

from . import engine, speech
from .agent import Agent

HMM = set("hmm hm mm mhm haan han haa ha ok okay achha accha acha right yes yeah ji sari seri aama aam howdu hau sari हाँ हां हम्म अच्छा जी ठीक ஆமா ஆமாங்க சரி சரிங்க ஓகே ம் ஹ்ம் ಹೌದು ಸರಿ ಹಾ ಹ್ಮ್ అవును సరే ఆ ఊ హా".split())
QUIET, GIVE_UP, LONGEST = 11, 24, 360  # seconds


def words(t):
    return re.findall(r"[^\s.,!?।|\"'…-]+", (t or "").lower())


def split(buf, first):
    """Cut off the part that can be spoken already. The very first piece may be short, so the voice starts sooner."""
    for m in re.finditer(r"[.!?।…]+[\s\"')]+|[.!?।]+$|\n+", buf):
        if m.end() >= 6 and not re.search(r"\d\.$", buf[:m.end()].rstrip()):
            return buf[:m.end()], buf[m.end():]
    if first:
        m = re.search(r"[,;:]\s", buf[14:])
        if m:
            return buf[:14 + m.end()], buf[14 + m.end():]
    return None, buf


class Live:
    def __init__(self, ws, person, call, topic=None):
        self.ws, self.p, self.call = ws, person, call
        self.a = Agent(person, call, topic)
        self.out, self.todo = threading.Lock(), queue.Queue()
        self.turn, self.stop, self.hold = 0, threading.Event(), []
        self.thinking, self.until, self.sent, self.saying = False, 0.0, 0.0, ""
        self.quiet, self.nudged, self.over, self.began = time.time(), False, False, time.time()
        self.t_final, self.waits = None, []
        self.mouth = speech.Mouth(self.audio, self.idle)
        self.ears = speech.Ears(person["lang"], lambda: self.a.lang, self.a.names(), self.a.words(), self.starts, self.partial, self.final)

    # ---------- to the browser ----------

    def send(self, **d):
        with self.out:
            try:
                self.ws.send(json.dumps(d, ensure_ascii=False))
            except Exception:
                self.over = True

    def audio(self, turn, pcm):
        if turn != self.turn or self.stop.is_set():
            return
        now = time.time()
        if self.t_final and not self.sent:
            self.waits.append(round(now - self.t_final, 2))
            self.t_final = None
        n = len(pcm) / 2 / speech.RATE
        self.until, self.sent = max(now, self.until) + n, self.sent + n
        with self.out:
            try:
                self.ws.send(struct.pack("<H", turn & 0xffff) + pcm)
            except Exception:
                self.over = True

    def idle(self, turn):
        """Everything handed to the voice so far has been spoken into the browser."""
        if turn == self.turn and not self.thinking:
            self.close_turn()

    def close_turn(self):
        self.send(t="done", turn=self.turn)
        if self.a.bye:
            self.send(t="bye")
        self.quiet = max(time.time(), self.until)

    def speaking(self):
        return self.mouth.busy() or time.time() < self.until

    # ---------- from the microphone ----------

    def starts(self):
        self.quiet = time.time() + 3
        if self.speaking():
            self.send(t="duck", on=True)

    def echo(self, text):
        """The phone's own speaker heard by its microphone."""
        w, s = words(text), set(words(self.saying))
        return len(w) >= 2 and sum(x in s for x in w) / len(w) >= 0.75

    def partial(self, text, which):
        self.quiet = time.time() + 2
        if which == "own" and not (self.speaking() and self.echo(text)):
            self.send(t="you", text=text, final=False)
        if not (self.speaking() or self.thinking) or self.echo(text):
            return
        w = words(text)
        if self.speaking() and w and all(x in HMM for x in w):
            return  # "hmm" while listening isn't an interruption
        self.interrupt()

    def interrupt(self):
        if self.stop.is_set():
            return
        self.stop.set()
        for r in self.hold:
            try:
                r.close()
            except Exception:
                pass
        self.mouth.drop()
        self.send(t="stop", turn=self.turn)

    def final(self, text, lang):
        busy, left = self.speaking(), self.until - time.time()
        if busy and not self.stop.is_set():
            if self.echo(text) or (left > 1.2 and all(x in HMM for x in words(text))):
                return self.send(t="duck", on=False)
        self.said(text, lang)

    def said(self, text, lang=None, note=None, press=False):
        if self.over or self.a.bye and not text:
            return
        if self.thinking or self.speaking():
            self.interrupt()
        self.quiet, self.nudged = time.time() + 3, False if text else self.nudged
        if text:
            self.send(t="you", text=text, final=True)
        self.todo.put((text, lang or speech.choose(text, text, self.p["lang"], self.a.lang)[1], note, press, time.time()))

    # ---------- the turns ----------

    def work(self):
        while not self.over:
            try:
                text, lang, note, press, at = self.todo.get(timeout=0.5)
            except queue.Empty:
                self.watch()
                continue
            while not self.todo.empty():  # they kept talking: answer all of it together
                t2, l2, n2, p2, _ = self.todo.get()
                text, lang, note, press = " ".join(x for x in (text, t2) if x), l2 or lang, n2 or note, press or p2
            try:
                self.answer(text, lang, note, press, at)
            except Exception as e:
                print("live", type(e).__name__, e, flush=True)
                self.thinking = False
                self.send(t="err", text="That didn't go through. Please say it again.")

    def answer(self, text, lang, note, press, at):
        self.turn += 1
        self.stop, self.hold, self.thinking = threading.Event(), [], True
        self.saying, self.sent, self.until, self.t_final = "", 0.0, 0.0, at
        turn, stop = self.turn, self.stop
        self.send(t="think", turn=turn)
        if text:
            self.a.hears(text, lang)
            self.log("them", text, lang)
            if not press and not note:
                self.a.settle(text)
        if press:
            note = self.a.press() or note
        if note:
            self.a.note(note)
        buf, first, spoke = "", True, False
        try:
            for kind, v in self.a.think(stop, self.hold):
                if kind == "card":
                    self.send(t="card", card=v)
                    continue
                self.saying += v
                buf += v
                self.send(t="bot", turn=turn, text=v)
                while not stop.is_set():
                    piece, rest = split(buf, first)
                    if not piece:
                        break
                    spoke, first, buf = self.mouth.say(turn, piece, self.a.lang) or spoke, False, rest
            if buf.strip() and not stop.is_set():
                spoke = self.mouth.say(turn, buf, self.a.lang) or spoke
        except speech.SpeechError as e:
            if not stop.is_set():
                self.send(t="err", text=f"{e} Please say it again.")
        self.thinking = False
        if stop.is_set():
            return
        if self.saying.strip():
            self.log("bot", self.saying.strip(), self.a.lang)
        if not self.mouth.busy():
            self.close_turn()

    def cut(self, ms):
        """They talked over the agent. Remember only what they actually heard."""
        if self.stop.is_set() and self.saying:
            share = min(1.0, (ms / 1000) / self.sent) if self.sent else 0.0
            heard = self.a.heard(self.saying, share)
            if heard:
                self.log("bot", heard, self.a.lang)
            self.saying = ""

    def log(self, who, text, lang):
        i = engine.line(self.call["id"], who, text, lang)
        if i is not None and lang != "en-IN":
            threading.Thread(target=lambda: engine.line_en(self.call["id"], i, self.plain(who, text, lang)), daemon=True).start()

    def plain(self, who, text, lang):
        """English for the manager, who may not read the language of the call."""
        name = self.p["name"]
        job = "a restaurant worker" if self.p["role"] == "staff" else f"the restaurant's {self.p['role']}"
        who = f"Speaker: someone calling for the restaurant. Listener: {name}, {job}." if who == "bot" else f"Speaker: {name}, {job}. Listener: someone calling for the restaurant."
        return speech.english(text, who) or speech.translate(text, lang)

    def watch(self):
        t = time.time()
        if self.thinking or self.speaking():
            return
        if t - self.began > LONGEST or (self.nudged and t - self.quiet > GIVE_UP - QUIET):
            self.over = True
            self.send(t="bye")
        elif not self.nudged and t - self.quiet > QUIET and not self.a.bye:
            self.nudged = True
            self.said("", note="They've gone quiet and what you called about is done. Say a short goodbye and use hang_up." if self.a.done and self.call["kind"] != "talk" else "They have said nothing for a while. Check they are still there, in a few words that fit where the conversation stopped.")

    def run(self):
        threading.Thread(target=self.work, daemon=True).start()
        self.send(t="ready", call=self.call["id"], kind=self.call["kind"], rate=speech.RATE, readers=engine.readers(self.call))
        self.said("", note=self.a.opening())
        try:
            while not self.over:
                m = self.ws.receive(timeout=1)
                if m is None:
                    continue
                if isinstance(m, (bytes, bytearray)):
                    if len(m) <= 32000:
                        self.ears.feed(bytes(m))
                    continue
                d = json.loads(m)
                k = d.get("t")
                if k == "text":
                    text = " ".join(str(d.get("text") or "").split())[:400]
                    if text:
                        self.said(text)
                elif k == "yes":
                    self.said("", press=True)
                elif k == "cut":
                    self.cut(float(d.get("ms") or 0))
                elif k == "bye":
                    break
        except (simple_websocket.ConnectionClosed, ValueError, TypeError):
            pass
        finally:
            self.over = True
            self.stop.set()
            self.ears.close()
            self.mouth.close()
            self.a.left()
            engine.end(self.call["id"])
            if self.waits:
                print("live call", self.call["kind"], "waits", self.waits, flush=True)

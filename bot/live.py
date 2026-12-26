"""One live call: the browser on one side, Sarvam on the other, the agent in between."""
import json
import os
import queue
import re
import struct
import sys
import threading
import time

import simple_websocket

from . import engine, speech

_SHIFT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "shiftvoice")
if _SHIFT not in sys.path:
    sys.path.append(_SHIFT)
import voice_ack  # noqa: E402
from .agent import Agent
from .speech import words

HMM = set("hmm hm mm mhm haan han haa ha ok okay achha accha acha right yes yeah ji sari seri aama aam howdu hau sari हाँ हां हम्म अच्छा जी ठीक ஆமா ஆமாங்க சரி சரிங்க ஓகே ம் ஹ்ம் ಹೌದು ಸರಿ ಹಾ ಹ್ಮ್ అవును సరే ఆ ఊ హా".split())
QUIET, GIVE_UP, LONGEST = 11, 24, 275 if os.environ.get("VERCEL") else 360  # seconds. Vercel closes a connection at 300
PAUSE, TALKING = 1.1, 4  # how long to wait for the rest of a sentence: after a pause, and once they've started again
SLOW = 2.0  # seconds without an answer before the cached "one moment" is played. Most answers start in about one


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
        self.air = threading.RLock()  # one voice at a time: the waiting cue never lands in the middle of a reply
        self.turn, self.stop, self.hold = 0, threading.Event(), []
        self.thinking, self.until, self.sent, self.saying = False, 0.0, 0.0, ""
        self.quiet, self.nudged, self.over, self.began = time.time(), False, False, time.time()
        self.t_final, self.waits = None, []
        self.half, self.rest, self.gate = None, None, threading.Lock()  # a sentence they've paused in, and the clock on it
        self.due = ""  # what it's saying now. It goes on record once it's known how much was heard
        self.spoken, self.left, self.voice = "", 0.0, 0.0  # its last words, how much of them was still to play when it was stopped, and when they last began talking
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
        with self.air:
            self._audio(turn, pcm)

    def _audio(self, turn, pcm):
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
        self.quiet, self.voice = time.time() + 3, time.time()
        if self.speaking():
            self.send(t="duck", on=True)
        with self.gate:
            if self.half:
                self.wait(TALKING)

    def echo(self, text):
        """The phone's own speaker heard by its microphone."""
        w, s = words(text), set(words(self.spoken))
        return len(w) >= 2 and sum(x in s for x in w) / len(w) >= 0.75

    def partial(self, text, which):
        self.quiet = time.time() + 2
        with self.gate:
            if self.half:
                self.wait(TALKING)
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
        self.left = max(0.0, self.until - time.time())
        for r in self.hold:
            try:
                r.close()
            except Exception:
                pass
        self.mouth.drop()
        self.send(t="stop", turn=self.turn)

    def final(self, text, lang, other=None):
        busy, left = self.speaking(), self.until - time.time()
        if not busy and self.voice < self.until + 0.2 and not self.stop.is_set() and self.echo(text):
            return self.send(t="you", text="", final=False)  # the end of its own sentence, picked up by the microphone
        if busy and not self.stop.is_set():
            if self.echo(text) or speech.scrap(text) or (left > 1.2 and all(x in HMM for x in words(text))):
                return self.send(t="duck", on=False)
        with self.gate:
            if self.half:
                t, _, o = self.half
                text, other = f"{t} {text}".strip(), f"{o or t} {other or text}" if o or other else None
                self.half = None
                self.rest.cancel()
            elif speech.scrap(text):
                self.send(t="you", text="", final=False)
                if not self.a.waiting():
                    return  # a sound in the room, and nothing had been asked
                return self.said("", note="You heard only a stray sound, not an answer. Ask them to say it again, in a few words, and take nothing from it.")
            if speech.unfinished(text):
                self.half = (text, lang, other)
                self.send(t="you", text=text, final=False)
                return self.wait(PAUSE)
        self.said(text, lang, other=other)

    def wait(self, seconds):
        if self.rest:
            self.rest.cancel()
        self.quiet = time.time() + seconds
        self.rest = threading.Timer(seconds, self.enough)
        self.rest.daemon = True
        self.rest.start()

    def enough(self):
        """They stopped there after all, so answer what there is."""
        with self.gate:
            h, self.half = self.half, None
        if h:
            self.said(h[0], h[1], other=h[2])

    def said(self, text, lang=None, note=None, press=False, other=None):
        if self.over or self.a.bye and not text:
            return
        if self.thinking or self.speaking():
            self.interrupt()
        self.quiet, self.nudged = time.time() + 3, False if text else self.nudged
        if text:
            self.send(t="you", text=text, final=True)
        self.todo.put((text, lang or speech.choose(text, text, self.p["lang"], self.a.lang)[1], note, press, time.time(), other))

    # ---------- the turns ----------

    def work(self):
        while not self.over:
            try:
                text, lang, note, press, at, other = self.todo.get(timeout=0.5)
            except queue.Empty:
                self.watch()
                continue
            while not self.todo.empty():  # they kept talking: answer all of it together
                t2, l2, n2, p2, _, o2 = self.todo.get()
                other = f"{other or text} {o2 or t2}".strip() if other or o2 else None
                text, lang, note, press = " ".join(x for x in (text, t2) if x), l2 or lang, n2 or note, press or p2
            try:
                self.answer(text, lang, note, press, at, other)
            except Exception as e:
                print("live", type(e).__name__, e, flush=True)
                self.thinking = False
                self.send(t="err", text="That didn't go through. Please say it again.")

    def acknowledge(self, turn, lang, at):
        """Play the cached language-matched cue, only if this reply still hasn't started. This does not call Bulbul."""
        with self.air:
            if turn != self.turn or self.stop.is_set() or self.sent or not self.thinking:
                return
            cue = voice_ack.clip(lang or self.a.lang or self.p["lang"])
            self.send(t="ack", turn=turn, text=cue["text"], language=cue["language"], cached=True)
            self.audio(turn, cue["pcm"])
        if at:
            voice_ack.note_ttfa(max(0, int((time.time() - at) * 1000)))

    def answer(self, text, lang, note, press, at, other=None):
        self.settled()
        self.turn += 1
        self.stop, self.hold, self.thinking = threading.Event(), [], True
        self.saying, self.sent, self.until, self.t_final = "", 0.0, 0.0, at
        turn, stop = self.turn, self.stop
        self.send(t="think", turn=turn)
        if text:  # they said something and are waiting. The opening hello never starts with "one moment"
            cue = threading.Timer(SLOW, self.acknowledge, (turn, lang, at))
            cue.daemon = True
            cue.start()
        if text:
            self.a.hears(text, lang, other)
            self.log("them", text, lang)
            if not press and not note and not self.a.settle(text):
                self.a.closing(text)
        if press:
            if self.a.staged:
                engine.line(self.call["id"], "them", "Pressed Yes on the screen")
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
                self.spoken = self.saying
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
        self.due = self.saying.strip()
        self.a.replied()
        if not self.mouth.busy():
            self.close_turn()

    def cut(self, ms):
        """They talked over the agent. Remember only what they actually heard."""
        if self.stop.is_set() and self.saying:
            share = min(1.0, (ms / 1000) / self.sent) if self.sent else 0.0
            heard = self.a.heard(self.saying, share)
            if heard:
                self.log("bot", heard, self.a.lang)
            self.saying = self.due = ""

    def settled(self):
        """Puts the last reply on record: all of it, or if they cut in and the phone hasn't said how much was heard, the part that was played."""
        if self.stop.is_set() and self.saying and not (self.due and self.left < 0.3):
            self.cut(1000 * max(0.0, self.sent - self.left))
        elif self.due:
            self.log("bot", self.due, self.a.lang)
        self.due = self.saying = ""

    def log(self, who, text, lang):
        i = engine.line(self.call["id"], who, text, lang)
        if i is not None and lang != "en-IN":
            before = [("Caller: " if x["who"] == "bot" else f"{self.p['name']}: ") + x["text"] for x in engine.lines(self.call["id"])[max(0, i - 3):i]]
            threading.Thread(target=lambda: engine.line_en(self.call["id"], i, self.plain(who, text, lang, before)), daemon=True).start()

    def plain(self, who, text, lang, before=()):
        """English for the manager, who may not read the language of the call."""
        name = self.p["name"]
        job = "a restaurant worker" if self.p["role"] == "staff" else f"the restaurant's {self.p['role']}"
        place, by = self.a.place.name, self.a.by and self.a.by["name"]
        caller = f"someone calling from the restaurant {place}" + (f" on behalf of {by}. The speaker is not {by} and never says they are: 'speaking on behalf of' stays that way" if by else "")
        if who == "bot" and (hello := self.a.greeted) and text.startswith(hello[0]):  # the opening line is always the same, so its English is too
            rest = text[len(hello[0]):].strip()
            return hello[1] + (" " + (speech.english(rest, f"Speaker: {caller}. Listener: {name}, {job}.", before) or speech.translate(rest, lang) or "") if rest else "")
        who = f"Speaker: {caller}. Listener: {name}, {job}." if who == "bot" else f"Speaker: {name}, {job}. Listener: someone calling from the restaurant {place}."
        return speech.english(text, who, before) or speech.translate(text, lang)

    def watch(self):
        t = time.time()
        if self.thinking or self.speaking():
            return
        self.settled()
        if self.half:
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
            if not self.stop.is_set():
                self.left = max(0.0, self.until - time.time())
            self.stop.set()
            self.settled()
            self.ears.close()
            self.mouth.close()
            self.a.left()
            engine.end(self.call["id"])
            if self.waits:
                print("live call", self.call["kind"], "waits", self.waits, flush=True)

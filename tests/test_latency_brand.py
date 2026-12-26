"""Cached live-voice acknowledgement, sentence streaming helpers, and unified brand metadata."""
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-latency-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ["SHIFTVOICE_PASSCODE"] = "test-ops-passcode"
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)

import policy  # noqa: E402
import state  # noqa: E402
import voice_ack  # noqa: E402
from app import app  # noqa: E402
from bot import live  # noqa: E402

AUTH = {"X-ShiftVoice-Passcode": "test-ops-passcode"}


class LatencyBrandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()

    def test_ack_clips_are_cached_and_language_matched(self):
        started = time.perf_counter()
        with patch("voice_ack.wave.open", side_effect=AssertionError("ack must come from memory")):
            english = voice_ack.clip("en-IN")
            tamil = voice_ack.clip("ta-IN")
            hindi = voice_ack.clip("hi-IN")
            telugu = voice_ack.clip("te-IN")
            kannada = voice_ack.clip("kn-IN")
        elapsed_ms = (time.perf_counter() - started) * 1000
        self.assertLess(elapsed_ms, 500)
        self.assertEqual(english["text"], "One moment.")
        self.assertEqual(tamil["text"], "ஒரு நிமிஷம்.")
        self.assertEqual(hindi["text"], "एक पल।")
        self.assertEqual(telugu["text"], "ఒక్క క్షణం.")
        self.assertEqual(kannada["text"], "ಒಂದು ಕ್ಷಣ.")
        self.assertTrue(english["pcm"])
        self.assertTrue(english["cached"])
        self.assertFalse(english["live_tts"])
        self.assertIs(voice_ack.clip("ta-IN"), tamil)

    def call(self, wait):
        """One live turn with a reply that takes this long to start. Returns what was sent to the phone, in order."""
        import threading
        sent, x = [], live.Live.__new__(live.Live)
        x.air, x.stop, x.turn, x.sent, x.until, x.t_final, x.thinking, x.over = threading.RLock(), threading.Event(), 0, 0.0, 0.0, None, False, False
        x.out, x.hold, x.saying, x.due, x.spoken, x.left, x.p, x.call = threading.Lock(), [], "", "", "", 0.0, {"lang": "ta-IN"}, {"id": "c"}
        x.waits, x.quiet = [], 0.0
        x.ws = type("W", (), {"send": lambda _, d: sent.append("audio" if isinstance(d, bytes) else __import__("json").loads(d)["t"])})()
        x.log = lambda *a: None

        def think(*_):
            time.sleep(wait)
            yield "say", "Okay."

        x.a = type("A", (), {"lang": "ta-IN", "staged": None, "bye": False, "hears": lambda *a: None, "settle": lambda *a: True, "note": lambda *a: None, "think": think, "replied": lambda *a: None})()
        x.mouth = type("M", (), {"say": lambda _, turn, piece, lang: x.audio(turn, b"\0\0" * 2400) or True, "busy": lambda _: False})()
        return x, sent

    def test_the_waiting_cue_plays_only_when_a_reply_is_slow(self):
        with patch.object(live, "SLOW", 0.1):
            for wait, text, cues in ((0.0, "Okay", 0), (0.35, "Okay", 1), (0.35, "", 0)):
                x, sent = self.call(wait)
                x.answer(text, "ta-IN", None if text else "Say hello.", False, time.time())
                time.sleep(0.2)
                self.assertEqual(sent.count("ack"), cues, (wait, text))
                self.assertEqual(sent.count("audio"), 1 + cues)

    def test_sentence_split_releases_the_first_spoken_piece(self):
        piece, rest = live.split("One moment. The shift is covered.", True)
        self.assertEqual(piece.strip(), "One moment.")
        self.assertEqual(rest.strip(), "The shift is covered.")
        sentences = policy.split_sentences("Table is held. Koramangala can take the party.")
        self.assertEqual(sentences[0], "Table is held.")

    def test_loop2_ack_is_cached_and_sets_ttfa(self):
        with patch.object(policy.sarvam, "tts", side_effect=AssertionError("live TTS must stay mocked")):
            events = list(policy.iter_turn(transcript=policy.DEMO_TURNS[0], source="text"))
        ack = next(event for event in events if event["event"] == "ack")
        self.assertTrue(ack["cached"])
        self.assertFalse(ack["live_tts"])
        self.assertTrue(ack["audio_base64"])
        self.assertIsNotNone(ack["ttfa_ms"])
        self.assertLess(ack["ttfa_ms"], 500)
        self.assertEqual(events[-1]["ttfa_ms"], ack["ttfa_ms"])

    def test_health_names_the_shared_platform_and_sample_outlets(self):
        health = self.client.get("/api/health").get_json()
        self.assertEqual(health["brand"], "ShiftVoice OS")
        self.assertEqual(health["platform"], "ShiftVoice OS")
        self.assertEqual(health["sample_outlets"], ["Erode Mess", "Delhi Dhaba", "Spice Courtyard"])
        self.assertEqual(health["routes"]["/"], "/shift-cover")
        self.assertIn("/console", health["routes"])
        self.assertTrue(health["ack_cached"])
        self.assertIn("ttfa_ms", self.client.get("/api/state").get_json()["metrics"])
        home = self.client.get("/")
        self.assertEqual(home.status_code, 302)
        console = self.client.get("/console").get_data(as_text=True)
        self.assertIn("Erode Mess", console)
        self.assertIn("Delhi Dhaba", console)
        self.assertIn("Spice Courtyard", console)

    def test_paid_live_routes_stay_unauthorized(self):
        self.assertEqual(self.client.get("/api/live").status_code, 401)
        self.assertEqual(self.client.post("/api/loop2/stream", json={"transcript": "table for 2"}).status_code, 401)
        self.assertEqual(self.client.post("/api/loop2", json={"transcript": "table for 2"}).status_code, 401)
        unlocked = self.client.post("/api/loop2/stream", json={"transcript": policy.DEMO_TURNS[0]}, headers=AUTH)
        self.assertEqual(unlocked.status_code, 200)


if __name__ == "__main__":
    unittest.main()

"""Hackathon upgrade checks: streaming TTFA, mid-note undo, Loop 3 script, judge mode."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-upgrade-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ["SHIFTVOICE_PASSCODE"] = "test-ops-passcode"
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)

import corrections  # noqa: E402
import normalize  # noqa: E402
import policy  # noqa: E402
import state  # noqa: E402
from app import app  # noqa: E402


class UpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()
        cls.auth = {"X-ShiftVoice-Passcode": "test-ops-passcode"}

    def setUp(self):
        state.reset_state()

    def test_normalize_domain_terms(self):
        text = normalize.normalize_transcript("indira nagar roof top, 6 top free, mutton biriyani 86, kor r 4, paneer 3 kilo")
        self.assertIn("Indiranagar", text)
        self.assertIn("rooftop", text)
        self.assertIn("6-top", text)
        self.assertIn("Mutton Biryani", text)
        self.assertIn("KOR-R4", text)
        self.assertIn("kg", text)

    def test_mid_note_undo_replace_zero_duplicates(self):
        before = next(item for item in state.rows("SELECT * FROM menu_stock WHERE item_id='PT'"))
        response = self.client.post("/api/loop1/midnote", json={"transcript": corrections.MID_NOTE_DEMO, "source": "text"}, headers=self.auth)
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        mb = next(item for item in body["state"]["menu_stock"] if item["item_id"] == "MB")
        paneer = next(item for item in body["state"]["menu_stock"] if item["item_id"] == "PT")
        self.assertEqual(mb["status"], "86")
        self.assertEqual(paneer["physical_count"], before["physical_count"])
        self.assertEqual(paneer["status"], before["status"])
        self.assertEqual(body["correction"]["duplicates"], 0)
        self.assertGreaterEqual(body["correction"]["superseded"].__len__(), 1)
        self.assertEqual(body["correction"]["badge"], "1 action committed · 1 superseded · 0 duplicates")
        stock_updates = [item for item in body["applied"] if item.get("kind") == "stock_count"]
        self.assertEqual(len(stock_updates), len({item["item_id"] for item in stock_updates}))
        feed = " ".join(event["text"] + " " + (event.get("badge") or "") for event in body["state"]["causality"])
        self.assertIn("superseded", feed.lower())
        self.assertIn("SUPERSEDED → REPLACED", feed)

    def test_loop2_time_correction_replaces_slot(self):
        result = policy.run_turn(transcript=corrections.TIME_CORRECTION_DEMO, source="text")
        self.assertEqual(result["decision"]["parsed"]["slot"], "20:30")
        self.assertNotEqual(result["decision"]["slot"], "20:00")

    def test_streaming_ttfa_before_full_turn(self):
        events = list(policy.iter_turn(transcript=policy.DEMO_TURNS[0], source="text"))
        kinds = [event["event"] for event in events]
        self.assertIn("audio", kinds)
        self.assertEqual(kinds[-1], "done")
        self.assertLess(kinds.index("audio"), kinds.index("done"))
        done = events[-1]
        self.assertIsNotNone(done["ttfa_ms"])
        self.assertLess(done["ttfa_ms"], 1400)
        first = next(event for event in events if event["event"] == "audio")
        words = [part for part in first["text"].split() if part]
        self.assertGreaterEqual(len(words), 5)
        self.assertLessEqual(len(words), 7)
        self.assertIn(first["text"][-1], ".!?")
        self.assertIn("KOR-R4", done["reply_text"])
        self.assertLessEqual(done["ttfa_ms"], done["timing"]["total_ms"])
        self.assertTrue(done["audio_chunks"])
        self.assertEqual(done["state"]["metrics"]["guardrail_violations"], 0)

    def test_barge_in_cancels_session(self):
        policy.cancel_playback("L2-cancel")
        self.assertTrue(policy._cancelled("L2-cancel"))
        logged = self.client.post("/api/loop2/barge-in", json={"session_id": "L2-cancel", "latency_ms": 9}, headers=self.auth)
        self.assertEqual(logged.status_code, 200)
        self.assertTrue(logged.get_json()["event"]["cancelled_audio"])

    def test_loop3_keeps_english_question_readable(self):
        response = self.client.post("/api/loop3", json={"question": "How's tonight looking?", "source": "text"}, headers=self.auth)
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["language"], "en-IN")
        self.assertNotIn("ஹௌஸ்", body["brief_text"])
        self.assertNotIn("லுக்கிங்", body["brief_text"])
        self.assertEqual(normalize.clean_brief_script("ஹௌஸ் டுநைட் லுக்கிங்?"), "How's tonight looking?")

    def test_vendor_correction_lands_in_causality_feed(self):
        response = self.client.post("/api/loop1/correct", json={"transcript": "Do nahi, ek damaged hai", "source": "text"}, headers=self.auth)
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertEqual(body["state"]["delivery"]["variance_inr"], 6100)
        feed = " ".join(event["text"] for event in body["state"]["causality"])
        self.assertIn("FreshCrate correction", feed)
        self.assertIn("6,100", feed)

    def test_guided_mode_and_local_telegram_badge(self):
        guided = self.client.post("/api/judge/guided", headers=self.auth)
        self.assertEqual(guided.status_code, 200, guided.get_json())
        body = guided.get_json()
        self.assertEqual(body["telegram"]["status"], "Draft / Local Mode")
        self.assertEqual(body["state"]["metrics"]["rescued_bookings_inr"], 12000)
        self.assertEqual(body["state"]["metrics"]["guardrail_violations"], 0)
        self.assertTrue(body["state"]["causality"])
        chats = self.client.get("/api/telegram/chats").get_json()
        self.assertEqual(chats["delivery"], "Draft / Local Mode")

    def test_stream_endpoint_emits_audio_before_done(self):
        response = self.client.post("/api/loop2/stream", json={"transcript": policy.DEMO_TURNS[0], "source": "text"}, headers=self.auth)
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn("event: audio", text)
        self.assertLess(text.index("event: audio"), text.index("event: done"))


if __name__ == "__main__":
    unittest.main()

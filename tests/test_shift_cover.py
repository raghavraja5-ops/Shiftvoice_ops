"""Shift Cover Auto-Caller, owner limits, passcode gate, and sandbox replay."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-cover-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ["SHIFTVOICE_PASSCODE"] = "test-ops-passcode"
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)

import shift_cover  # noqa: E402
import state  # noqa: E402
from app import app  # noqa: E402

AUTH = {"X-ShiftVoice-Passcode": "test-ops-passcode"}


class ShiftCoverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()

    def setUp(self):
        state.reset_state()
        os.environ.pop("SARVAM_API_KEY", None)

    def test_owner_limits_skip_short_rest_and_block_high_pay(self):
        self.assertFalse(shift_cover.eligible({"rest_hours": 8}))
        self.assertTrue(shift_cover.eligible({"rest_hours": 16}))
        self.assertFalse(shift_cover.pay_allowed(1800))
        self.assertTrue(shift_cover.pay_allowed(1200))
        board = shift_cover.run_cover("Ramesh can't come tomorrow.")
        self.assertEqual(board["covered"], 15)
        self.assertEqual(board["approvals"][0]["name"], "Murugan")
        self.assertEqual(board["approvals"][0]["extra_pay_inr"], 1200)
        self.assertEqual(board["approvals"][0]["status"], "Ready for Payroll")
        self.assertTrue(any(item["name"] == "Kumar" for item in board["skipped"]))
        self.assertTrue(any(call["name"] == "Arun" and call["outcome"] == "blocked" for call in board["calls"]))
        self.assertFalse(board["live"])

    def test_live_endpoints_require_passcode(self):
        self.assertEqual(self.client.post("/api/voice-agent/shift-cover", json={"transcript": "Ramesh can't come tomorrow."}).status_code, 401)
        self.assertEqual(self.client.get("/api/voice-agent/shift-cover").status_code, 401)
        self.assertEqual(self.client.get("/api/voice-agent/payroll.csv").status_code, 401)
        self.assertEqual(self.client.post("/api/voice-agent/shift-cover/approve", json={"name": "Murugan"}).status_code, 401)

    def test_unlocked_cover_updates_schedule_and_exports_csv(self):
        response = self.client.post(
            "/api/voice-agent/shift-cover",
            json={"transcript": "Ramesh can't come tomorrow."},
            headers=AUTH,
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertEqual(body["covered"], 15)
        self.assertEqual(body["approvals"][0]["extra_pay_inr"], 1200)
        csv_response = self.client.get("/api/voice-agent/payroll.csv", headers=AUTH)
        self.assertEqual(csv_response.status_code, 200)
        text = csv_response.get_data(as_text=True)
        self.assertIn("Murugan", text)
        self.assertIn("1200", text)
        self.assertIn("Ready for Payroll", text)
        self.assertIn("extra_pay_inr", text)

    def test_live_mode_calls_sarvam_speech_chat_tts_and_translate(self):
        calls = []

        def fake_translate(text, target, source_language_code="en-IN", model=None):
            calls.append("translate")
            return {"translated_text": "Murugan, cover the shift?", "model": "mayura:v1", "ms": 12}

        def fake_chat(messages, model=None, max_tokens=80, temperature=0.2):
            calls.append("chat")
            return {"content": "Murugan, can you cover tomorrow?", "model": "sarvam-105b-conversations", "ms": 20}

        def fake_tts(text, language_code="ta-IN", speaker=None):
            calls.append("tts")
            return {"audio": b"RIFF", "model": "bulbul:v4-flash", "ms": 30}

        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
            with patch.object(shift_cover.sarvam, "translate", side_effect=fake_translate):
                with patch.object(shift_cover.sarvam, "chat", side_effect=fake_chat):
                    with patch.object(shift_cover.sarvam, "tts", side_effect=fake_tts):
                        board = shift_cover.run_cover("Ramesh can't come tomorrow.")
        self.assertTrue(board["live"])
        self.assertEqual(calls, ["translate", "chat", "tts"])
        speech = board["calls"][-1]["speech"]
        self.assertTrue(speech["live"])
        self.assertIn("mayura:v1", speech["models"])

    def test_sandbox_script_covers_the_shift_without_backend_calls(self):
        script = r"""
const sandbox = require(%s);
const cover = sandbox.shiftCoverScript();
console.log(JSON.stringify({
  before: cover.covered_before,
  after: cover.covered_after,
  pay: cover.approval.extra_pay_inr,
  name: cover.approval.name,
  status: cover.approval.status,
  tamil: cover.turns.some(turn => turn.language === "ta-IN"),
  blocked: cover.turns.some(turn => turn.text.includes("1,800")),
}));
""" % json.dumps(os.path.join(ROOT, "shiftvoice", "static", "sandbox.js"))
        result = json.loads(subprocess.check_output(["node", "-e", script], text=True))
        self.assertEqual(result["before"], 14)
        self.assertEqual(result["after"], 15)
        self.assertEqual(result["pay"], 1200)
        self.assertEqual(result["name"], "Murugan")
        self.assertEqual(result["status"], "Ready for Payroll")
        self.assertTrue(result["tamil"])
        self.assertTrue(result["blocked"])
        home = self.client.get("/")
        self.assertEqual(home.status_code, 302)
        self.assertEqual(home.headers.get("Location"), "/shift-cover")
        page = self.client.get("/console").get_data(as_text=True)
        self.assertIn("Simulate: Ramesh can't come tomorrow", page)
        self.assertIn("Export Payroll CSV", page)


if __name__ == "__main__":
    unittest.main()

"""Judge Mode and admin reset require SHIFTVOICE_PASSCODE. The board stays readable."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-pass-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)
os.environ.pop("SHIFTVOICE_PASSCODE", None)

import state  # noqa: E402
from app import app  # noqa: E402

PASSCODE = "kitchen-ops-pass"
NOTE = "Do nahi, ek damaged hai"
AUTH = {"X-ShiftVoice-Passcode": PASSCODE}


class PasscodeGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()

    def setUp(self):
        self._prev_passcode = os.environ.get("SHIFTVOICE_PASSCODE")
        os.environ.pop("SHIFTVOICE_PASSCODE", None)
        os.environ.pop("SHIFTVOICE_RATE_LOOP", None)
        state.reset_state()
        self.client.post("/api/auth/lock")

    def tearDown(self):
        if self._prev_passcode is None:
            os.environ.pop("SHIFTVOICE_PASSCODE", None)
        else:
            os.environ["SHIFTVOICE_PASSCODE"] = self._prev_passcode
        os.environ.pop("SHIFTVOICE_RATE_LOOP", None)
        os.environ.pop("SHIFTVOICE_RATE_LOOP_GLOBAL", None)
        os.environ.pop("SHIFTVOICE_RATE_LOOP_HOUR", None)
        state.clear_quota()

    def test_board_stays_readable_without_passcode(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        self.assertEqual(self.client.get("/api/state").status_code, 200)
        self.assertEqual(self.client.get("/api/health").get_json()["judge_mode"], "passcode")

    def test_judge_actions_require_passcode(self):
        os.environ["SHIFTVOICE_PASSCODE"] = PASSCODE
        loop1 = self.client.post("/api/loop1", json={
            "transcript": "Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, Mutton Biryani khatam, Paneer 3 kg bacha hai.",
            "source": "text",
        })
        self.assertEqual(loop1.status_code, 401)
        self.assertEqual(self.client.post("/api/loop1/correct", json={"transcript": NOTE, "source": "text"}).status_code, 401)
        self.assertEqual(self.client.post("/api/loop3", json={"question": "How's tonight looking?", "source": "text"}).status_code, 401)
        self.assertEqual(self.client.post("/api/prism-triage", json={"transcript": "Paneer tikka 86"}).status_code, 401)
        self.assertEqual(self.client.post("/api/translate", json={"language": "hi-IN"}).status_code, 401)
        self.assertEqual(self.client.post("/api/scan-slip", json={"sample": True}).status_code, 401)
        self.assertEqual(self.client.post("/api/judge/guided").status_code, 401)
        self.assertEqual(self.client.post("/api/reset").status_code, 401)

        unlocked = self.client.post("/api/loop1", json={
            "transcript": "Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, Mutton Biryani khatam, Paneer 3 kg bacha hai.",
            "source": "text",
        }, headers=AUTH)
        self.assertEqual(unlocked.status_code, 200)
        self.assertEqual(self.client.get("/api/state").get_json()["metrics"]["variance_caught_inr"], 2800)

    def test_admin_reset_requires_passcode(self):
        os.environ["SHIFTVOICE_PASSCODE"] = PASSCODE
        self.assertEqual(self.client.post("/api/reset").status_code, 401)
        wrong = self.client.post("/api/auth/unlock", json={"passcode": "nope"})
        self.assertEqual(wrong.status_code, 401)
        unlocked = self.client.post("/api/auth/unlock", json={"passcode": PASSCODE})
        self.assertEqual(unlocked.status_code, 200)
        import auth
        self.assertTrue(auth.passcode_matches(PASSCODE))
        self.assertFalse(auth.passcode_matches("nope"))
        self.assertGreaterEqual(auth._PASSCODE_ROUNDS, 100000)
        reset = self.client.post("/api/reset", headers={"Sec-Fetch-Site": "same-origin"})
        self.assertEqual(reset.status_code, 200)
        header = self.client.post("/api/reset", headers={"X-ShiftVoice-Passcode": PASSCODE})
        self.assertEqual(header.status_code, 200)
        cookie_loop = self.client.post(
            "/api/loop2/barge-in",
            json={"latency_ms": 4},
            headers={"Sec-Fetch-Site": "same-origin"},
        )
        self.assertEqual(cookie_loop.status_code, 200)

    def test_rate_limit_blocks_judge_flood(self):
        os.environ["SHIFTVOICE_PASSCODE"] = PASSCODE
        os.environ["SHIFTVOICE_RATE_LOOP"] = "2"
        headers = {**AUTH, "X-ShiftVoice-Session": "rate-test"}
        first = self.client.post("/api/loop2/barge-in", json={"latency_ms": 4}, headers=headers)
        second = self.client.post("/api/loop2/barge-in", json={"latency_ms": 4}, headers=headers)
        third = self.client.post("/api/loop2/barge-in", json={"latency_ms": 4}, headers=headers)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(third.status_code, 429)

    def test_global_quota_blocks_distributed_loop_flood(self):
        os.environ["SHIFTVOICE_PASSCODE"] = PASSCODE
        os.environ["SHIFTVOICE_RATE_LOOP_GLOBAL"] = "2"
        os.environ["SHIFTVOICE_RATE_LOOP_HOUR"] = "20"
        first = self.client.post("/api/loop2/barge-in", json={"latency_ms": 4}, headers={**AUTH, "X-ShiftVoice-Session": "quota-a"})
        second = self.client.post("/api/loop2/barge-in", json={"latency_ms": 4}, headers={**AUTH, "X-ShiftVoice-Session": "quota-b"})
        third = self.client.post("/api/loop2/barge-in", json={"latency_ms": 4}, headers={**AUTH, "X-ShiftVoice-Session": "quota-c"})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(third.status_code, 429)


if __name__ == "__main__":
    unittest.main()

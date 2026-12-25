"""Sarvam Prism triage endpoint, parser, and fallback."""
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-prism-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ["SHIFTVOICE_PASSCODE"] = "test-ops-passcode"
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)

import sarvam  # noqa: E402
import state  # noqa: E402
from app import app  # noqa: E402

LIVE_PAYLOAD = {
    "model": "sarvam-prism",
    "answers": {
        "mid_note_undo": {"type": "noul", "noul": 0.91},
        "escalate_telegram": {"type": "noul", "noul": 0.77},
        "urgency": {
            "type": "choice",
            "choice": "rush_hour_priority",
            "confidence": 0.81,
            "probabilities": {
                "routine": 0.12,
                "rush_hour_priority": 0.81,
                "critical_vip_or_allergy": 0.07,
            },
        },
        "service_impact": {
            "type": "score",
            "score": 3.4,
            "confidence": 0.7,
            "probabilities": {"0": 0.05, "1": 0.1, "2": 0.4, "3": 0.3, "4": 0.15},
        },
    },
    "usage": {"input_tokens": 153, "output_tokens": 0},
}


class PrismTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()

    def setUp(self):
        state.reset_state()
        os.environ.pop("SARVAM_API_KEY", None)

    def test_parse_live_schema(self):
        parsed = sarvam.parse_prism_response(LIVE_PAYLOAD, 188)
        self.assertTrue(parsed["live"])
        self.assertEqual(parsed["urgency"], "rush_hour_priority")
        self.assertEqual(parsed["mid_note_undo"], 0.91)
        self.assertEqual(parsed["escalate_telegram"], 0.77)
        self.assertEqual(parsed["usage"]["input_tokens"], 153)
        self.assertEqual(parsed["latency_ms"], 188)
        self.assertEqual(parsed["answers"]["urgency"]["choice"], "rush_hour_priority")

    def test_fallback_when_key_unset(self):
        result = sarvam.prism_triage("Paneer tikka 86")
        self.assertFalse(result["live"])
        self.assertEqual(result["model"], "sarvam-prism")
        locked = self.client.post("/api/prism-triage", json={"transcript": "Paneer tikka 86"})
        self.assertEqual(locked.status_code, 401)
        response = self.client.post(
            "/api/prism-triage",
            json={"transcript": "Paneer tikka 86"},
            headers={"X-ShiftVoice-Passcode": "test-ops-passcode"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertFalse(body["live"])
        health = self.client.get("/api/health").get_json()
        self.assertFalse(health["prism_ready"])
        self.assertEqual(health["models"]["prism"], "sarvam-prism")

    def test_live_call_posts_systemone_without_forbidden_fields(self):
        captured = {}

        def fake_post(path, data, headers, timeout=60):
            captured["path"] = path
            captured["body"] = json.loads(data.decode())
            captured["headers"] = headers
            return 200, json.dumps(LIVE_PAYLOAD).encode(), 142

        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
            with patch.object(sarvam, "_post", side_effect=fake_post):
                result = sarvam.prism_triage({"note": "Table 7 hold for Sharma"})
                response = self.client.post(
                    "/api/prism-triage",
                    json={"transcript": "Table 7 hold for Sharma"},
                    headers={"X-ShiftVoice-Passcode": "test-ops-passcode"},
                )
        self.assertEqual(captured["path"], "/v2/systemone")
        self.assertEqual(captured["body"]["model"], "sarvam-prism")
        self.assertNotIn("temperature", captured["body"])
        self.assertNotIn("max_tokens", captured["body"])
        self.assertNotIn("stream", captured["body"])
        self.assertNotIn("images", captured["body"])
        self.assertIn("mid_note_undo", captured["body"]["questions"])
        self.assertTrue(result["live"])
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body["live"])
        self.assertEqual(body["urgency"], "rush_hour_priority")
        self.assertEqual(body["latency_ms"], 142)


if __name__ == "__main__":
    unittest.main()

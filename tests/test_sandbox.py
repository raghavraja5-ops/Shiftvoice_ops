"""Zero-passcode sandbox stays in the browser. Live POSTs still need the passcode."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-sandbox-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ["SHIFTVOICE_PASSCODE"] = "test-ops-passcode"
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)

import state  # noqa: E402
from app import app  # noqa: E402


class SandboxModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()

    def setUp(self):
        state.reset_state()

    def test_board_and_sandbox_script_are_public(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 302)
        self.assertEqual(home.headers.get("Location"), "/shift-cover")
        page = self.client.get("/console")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("Interactive Sandbox Mode · Zero-Passcode Replay", html)
        self.assertIn("Unlock Live Sarvam Mode", html)
        self.assertIn("Reset Sandbox", html)
        script = self.client.get("/sandbox.js")
        self.assertEqual(script.status_code, 200)
        self.assertIn("ShiftVoiceSandbox", script.get_data(as_text=True))
        self.assertEqual(self.client.get("/api/state").status_code, 200)
        self.assertEqual(self.client.get("/api/health").status_code, 200)

    def test_live_posts_still_require_passcode(self):
        for path, payload in (
            ("/api/loop1", {"transcript": "Paneer 3 kg", "source": "text"}),
            ("/api/loop2", {"transcript": "table for 10", "source": "text"}),
            ("/api/prism-triage", {"transcript": "Paneer 3 kg"}),
            ("/api/translate", {"language": "ta-IN"}),
            ("/api/scan-slip", {"sample": True}),
            ("/api/judge/guided", {}),
            ("/api/reset", {}),
        ):
            response = self.client.post(path, json=payload)
            self.assertEqual(response.status_code, 401, path)

    def test_sandbox_replay_updates_local_state_only(self):
        seed = self.client.get("/api/state").get_json()
        script = r"""
const sandbox = require(%s);
const seed = %s;
const loop1 = sandbox.applyLoop1(seed, sandbox.LOOP1_DEMO);
const mid = sandbox.applyLoop1(loop1.state, sandbox.MID_NOTE);
const t1 = sandbox.applyLoop2(mid.state, 1);
const t2 = sandbox.applyLoop2(t1.state, 2);
const t3 = sandbox.applyLoop2(t2.state, 3);
const scan = sandbox.applyScan(t3.state);
const translated = sandbox.applyTranslate(scan.state, "ta-IN");
const beats = sandbox.guidedBeats(seed);
const mb = loop1.state.menu_stock.find(item => item.item_id === "MB");
const butter = mid.state.menu_stock.find(item => item.item_id === "BC");
console.log(JSON.stringify({
  mb: mb && mb.status,
  butter: butter && butter.status,
  prism_ms: loop1.prism.latency_ms,
  prism_sandbox: loop1.prism.sandbox,
  discount: t2.decision.policy_block,
  rescued: t3.state.metrics.rescued_bookings_inr,
  table: (t3.state.tables.find(row => row.table_id === "KOR-R4") || {}).slots["20:00"],
  paneer: (scan.items.find(item => item.name === "Paneer") || {}).physical_count,
  language: translated.drafts[0].language,
  beats: beats.length,
  label: loop1.prism.label,
}));
""" % (
            json.dumps(os.path.join(ROOT, "shiftvoice", "static", "sandbox.js")),
            json.dumps(seed),
        )
        raw = subprocess.check_output(["node", "-e", script], text=True)
        result = json.loads(raw)
        self.assertEqual(result["mb"], "86")
        self.assertEqual(result["butter"], "ok")
        self.assertEqual(result["prism_ms"], 44)
        self.assertTrue(result["prism_sandbox"])
        self.assertTrue(result["discount"])
        self.assertEqual(result["rescued"], 12000)
        self.assertEqual(result["table"], "booked")
        self.assertEqual(result["paneer"], 20)
        self.assertEqual(result["language"], "ta-IN")
        self.assertGreaterEqual(result["beats"], 6)
        self.assertEqual(result["label"], "Sandbox Replay")
        after = self.client.get("/api/state").get_json()
        mb = next(item for item in after["menu_stock"] if item["item_id"] == "MB")
        self.assertNotEqual(mb["status"], "86")


if __name__ == "__main__":
    unittest.main()

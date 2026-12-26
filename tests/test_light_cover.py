"""Light-mode Shift Cover console, dictate handover, and passcode gates."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-light-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ["BOT_DB"] = tempfile.NamedTemporaryFile(prefix="shiftvoice-bot-", suffix=".db", delete=False).name
os.environ["SHIFTVOICE_PASSCODE"] = "test-ops-passcode"
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)

import state  # noqa: E402
from app import app  # noqa: E402

AUTH = {"X-ShiftVoice-Passcode": "test-ops-passcode"}
FORBIDDEN = (
    "account" + "ant",
    "account" + "ing",
    "book" + "keeping",
    "kar" + "bon",
    "zu" + "pain",
    "bulbul:" + "v4-pro",
)


class LightCoverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()

    def setUp(self):
        state.reset_state()

    def test_shift_cover_page_and_assets(self):
        page = self.client.get("/shift-cover")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("/shift-cover/assets/", html)
        self.assertIn("ShiftVoice", html)
        asset = None
        for part in html.split('"'):
            if part.startswith("/shift-cover/assets/") and part.endswith(".js"):
                asset = part
                break
        self.assertTrue(asset)
        loaded = self.client.get(asset)
        self.assertEqual(loaded.status_code, 200)
        home = self.client.get("/").get_data(as_text=True)
        self.assertIn("Open Light-Mode Shift Cover Console", home)
        self.assertIn("Dictate Shift Handover", home)

    def test_stealth_grep_source_and_built_assets(self):
        roots = [
            os.path.join(ROOT, "bot"),
            os.path.join(ROOT, "web", "src"),
            os.path.join(ROOT, "shiftvoice"),
            os.path.join(ROOT, "README.md"),
            os.path.join(ROOT, "app.py"),
        ]
        hits = []
        for root in roots:
            paths = [root] if os.path.isfile(root) else []
            if os.path.isdir(root):
                for dirpath, dirnames, filenames in os.walk(root):
                    dirnames[:] = [d for d in dirnames if d not in ("node_modules", "__pycache__")]
                    for name in filenames:
                        if name.endswith((".png", ".woff2", ".mp3", ".webp", ".jpg", ".wav", ".ogg", ".webm")):
                            continue
                        paths.append(os.path.join(dirpath, name))
            for path in paths:
                try:
                    text = open(path, encoding="utf-8", errors="ignore").read().lower()
                except OSError:
                    continue
                for word in FORBIDDEN:
                    if word in text:
                        hits.append(path + ":" + word)
        self.assertEqual(hits, [])

    def test_live_and_dictate_require_passcode(self):
        self.assertEqual(self.client.get("/api/live").status_code, 401)
        self.assertEqual(self.client.post("/shift-cover/api/live").status_code, 401)
        self.assertEqual(self.client.post("/api/dictate/handover", json={"transcript": "Paneer received"}).status_code, 401)
        unlocked = self.client.post(
            "/api/dictate/handover",
            json={"transcript": "12 kg paneer received"},
            headers=AUTH,
        )
        self.assertEqual(unlocked.status_code, 200, unlocked.get_json())
        self.assertTrue(unlocked.get_json()["notes"])

    def test_sandbox_dictate_replay_needs_no_passcode(self):
        response = self.client.post("/api/dictate/handover", json={"sandbox": True})
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertTrue(body["sandbox"])
        self.assertFalse(body["live"])
        self.assertIn("Murugan", body["transcript"])
        self.assertGreaterEqual(len(body["notes"]), 3)
        self.assertTrue(body["log"])


if __name__ == "__main__":
    unittest.main()

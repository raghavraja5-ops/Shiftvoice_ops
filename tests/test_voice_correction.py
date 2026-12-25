"""Automated checks for live delivery voice-correction recalculation."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-correct-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ["SHIFTVOICE_PASSCODE"] = "test-ops-passcode"
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)

import correction  # noqa: E402
import state  # noqa: E402
import telegram_bot  # noqa: E402
from app import app  # noqa: E402


NOTE = "Do nahi, ek damaged hai"


class VoiceCorrectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()
        cls.auth = {"X-ShiftVoice-Passcode": "test-ops-passcode"}

    def setUp(self):
        state.reset_state()

    def test_parser_examples(self):
        self.assertEqual(correction.parse_correction(NOTE)["damaged_crates"], 1)
        self.assertEqual(correction.parse_correction("Only 1 crate damaged")["damaged_crates"], 1)
        both = correction.parse_correction("Actually 22 crates arrived, 1 damaged")
        self.assertEqual(both["received_crates"], 22)
        self.assertEqual(both["damaged_crates"], 1)

    def test_initial_state_and_reset(self):
        snap = self.client.get("/api/state").get_json()
        delivery = snap["delivery"]
        self.assertEqual(delivery["ordered_crates"], 30)
        self.assertEqual(delivery["received_crates"], 20)
        self.assertEqual(delivery["damaged_crates"], 2)
        self.assertEqual(delivery["variance_inr"], 6600)
        self.assertEqual(snap["metrics"]["delivery_variance_inr"], 6600)
        self.assertEqual(snap["metrics"]["procrastination_tax_saved_inr"], 6600)
        self.assertEqual(len(delivery["dispute_drafts"]), 2)
        self.assertIn("2", delivery["dispute_ta"])
        self.assertIn("₹6600", delivery["dispute_hi"].replace(",", ""))

        corrected = self.client.post("/api/loop1/correct", json={"transcript": NOTE, "source": "text"}, headers=self.auth).get_json()
        self.assertEqual(corrected["recalculation"]["variance_after_inr"], 6100)

        reset = self.client.post("/api/reset", headers=self.auth).get_json()
        self.assertEqual(reset["delivery"]["damaged_crates"], 2)
        self.assertEqual(reset["delivery"]["variance_inr"], 6600)
        self.assertEqual(reset["metrics"]["procrastination_tax_saved_inr"], 6600)

    def test_api_correction_recalculates(self):
        before = self.client.get("/api/state").get_json()
        self.assertEqual(before["delivery"]["variance_inr"], 6600)
        res = self.client.post("/api/loop1", json={"transcript": NOTE, "source": "text"}, headers=self.auth).get_json()
        self.assertEqual(res["kind"], "delivery_correction")
        rec = res["recalculation"]
        self.assertEqual(rec["variance_before_inr"], 6600)
        self.assertEqual(rec["variance_after_inr"], 6100)
        self.assertEqual(rec["damaged_after"], 1)
        self.assertEqual(rec["saved_before_inr"], 6600)
        self.assertEqual(rec["saved_after_inr"], 6100)
        self.assertIn("₹6,600 → ₹6,100", rec["banner"])
        self.assertIn("damaged crates 2 → 1", res["audit_entry"])
        self.assertIn("₹6,600 → ₹6,100", res["audit_entry"])
        drafts = " ".join(d["draft_text"] for d in res["dispute_drafts"])
        self.assertIn("1", drafts)
        self.assertIn("6100", drafts.replace(",", ""))
        state_after = self.client.get("/api/state").get_json()
        self.assertEqual(state_after["delivery"]["damaged_crates"], 1)
        self.assertEqual(state_after["delivery"]["variance_inr"], 6100)
        self.assertTrue(any("Live voice correction" in (e.get("entry") or "") for e in state_after["delivery"]["audit"]))

    def test_telegram_webhook_correction(self):
        os.environ["TELEGRAM_BOT_TOKEN"] = "123456:TESTTOKEN"
        sent = []

        def fake_tg(method, payload=None, timeout=40):
            sent.append({"method": method, "payload": payload})
            return {"ok": True, "result": {"username": "shiftvoice_test_bot"}}

        telegram_bot._tg = fake_tg
        os.environ["TELEGRAM_ALLOWED_CHAT_IDS"] = "77"
        secret = telegram_bot.webhook_secret()
        response = self.client.post(
            "/api/telegram/webhook",
            json={"update_id": 501, "message": {"chat": {"id": 77}, "text": NOTE}},
            headers={"X-Telegram-Bot-Api-Secret-Token": secret},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])
        reply = sent[-1]["payload"]["text"]
        self.assertIn("₹6,600 → ₹6,100", reply)
        self.assertIn("Saved tonight: ₹6,100", reply)
        snap = self.client.get("/api/state").get_json()
        self.assertEqual(snap["delivery"]["damaged_crates"], 1)
        self.assertEqual(snap["metrics"]["procrastination_tax_saved_inr"], 6100)
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        os.environ.pop("TELEGRAM_ALLOWED_CHAT_IDS", None)

    def test_existing_endpoints_still_work(self):
        for path in ("/api/health", "/api/docs", "/api/state", "/api/pos"):
            self.assertEqual(self.client.get(path).status_code, 200)
        loop1 = self.client.post("/api/loop1", json={
            "transcript": "Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, Mutton Biryani khatam, Paneer 3 kg bacha hai.",
            "source": "text",
        }, headers=self.auth)
        self.assertEqual(loop1.status_code, 200)
        body = loop1.get_json()
        self.assertNotEqual(body.get("kind"), "delivery_correction")
        self.assertEqual(body["state"]["metrics"]["variance_caught_inr"], 2800)
        loop3 = self.client.post("/api/loop3", json={"question": "How's tonight looking?", "source": "text"}, headers=self.auth)
        self.assertEqual(loop3.status_code, 200)
        self.assertTrue(loop3.get_json().get("brief_text"))
        ping = self.client.post("/api/sarvam/ping", headers=self.auth)
        self.assertEqual(ping.status_code, 200)


if __name__ == "__main__":
    unittest.main()

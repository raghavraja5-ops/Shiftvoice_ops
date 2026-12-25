"""Telegram board updates are allowed only for TELEGRAM_ALLOWED_CHAT_IDS."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-allow-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)
os.environ.pop("TELEGRAM_ALLOWED_CHAT_IDS", None)

import state  # noqa: E402
import telegram_bot  # noqa: E402
from app import app  # noqa: E402

NOTE = "Do nahi, ek damaged hai"
CHAT_ID = 4242


class TelegramAllowlistTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()

    def setUp(self):
        os.environ["TELEGRAM_BOT_TOKEN"] = "123456:TESTTOKEN"
        os.environ.pop("TELEGRAM_ALLOWED_CHAT_IDS", None)
        self.sent = []

        def fake_tg(method, payload=None, timeout=40):
            self.sent.append({"method": method, "payload": payload})
            return {"ok": True, "result": {"username": "shiftvoice_test_bot"}}

        telegram_bot._tg = fake_tg
        state.reset_state()

    def tearDown(self):
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        os.environ.pop("TELEGRAM_ALLOWED_CHAT_IDS", None)
        os.environ.pop("CURSOR_APP_ID", None)

    def _post_chat(self, update_id, chat_id=CHAT_ID, text=NOTE):
        secret = telegram_bot.webhook_secret()
        return self.client.post(
            "/api/telegram/webhook",
            json={
                "update_id": update_id,
                "message": {
                    "chat": {"id": chat_id, "first_name": "Lakksith", "username": "lakksith_demo"},
                    "from": {"id": chat_id, "first_name": "Lakksith", "username": "lakksith_demo"},
                    "text": text,
                },
            },
            headers={"X-Telegram-Bot-Api-Secret-Token": secret},
        )

    def test_empty_allowlist_blocks_telegram_mutations(self):
        before = self.client.get("/api/state").get_json()
        response = self._post_chat(801)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])
        reply = self.sent[-1]["payload"]["text"]
        self.assertIn("not on the approved list", reply.lower())
        after = self.client.get("/api/state").get_json()
        self.assertEqual(after["delivery"]["damaged_crates"], before["delivery"]["damaged_crates"])
        self.assertEqual(after["delivery"]["variance_inr"], 6600)
        self.assertEqual(after["metrics"]["procrastination_tax_saved_inr"], 6600)
        status = self.client.get("/api/telegram/chats").get_json()
        self.assertEqual(status["allowlisted_count"], 0)
        self.assertNotIn("4242", str(status))

    def test_unlisted_chat_is_blocked(self):
        os.environ["TELEGRAM_ALLOWED_CHAT_IDS"] = "99"
        response = self._post_chat(802)
        self.assertEqual(response.status_code, 200)
        self.assertIn("not on the approved list", self.sent[-1]["payload"]["text"].lower())
        snap = self.client.get("/api/state").get_json()
        self.assertEqual(snap["delivery"]["damaged_crates"], 2)
        self.assertEqual(snap["delivery"]["variance_inr"], 6600)

    def test_listed_chat_updates_board(self):
        os.environ["TELEGRAM_ALLOWED_CHAT_IDS"] = "4242, 99"
        response = self._post_chat(803)
        self.assertEqual(response.status_code, 200)
        self.assertIn("₹6,600 → ₹6,100", self.sent[-1]["payload"]["text"])
        snap = self.client.get("/api/state").get_json()
        self.assertEqual(snap["delivery"]["damaged_crates"], 1)
        self.assertEqual(snap["delivery"]["variance_inr"], 6100)
        status = self.client.get("/api/telegram/chats").get_json()
        self.assertEqual(status["allowlisted_count"], 2)
        self.assertTrue(status["configured"])

    def test_approve_and_revoke_endpoints_are_gone(self):
        approve = self.client.post("/api/telegram/chats/approve", json={"chat_id": CHAT_ID})
        revoke = self.client.post("/api/telegram/chats/revoke", json={"chat_id": CHAT_ID})
        self.assertIn(approve.status_code, (404, 405))
        self.assertIn(revoke.status_code, (404, 405))

    def test_configured_badge_and_webhook_registration(self):
        os.environ["TELEGRAM_ALLOWED_CHAT_IDS"] = "4242"
        os.environ["CURSOR_APP_ID"] = "shiftvoice-test"
        telegram_bot._webhook_ready = False
        telegram_bot._webhook_attempt_at = 0
        telegram_bot._last_sent = False
        status = self.client.get("/api/telegram/chats").get_json()
        self.assertEqual(status["delivery"], "Telegram: ready")
        self.assertEqual(self.client.post("/api/telegram/register").status_code, 401)
        registered = telegram_bot.ensure_webhook(force=True)
        self.assertTrue(registered)
        hook = next(item for item in self.sent if item["method"] == "setWebhook")
        self.assertEqual(hook["payload"]["url"], "https://shiftvoice-os.apps.grok.bot/api/telegram/webhook")
        self.assertNotIn("TESTTOKEN", str(hook))
        delivered = telegram_bot.notify_allowed("Spice Courtyard kitchen update.")
        self.assertEqual(delivered["status"], "Sent via Telegram")
        self.assertEqual(delivered["sent"], 1)
        again = telegram_bot.notify_allowed("Spice Courtyard kitchen update.")
        self.assertTrue(again.get("deduped"))
        os.environ.pop("CURSOR_APP_ID", None)

    def test_webhook_secret_still_required(self):
        os.environ["TELEGRAM_ALLOWED_CHAT_IDS"] = "4242"
        denied = self.client.post(
            "/api/telegram/webhook",
            json={"update_id": 804, "message": {"chat": {"id": CHAT_ID}, "text": NOTE}},
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"},
        )
        self.assertEqual(denied.status_code, 401)
        missing = self.client.post(
            "/api/telegram/webhook",
            json={"update_id": 805, "message": {"chat": {"id": CHAT_ID}, "text": NOTE}},
        )
        self.assertEqual(missing.status_code, 401)
        snap = self.client.get("/api/state").get_json()
        self.assertEqual(snap["delivery"]["variance_inr"], 6600)


if __name__ == "__main__":
    unittest.main()

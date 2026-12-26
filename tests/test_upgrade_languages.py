"""Ten Indian languages, translate, Document AI stock-in, and Telegram token sanitizing."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-upgrade2-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ["SHIFTVOICE_PASSCODE"] = "test-ops-passcode"
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)

import languages  # noqa: E402
import loops  # noqa: E402
import sarvam  # noqa: E402
import state  # noqa: E402
import stockin  # noqa: E402
import telegram_bot  # noqa: E402
from app import app  # noqa: E402


class LanguageUpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()

    def setUp(self):
        state.reset_state()

    def test_ten_indian_languages_plus_english(self):
        codes = [item["code"] for item in languages.catalog()]
        self.assertEqual(
            codes,
            ["hi-IN", "ta-IN", "kn-IN", "te-IN", "ml-IN", "mr-IN", "gu-IN", "bn-IN", "pa-IN", "od-IN", "en-IN"],
        )
        self.assertEqual(len(languages.INDIAN_CODES), 10)
        for code in codes:
            self.assertTrue(languages.is_supported(code))
            self.assertIn(code, sarvam.TTS_VOICES)
            self.assertTrue(sarvam.TTS_VOICES[code])
        self.assertEqual(languages.normalize_code("or-IN"), "od-IN")
        self.assertFalse(languages.is_supported("fr-FR"))
        health = self.client.get("/api/health").get_json()
        self.assertEqual(len(health["languages"]), 11)
        listed = self.client.get("/api/languages").get_json()
        self.assertEqual(len(listed["languages"]), 11)
        self.assertEqual(listed["speakers"]["od-IN"], "ipsita_or_customer")
        self.assertEqual(listed["speakers"]["ml-IN"], "sreejith_ml_customer")

    def test_translate_endpoint_updates_supplier_drafts(self):
        loops.run_loop1(
            transcript="Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, Mutton Biryani khatam, Paneer 3 kg bacha hai.",
            source="text",
            language="hi-IN",
        )
        response = self.client.post("/api/restock/translate", json={"language": "ta-IN"}, headers={"X-ShiftVoice-Passcode": "test-ops-passcode"})
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertTrue(body["drafts"])
        self.assertEqual(body["language"], "ta-IN")
        self.assertIn("translate_ms", body)
        feed = " ".join(event["text"] for event in body["state"]["causality"])
        self.assertIn("Translate", " ".join((event.get("badge") or "") + event["text"] for event in body["state"]["causality"]))
        self.assertTrue(any(draft["language"] == "ta-IN" for draft in body["state"]["restock_drafts"]))

    def test_live_translate_uses_sarvam_and_falls_back(self):
        calls = []

        def fake_translate(text, target_language_code, source_language_code="en-IN", model=None):
            calls.append((text, target_language_code, source_language_code, model))
            return {
                "translated_text": "नमस्ते आपूर्तिकर्ता",
                "ms": 42,
                "cost_inr": 0.01,
                "model": "mayura:v1",
                "target_language_code": target_language_code,
            }

        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
            with patch.object(sarvam, "translate", side_effect=fake_translate):
                result = loops.translate_restock_text("Please send paneer tomorrow.", "hi-IN")
        self.assertEqual(result["translated_text"], "नमस्ते आपूर्तिकर्ता")
        self.assertEqual(result["translate_ms"], 42)
        self.assertEqual(calls[0][1], "hi-IN")

        def boom(*_a, **_k):
            raise sarvam.SarvamError("/translate HTTP 400: pair requires sarvam-translate:v1")

        with patch.object(sarvam, "_post", side_effect=[
            sarvam.SarvamError("mayura failed"),
            (200, b'{"translated_text":"fallback text","source_language_code":"en-IN"}', 11),
        ]):
            with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
                out = sarvam.translate("Please send paneer tomorrow.", "hi-IN")
        self.assertEqual(out["translated_text"], "fallback text")
        self.assertEqual(out["model"], "sarvam-translate:v1")

    def test_sample_delivery_slip_updates_kitchen_stock(self):
        before = {row["item_id"]: row["physical_count"] for row in state.rows("SELECT item_id, physical_count FROM menu_stock")}
        self.assertEqual(before["PAN"], 8)
        response = self.client.post("/api/stockin/scan", json={"sample": True, "source": "sample_slip"}, headers={"X-ShiftVoice-Passcode": "test-ops-passcode"})
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertEqual(body["event"], "Delivery Slip Scanned -> Stock Updated")
        counts = {item["item_id"]: item["physical_count"] for item in body["items"]}
        self.assertEqual(counts["PAN"], 20)
        self.assertEqual(counts["MUT"], 12)
        self.assertEqual(counts["RICE"], 25)
        snap = body["state"]
        stock = {item["item_id"]: item for item in snap["menu_stock"]}
        self.assertEqual(stock["PAN"]["physical_count"], 20)
        self.assertEqual(stock["PAN"]["status"], "ok")
        feed = " ".join(event["text"] for event in snap["causality"])
        self.assertIn("Delivery Slip Scanned -> Stock Updated", feed)
        self.assertIn("extract_ms", body)

    def test_document_ai_extract_result_reconciles(self):
        parsed = stockin._normalize_extracted({
            "supplier_name": "FreshCrate Organics",
            "items": [
                {"name": "Paneer", "quantity": 20, "unit": "kg"},
                {"name": "Mutton", "quantity": 12, "unit": "kg"},
                {"name": "Basmati Rice", "quantity": 25, "unit": "kg"},
            ],
        })
        applied = stockin.reconcile(parsed, source="test")
        self.assertEqual({row["item_id"] for row in applied}, {"PAN", "MUT", "RICE"})

    def test_loop1_telegram_alert_omits_caller_transcript(self):
        os.environ["TELEGRAM_BOT_TOKEN"] = "123456:TESTTOKEN"
        os.environ["TELEGRAM_ALLOWED_CHAT_IDS"] = "4242"
        sent = []

        def fake_tg(method, payload=None, timeout=40):
            sent.append({"method": method, "payload": payload})
            return {"ok": True, "result": {"username": "shiftvoice_test_bot"}}

        telegram_bot._tg = fake_tg
        note = "Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, Mutton Biryani khatam, Paneer 3 kg bacha hai."
        response = self.client.post("/api/loop1", json={"transcript": note, "source": "text"}, headers={"X-ShiftVoice-Passcode": "test-ops-passcode"})
        self.assertEqual(response.status_code, 200, response.get_json())
        texts = [item["payload"].get("text") or "" for item in sent if item["method"] == "sendMessage"]
        self.assertTrue(texts)
        self.assertTrue(all(note not in text for text in texts))
        self.assertTrue(all("kitchen update recorded" in text.lower() for text in texts))
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        os.environ.pop("TELEGRAM_ALLOWED_CHAT_IDS", None)

    def test_public_state_omits_stored_transcripts(self):
        note = "Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, Mutton Biryani khatam, Paneer 3 kg bacha hai."
        posted = self.client.post("/api/loop1", json={"transcript": note, "source": "text"}, headers={"X-ShiftVoice-Passcode": "test-ops-passcode"})
        self.assertEqual(posted.status_code, 200)
        snap = self.client.get("/api/state").get_json()
        blob = str(snap.get("events"))
        self.assertNotIn(note, blob)
        self.assertTrue(all((event.get("transcript") or "") in ("", "BARGE-IN") for event in snap.get("events") or []))

    def test_telegram_token_sanitization_and_allowlist(self):
        self.assertEqual(telegram_bot.sanitize_token("  bot123456:ABC-DEF  "), "123456:ABC-DEF")
        self.assertEqual(telegram_bot.sanitize_token('"123456:ABC-DEF"'), "123456:ABC-DEF")
        self.assertEqual(telegram_bot.sanitize_token("123456:ABC-DEF"), "123456:ABC-DEF")
        os.environ["TELEGRAM_BOT_TOKEN"] = " bot999:TOKEN "
        self.assertEqual(telegram_bot.telegram_token(), "999:TOKEN")
        os.environ["TELEGRAM_ALLOWED_CHAT_IDS"] = "9076785550,2020017103"
        self.assertEqual(telegram_bot.env_allowed_chat_ids(), {9076785550, 2020017103})
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        os.environ.pop("TELEGRAM_ALLOWED_CHAT_IDS", None)


if __name__ == "__main__":
    unittest.main()

"""Loop 1 mid-note undo and single-table hold regressions."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-loop1-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ["SHIFTVOICE_PASSCODE"] = "test-ops-passcode"
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)

import corrections  # noqa: E402
import state  # noqa: E402
import telegram_bot  # noqa: E402
from app import app  # noqa: E402

HINGLISH = (
    "Paneer tikka aur butter chicken 86 kar do — wait, butter chicken mat karo, "
    "sirf paneer tikka 86 karo, mutton biryani 2 portions left, aur Table 7 pe Sharma party ke liye 8:30 PM hold karo."
)
TANGLISH = (
    "Paneer tikka-va 86 pannidu, sorry butter chicken vendam, only paneer tikka 86 pannu, "
    "mutton biryani 2 portions than irukku, apram Table 7 Sharma party 8:30 PM book pannu."
)
DEVANAGARI = (
    "Paneer tikka aur butter chicken 86 कर दो — wait, बटर चिकन मत करो, सिर्फ paneer tikka 86 करो, "
    "mutton biryani 2 portions left, Table 7 pe Sharma party ke liye 8:30 PM hold karo."
)
TAMIL = (
    "Paneer tikka 86 பண்ணிடு, சாரி பட்டர் சிக்கன் வேண்டாம், மட்டும் paneer tikka 86 பண்ணு, "
    "mutton biryani 2 portions, Table 7 Sharma party 8:30 PM book பண்ணு."
)


class Loop1ParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()

    def setUp(self):
        state.reset_state()

    def _stock(self, snap, item_id):
        return next(item for item in snap["menu_stock"] if item["item_id"] == item_id)

    def _changed_tables(self, body, slot="20:30"):
        before = {
            (table["table_id"], slot): table["slots"][slot]
            for table in state.rows("SELECT * FROM tables")
        }
        # Compare against the post-update snapshot for Indiranagar only.
        changed = []
        for table in body["state"]["tables"]:
            if table["outlet_id"] != "indiranagar":
                continue
            # reset_state seed is the baseline captured before the call by the caller
        return changed

    def _assert_mid_note(self, transcript, hold=True):
        before_bc = self._stock(state.snapshot(), "BC")
        before_slots = {
            table["table_id"]: table["slots"]["20:30"]
            for table in state.snapshot()["tables"]
            if table["outlet_id"] == "indiranagar"
        }
        response = self.client.post("/api/loop1", json={"transcript": transcript, "source": "text"}, headers={"X-ShiftVoice-Passcode": "test-ops-passcode"})
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        paneer = self._stock(body["state"], "PT")
        butter = self._stock(body["state"], "BC")
        mutton = self._stock(body["state"], "MB")
        self.assertEqual(paneer["status"], "86")
        self.assertEqual(butter["status"], before_bc["status"])
        self.assertEqual(butter["physical_count"], before_bc["physical_count"])
        self.assertEqual(mutton["physical_count"], 2)
        self.assertNotEqual(butter["status"], "86")
        applied = [item for item in body["applied"] if item.get("kind") == "table_status"]
        self.assertEqual(len(applied), 1)
        self.assertEqual(applied[0]["tables"], ["IND-R3"])
        self.assertEqual(applied[0].get("guest_name"), "Sharma")
        if hold:
            self.assertEqual(applied[0]["status"], "held_walkin")
        changed = []
        for table in body["state"]["tables"]:
            if table["outlet_id"] != "indiranagar":
                continue
            if table["slots"]["20:30"] != before_slots[table["table_id"]]:
                changed.append(table["table_id"])
        self.assertTrue(set(changed).issubset({"IND-R3"}), changed)
        others = [
            table["table_id"] for table in body["state"]["tables"]
            if table["outlet_id"] == "indiranagar" and table["table_id"] != "IND-R3"
            and table["slots"]["20:30"] != before_slots[table["table_id"]]
        ]
        self.assertEqual(others, [])

    def test_hinglish_mid_note_keeps_butter_chicken_and_one_table(self):
        self._assert_mid_note(HINGLISH, hold=True)

    def test_tanglish_mid_note_keeps_butter_chicken_and_one_table(self):
        self._assert_mid_note(TANGLISH, hold=False)

    def test_devanagari_negation_keeps_butter_chicken(self):
        self.assertIn("BC", corrections.negated_item_ids(DEVANAGARI))
        self._assert_mid_note(DEVANAGARI, hold=True)

    def test_tamil_negation_keeps_butter_chicken(self):
        self.assertIn("BC", corrections.negated_item_ids(TAMIL))
        self._assert_mid_note(TAMIL, hold=False)

    def test_table_seven_maps_to_one_indiranagar_table(self):
        ordered = [row["table_id"] for row in state.rows(
            "SELECT table_id FROM tables WHERE outlet_id='indiranagar' ORDER BY table_id"
        )]
        self.assertEqual(ordered[6], "IND-R3")
        response = self.client.post("/api/loop1", json={
            "transcript": "Table 7 for Sharma at 8:30 PM hold karo",
            "source": "text",
        }, headers={"X-ShiftVoice-Passcode": "test-ops-passcode"})
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        applied = [item for item in body["applied"] if item.get("kind") == "table_status"]
        self.assertEqual(applied[0]["tables"], ["IND-R3"])
        self.assertEqual(applied[0]["guest_name"], "Sharma")
        held = [
            table["table_id"] for table in body["state"]["tables"]
            if table["outlet_id"] == "indiranagar" and table["slots"]["20:30"] == "held_walkin"
        ]
        self.assertEqual(held, ["IND-R3"])

    def test_webhook_delivery_marks_health_ready(self):
        telegram_bot.status.update(enabled=False, mode="webhook", reason="webhook setup failed", last_error=None)
        telegram_bot.status["updates_handled"] = 1
        telegram_bot._webhook_ready = False
        health = self.client.get("/api/health").get_json()["telegram"]
        self.assertTrue(health["webhook_ready"])
        self.assertTrue(health["enabled"])
        telegram_bot.status["updates_handled"] = 0
        telegram_bot.status.update(enabled=False, reason="webhook setup failed")


if __name__ == "__main__":
    unittest.main()

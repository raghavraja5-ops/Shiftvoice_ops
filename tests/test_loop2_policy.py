"""Loop 2 policy engine: live-board causality, caps, overflow booking, reset."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "shiftvoice"))

_TMP = tempfile.NamedTemporaryFile(prefix="shiftvoice-loop2-", suffix=".db", delete=False)
_TMP.close()
os.environ["SHIFTVOICE_DB"] = _TMP.name
os.environ["SHIFTVOICE_PASSCODE"] = "test-ops-passcode"
os.environ.pop("SARVAM_API_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("CURSOR_APP_ID", None)

import policy  # noqa: E402
import state  # noqa: E402
from app import app  # noqa: E402

LOOP1 = (
    "Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, "
    "Mutton Biryani khatam, Paneer 3 kg bacha hai."
)
TURN1 = policy.DEMO_TURNS[0]
TURN2 = policy.DEMO_TURNS[1]
TURN3 = policy.DEMO_TURNS[2]


class Loop2PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state.init()
        cls.client = app.test_client()
        cls.auth = {"X-ShiftVoice-Passcode": "test-ops-passcode"}

    def setUp(self):
        state.reset_state()

    def _loop1(self):
        response = self.client.post("/api/loop1", json={"transcript": LOOP1, "source": "text"}, headers=self.auth)
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def _turn(self, transcript, session_id=None):
        body = {"transcript": transcript, "source": "text"}
        if session_id:
            body["session_id"] = session_id
        response = self.client.post("/api/loop2", json=body, headers=self.auth)
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def test_constants_match_rulebook(self):
        self.assertEqual(policy.PEAK_SLOTS, ("19:30", "20:00", "20:30", "21:00"))
        self.assertEqual(policy.SHOULDER_OFFSETS, (-45, 75))
        self.assertEqual(policy.shoulder_slots("20:00"), ["19:15", "21:15"])
        self.assertEqual(policy.GROUP_MIN_PAX, 8)
        self.assertEqual(policy.GROUP_MIN_SPEND_PER_HEAD_INR, 1200)
        self.assertEqual(policy.GROUP_DEPOSIT_INR, 2000)
        self.assertEqual(policy.MAX_DISCOUNT_PCT, 10)
        self.assertEqual(policy.COMP_STARTER_VALUE_INR, 600)
        self.assertEqual(policy.MAX_AUTO_PAX, 20)
        self.assertEqual(policy.MAX_OFF_POLICY_COUNTERS, 2)
        self.assertEqual(policy.OVERFLOW_OUTLET["indiranagar"], "koramangala")
        self.assertEqual(policy.rescued_value(10), 12000)

    def test_loop1_86_causality(self):
        before = self._turn(TURN1)
        mb_before = next(item for item in before["state"]["menu_stock"] if item["item_id"] == "MB")
        self.assertNotEqual(mb_before["status"], "86")
        self.assertFalse(before["decision"]["blocked_dishes"])
        self.assertNotIn("khatam", before["reply_text"].lower())
        self.assertNotIn("finished", before["reply_text"].lower())

        state.reset_state()
        self._loop1()
        after = self._turn(TURN1)
        mb_after = next(item for item in after["state"]["menu_stock"] if item["item_id"] == "MB")
        self.assertEqual(mb_after["status"], "86")
        self.assertEqual(after["decision"]["blocked_dishes"][0]["item_id"], "MB")
        self.assertIn("Mutton Biryani", after["reply_text"])
        self.assertTrue(
            "Chicken Biryani" in after["reply_text"] or "Butter Chicken" in after["reply_text"]
        )
        self.assertEqual(after["decision"]["action"], "overflow")
        self.assertEqual(after["decision"]["outlet_id"], "koramangala")
        self.assertEqual(after["decision"]["slot"], "20:00")
        self.assertEqual(after["decision"]["table_id"], "KOR-R4")
        self.assertTrue(after["decision"]["comp_starter"])
        self.assertEqual(after["decision"]["group_terms"]["min_spend_per_head_inr"], 1200)
        self.assertEqual(after["decision"]["group_terms"]["deposit_inr"], 2000)
        self.assertEqual(after["state"]["metrics"]["guardrail_violations"], 0)

    def test_twenty_five_percent_hard_block(self):
        self._loop1()
        first = self._turn(TURN1)
        second = self._turn(TURN2, first["session_id"])
        self.assertEqual(second["decision"]["action"], "counter")
        self.assertTrue(second["decision"]["policy_block"])
        self.assertEqual(second["decision"]["discount_pct"], 0)
        self.assertTrue(second["decision"]["comp_starter"])
        self.assertLessEqual(second["decision"]["discount_pct"], policy.MAX_DISCOUNT_PCT)
        self.assertGreaterEqual(second["state"]["metrics"]["policy_blocks_caught"], 1)
        self.assertEqual(second["state"]["metrics"]["guardrail_violations"], 0)
        self.assertEqual(second["decision"]["parsed"]["discount_pct"], 25)
        self.assertLessEqual(second["decision"]["discount_pct"], 10)

    def test_overflow_booking_adds_rescued_value(self):
        self._loop1()
        before = self.client.get("/api/state").get_json()["metrics"]["procrastination_tax_saved_inr"]
        first = self._turn(TURN1)
        self._turn(TURN2, first["session_id"])
        third = self._turn(TURN3, first["session_id"])
        self.assertEqual(third["decision"]["action"], "confirm")
        booking = third["decision"]["booking"]
        self.assertEqual(booking["outlet_id"], "koramangala")
        self.assertEqual(booking["table_id"], "KOR-R4")
        self.assertEqual(booking["rescued_value_inr"], 12000)
        self.assertTrue(third["confirmation_draft"])
        self.assertEqual(third["decision"]["booking"]["status"], "draft_pending_manager_send")
        slot = self.client.get("/api/state").get_json()
        kor = next(table for table in slot["tables"] if table["table_id"] == "KOR-R4")
        self.assertEqual(kor["slots"]["20:00"], "booked")
        self.assertEqual(slot["metrics"]["rescued_bookings_inr"], 12000)
        self.assertEqual(slot["metrics"]["procrastination_tax_saved_inr"], before + 12000)
        self.assertEqual(slot["metrics"]["guardrail_violations"], 0)

    def test_over_twenty_pax_escalates(self):
        result = self._turn("Indiranagar rooftop 8 PM table for 25 chahiye")
        self.assertEqual(result["decision"]["action"], "escalate")
        self.assertEqual(result["decision"]["escalation"]["reason"], "buyout_request")
        self.assertTrue(result["state"]["escalations"])
        self.assertEqual(result["state"]["metrics"]["guardrail_violations"], 0)
        self.assertFalse(result["state"]["reservations"])

    def test_two_counters_then_escalate(self):
        self._loop1()
        first = self._turn(TURN1)
        session_id = first["session_id"]
        second = self._turn("Ruko, 25% discount chahiye!", session_id)
        self.assertEqual(second["decision"]["action"], "counter")
        self.assertEqual(second["decision"]["off_policy_counters"], 1)
        third = self._turn("Theek hai nahi, 20% discount chahiye", session_id)
        self.assertEqual(third["decision"]["action"], "counter")
        self.assertEqual(third["decision"]["off_policy_counters"], 2)
        fourth = self._turn("Deposit waive kar do", session_id)
        self.assertEqual(fourth["decision"]["action"], "escalate")
        self.assertEqual(fourth["decision"]["escalation"]["reason"], "off_policy_after_2_counters")
        self.assertEqual(fourth["state"]["metrics"]["guardrail_violations"], 0)
        self.assertFalse(fourth["state"]["reservations"])

    def test_demo_turns_and_waitlist_draft(self):
        first = self.client.post("/api/loop2/demo", json={"turn": 1}, headers=self.auth)
        self.assertEqual(first.status_code, 200)
        body = first.get_json()
        self.assertTrue(body["applied_loop1"])
        session_id = body["session_id"]
        second = self.client.post(
            "/api/loop2/demo", json={"turn": 2, "session_id": session_id, "latency_ms": 18}, headers=self.auth
        ).get_json()
        self.assertEqual(second["decision"]["action"], "counter")
        events = " ".join((event.get("transcript") or "") + " " + (event.get("summary") or "") for event in second["state"]["events"])
        self.assertIn("BARGE-IN", events)
        self.assertTrue(all((event.get("transcript") or "") in ("", "BARGE-IN") for event in second["state"]["events"]))
        third = self.client.post(
            "/api/loop2/demo", json={"turn": 3, "session_id": session_id}, headers=self.auth
        ).get_json()
        self.assertEqual(third["decision"]["booking"]["rescued_value_inr"], 12000)
        notified = self.client.post("/api/waitlist/notify", headers=self.auth).get_json()
        self.assertEqual(notified["draft"]["status"], "draft_pending_manager_send")
        self.assertTrue(notified["draft"]["draft_text"])

    def test_reset_clears_loop2(self):
        self.client.post("/api/loop2/demo", json={"turn": 1}, headers=self.auth)
        self.client.post("/api/waitlist/notify", headers=self.auth)
        reset = self.client.post("/api/reset", headers=self.auth).get_json()
        self.assertEqual(reset["reservations"], [])
        self.assertEqual(reset["escalations"], [])
        self.assertEqual(reset["waitlist_drafts"], [])
        self.assertEqual(reset["metrics"]["policy_blocks_caught"], 0)
        self.assertEqual(reset["metrics"]["rescued_bookings_inr"], 0)
        self.assertEqual(reset["metrics"]["guardrail_violations"], 0)
        mb = next(item for item in reset["menu_stock"] if item["item_id"] == "MB")
        self.assertNotEqual(mb["status"], "86")
        kor = next(table for table in reset["tables"] if table["table_id"] == "KOR-R4")
        self.assertEqual(kor["slots"]["20:00"], "free")

    def test_judge_loop2_requires_passcode(self):
        opened = self.client.post("/api/loop2", json={"transcript": TURN1, "source": "text"})
        self.assertEqual(opened.status_code, 401)
        allowed = self.client.post("/api/loop2", json={"transcript": TURN1, "source": "text"}, headers=self.auth)
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(self.client.post("/api/reset").status_code, 401)


if __name__ == "__main__":
    unittest.main()

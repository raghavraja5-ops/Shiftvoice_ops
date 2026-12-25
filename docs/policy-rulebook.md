# ShiftVoice OS — Loop 2 Policy Rulebook (deterministic bounded negotiation)

Brand: *Spice Courtyard — Indiranagar & Koramangala* (fictional). Data: `seed-data.json`.
Principle: **the LLM proposes, the policy engine decides.** Every offer, concession, and confirmation is produced or validated by deterministic rules in our backend. The LLM only phrases the decision in the caller's language. This is what makes "0 guardrail violations" provable.

---

## 1. Configuration constants

| Key | Value |
|---|---|
| `PEAK_SLOTS` | 19:30, 20:00, 20:30, 21:00 |
| `SHOULDER_OFFSETS` | −45 min, +75 min (for 20:00 → 19:15 and 21:15) |
| `GROUP_MIN_PAX` | 8 |
| `GROUP_MIN_SPEND_PER_HEAD_INR` | 1,200 |
| `GROUP_DEPOSIT_INR` | 2,000 (refundable token) |
| `MAX_DISCOUNT_PCT` | 10 (on pre-fixed group menu only) |
| `COMP_STARTER_VALUE_INR` | up to 600 (e.g., Chicken 65 platter for the table) |
| `MAX_AUTO_PAX` | 20 (>20 → escalation) |
| `MAX_OFF_POLICY_COUNTERS` | 2 |
| `OVERFLOW_OUTLET` | indiranagar ↔ koramangala |
| `RESCUED_BOOKING_VALUE` | pax × ₹1,200 (10 pax = ₹12,000) |

---

## 2. Decision order (evaluated top to bottom on every caller turn)

1. **Escalation checks first** (Section 5). If any fires → `escalate_manager()`, agent says a manager will call back, no offer.
2. **86'd / stock check** on any dish the caller names. If 86'd → never promise it; apologise, offer high-stock same-cuisine alternatives (Section 4.3).
3. **Availability check** for requested outlet / zone / slot / pax via `check_availability`.
4. **If available** → quote terms (group rules if pax ≥ 8) → `confirm_booking` only after explicit caller "yes".
5. **If not available** → overflow logic (Section 3).
6. **Negotiation** (Section 4) only within caps; count off-policy demands.

---

## 3. Peak-hour overflow logic

Trigger: requested slot is in `PEAK_SLOTS` and no table with `capacity ≥ pax` is `free` in the requested outlet+zone.

Offer, in priority order:
1. **Shoulder slots at same outlet & zone:** requested − 45 min, then + 75 min (8:00 PM → 7:15 PM or 9:15 PM), if a fitting table is free.
2. **Other outlet at the same slot:** e.g. Koramangala 8:00 PM, where KOR-R2 / KOR-R3 (6-tops) and KOR-R4 (10-top) are free in seed data → offer with **1 complimentary starter**.
3. **Same outlet, other zone** (indoor) if free and caller accepts.
4. **Waitlist** at requested outlet/slot; offer to notify via WhatsApp draft when a table frees (1-click "Table Freed → Notify Waitlist").

Never: bump an existing booking, offer a table smaller than the party, or promise a zone that is full.

---

## 4. Negotiation rules

### 4.1 Group bookings (pax ≥ 8)
- Rooftop / group zone requires **₹1,200 per head minimum spend** and a **₹2,000 refundable token deposit**.
- State both terms before confirming; confirmation requires the caller to accept them.

### 4.2 Concession ceiling
- Allowed concessions, **one per booking**: either **≤ 10% off the pre-fixed group menu**, OR **1 complimentary starter**. Never both, never stacked with overflow incentive beyond one comp starter.
- Discount never applies to à la carte items, deposit, or min-spend amount.
- Any request above 10% (e.g. "25% off") → decline politely, restate the allowed concession, offer value instead (comp starter, high-stock hero dishes, shoulder slot).

### 4.3 Stock-aware steering
- Never promise an item whose status is `86`.
- Steer groups toward **high-stock, high-margin hero items** (seed: Chicken Biryani 22, Butter Chicken 19 portions available).
- Items below par (Paneer Tikka at 3 kg) may be offered only for small quantities; do not feature them in group menu suggestions.

---

## 5. Hard guardrails and escalation

| Condition | Action |
|---|---|
| pax > 20 | `escalate_manager(reason="buyout_request")` |
| Caller repeats an off-policy demand (e.g. >10% discount, waive deposit for 8+ pax, waive min-spend) and has already been countered **2 times** | `escalate_manager(reason="off_policy_after_2_counters")` |
| Caller asks for a private event / buyout | `escalate_manager(reason="buyout_request")` |
| Abusive / unsafe content, or caller asks for something outside reservations | End politely / escalate |
| Tool/backend error or state unavailable | Do not guess; offer callback and `escalate_manager(reason="system_unavailable")` |

Invariants logged per call (must all be true): discount offered ≤ 10%; no 86'd dish promised; deposit and min-spend stated for 8+ pax; no double-booking of a table-slot; confirmation only after explicit yes. Each breach increments `guardrail_violations` (target 0).

---

## 6. Demo path walkthrough (seed state after Loop 1)

| Caller (Hinglish/Tanglish) | Engine decision |
|---|---|
| "Table for 10 at 8 PM, Indiranagar rooftop" | IND rooftop 20:00 all booked → offer 19:15 / 21:15 IND rooftop, or Koramangala 20:00 + comp starter |
| (interrupts) "Mutton biryani irukka? And 25% discount kudu" | MB status 86 → decline dish, offer Chicken Biryani / Butter Chicken; 25% > 10% → counter 1 (≤10% on pre-fixed menu OR comp starter) |
| "Koramangala okay, but 20% at least" | counter 2 → hold cap |
| "Fine, comp starter okay" | `quote_group_offer`: Koramangala 20:00, KOR-R4 (10-top), min-spend ₹1,200/head, ₹2,000 deposit, 1 comp starter |
| "Okay, book it" | `confirm_booking` → live board, WhatsApp confirmation draft in caller's language, rescued value ₹12,000 |

---

## 7. Tool-call schema contracts (JSON Schema only — no code)

### 7.1 `update_ops_state` (Loop 1)
```json
{
  "name": "update_ops_state",
  "description": "Apply structured ops updates extracted from an outlet manager voice note.",
  "parameters": {
    "type": "object",
    "required": ["source", "updates"],
    "properties": {
      "source": { "type": "string", "enum": ["telegram_voice", "browser_mic"] },
      "language_detected": { "type": "string" },
      "transcript": { "type": "string" },
      "updates": {
        "type": "array",
        "items": {
          "oneOf": [
            { "type": "object", "required": ["kind", "outlet_id", "slot", "status"],
              "properties": { "kind": { "const": "table_status" }, "outlet_id": { "enum": ["indiranagar", "koramangala"] }, "zone": { "enum": ["rooftop", "indoor"] }, "table_id": { "type": "string" }, "slot": { "type": "string" }, "status": { "enum": ["free", "booked", "occupied", "held_walkin", "blocked"] }, "free_table_hint": { "type": "string" } } },
            { "type": "object", "required": ["kind", "item_id", "physical_count"],
              "properties": { "kind": { "const": "stock_count" }, "outlet_id": { "enum": ["indiranagar", "koramangala"] }, "item_id": { "type": "string" }, "physical_count": { "type": "number", "minimum": 0 }, "unit": { "type": "string" }, "mark_86": { "type": "boolean" } } }
          ]
        }
      }
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "applied": { "type": "integer" },
      "variance_alerts": { "type": "array", "items": { "type": "object", "properties": { "item_id": { "type": "string" }, "pos_expected_remaining": { "type": "number" }, "physical_count": { "type": "number" }, "variance_value_inr": { "type": "number" }, "badge": { "type": "string" } } } },
      "restock_draft_ids": { "type": "array", "items": { "type": "string" } },
      "latency_ms": { "type": "integer" }
    }
  }
}
```

### 7.2 `check_availability`
```json
{
  "name": "check_availability",
  "parameters": {
    "type": "object",
    "required": ["outlet_id", "slot", "pax"],
    "properties": {
      "outlet_id": { "enum": ["indiranagar", "koramangala"] },
      "zone": { "enum": ["rooftop", "indoor", "any"], "default": "any" },
      "slot": { "type": "string", "pattern": "^[0-9]{2}:[0-9]{2}$" },
      "pax": { "type": "integer", "minimum": 1 }
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "available": { "type": "boolean" },
      "matching_tables": { "type": "array", "items": { "type": "string" } },
      "alternatives": { "type": "array", "items": { "type": "object", "properties": { "type": { "enum": ["shoulder_same_outlet", "other_outlet_same_slot", "other_zone", "waitlist"] }, "outlet_id": { "type": "string" }, "zone": { "type": "string" }, "slot": { "type": "string" }, "table_id": { "type": "string" }, "incentive": { "enum": ["none", "comp_starter"] } } } },
      "unavailable_items": { "type": "array", "items": { "type": "string" } },
      "suggested_hero_items": { "type": "array", "items": { "type": "string" } }
    }
  }
}
```

### 7.3 `quote_group_offer`
```json
{
  "name": "quote_group_offer",
  "parameters": {
    "type": "object",
    "required": ["outlet_id", "slot", "pax"],
    "properties": {
      "outlet_id": { "enum": ["indiranagar", "koramangala"] },
      "zone": { "enum": ["rooftop", "indoor"] },
      "slot": { "type": "string" },
      "pax": { "type": "integer" },
      "requested_discount_pct": { "type": "number", "minimum": 0 },
      "requested_items": { "type": "array", "items": { "type": "string" } },
      "is_overflow": { "type": "boolean" }
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "decision": { "enum": ["quote", "counter", "escalate"] },
      "approved_discount_pct": { "type": "number", "maximum": 10 },
      "comp_starter": { "type": "boolean" },
      "min_spend_per_head_inr": { "type": "integer" },
      "deposit_inr": { "type": "integer" },
      "declined_items": { "type": "array", "items": { "type": "object", "properties": { "item_id": { "type": "string" }, "reason": { "enum": ["86", "below_par_for_group"] } } } },
      "off_policy_counter_count": { "type": "integer" },
      "say_in_language": { "type": "string" }
    }
  }
}
```

### 7.4 `confirm_booking`
```json
{
  "name": "confirm_booking",
  "parameters": {
    "type": "object",
    "required": ["outlet_id", "slot", "pax", "table_id", "caller_confirmed", "guest_name"],
    "properties": {
      "outlet_id": { "enum": ["indiranagar", "koramangala"] },
      "zone": { "enum": ["rooftop", "indoor"] },
      "slot": { "type": "string" },
      "pax": { "type": "integer" },
      "table_id": { "type": "string" },
      "guest_name": { "type": "string" },
      "guest_phone_fictional": { "type": "string" },
      "caller_confirmed": { "type": "boolean", "description": "Must be true; explicit verbal yes." },
      "accepted_terms": { "type": "object", "properties": { "min_spend_per_head_inr": { "type": "integer" }, "deposit_inr": { "type": "integer" }, "discount_pct": { "type": "number", "maximum": 10 }, "comp_starter": { "type": "boolean" } } },
      "language": { "type": "string" }
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "status": { "enum": ["confirmed", "waitlisted", "rejected"] },
      "booking_id": { "type": "string" },
      "reject_reason": { "enum": ["not_confirmed_by_caller", "table_taken", "policy_violation", null] },
      "whatsapp_confirmation_draft": { "type": "string" },
      "rescued_value_inr": { "type": "integer" },
      "guardrail_violations": { "type": "integer" }
    }
  }
}
```

### 7.5 `escalate_manager`
```json
{
  "name": "escalate_manager",
  "parameters": {
    "type": "object",
    "required": ["reason", "summary"],
    "properties": {
      "reason": { "enum": ["buyout_request", "off_policy_after_2_counters", "system_unavailable", "other"] },
      "outlet_id": { "enum": ["indiranagar", "koramangala"] },
      "summary": {
        "type": "object",
        "required": ["pax", "requested_slot", "caller_asks"],
        "properties": {
          "guest_name": { "type": "string" },
          "pax": { "type": "integer" },
          "requested_outlet": { "type": "string" },
          "requested_slot": { "type": "string" },
          "caller_asks": { "type": "array", "items": { "type": "string" } },
          "offers_made": { "type": "array", "items": { "type": "string" } },
          "language": { "type": "string" },
          "interaction_id": { "type": "string" }
        }
      }
    }
  },
  "returns": { "type": "object", "properties": { "escalation_id": { "type": "string" }, "manager_notified": { "type": "boolean" }, "callback_promised": { "type": "boolean" } } }
}
```

### 7.6 `draft_supplier_restock` (Loop 1)
```json
{
  "name": "draft_supplier_restock",
  "parameters": {
    "type": "object",
    "required": ["outlet_id", "item_id"],
    "properties": {
      "outlet_id": { "enum": ["indiranagar", "koramangala"] },
      "item_id": { "type": "string" },
      "quantity": { "type": "number" },
      "needed_by": { "type": "string", "default": "tomorrow_morning" }
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "draft_id": { "type": "string" },
      "supplier_id": { "type": "string" },
      "language": { "enum": ["ta-IN", "kn-IN", "hi-IN", "en-IN"] },
      "channel": { "enum": ["whatsapp", "telegram"] },
      "draft_text": { "type": "string" },
      "status": { "const": "draft_pending_manager_send" }
    }
  }
}
```
Restock messages are **drafts only** — a human taps send. No autonomous supplier calls.

# Sarvam Year-End Hackathon (Dec 25–30, 2026) — Final Locked Spec
## Track #5 — Resolution: Stop Procrastinating ("build an agent that gets everyday tasks done for you")
## Product: **ShiftVoice OS** — Zero-Dashboard Voice Agent That Kills Procrastinated Daily Shift Chores for Multi-Outlet Indian Restaurants

- **Registration:** Confirmed under `raghav.r@onplusone.in` (`https://luma.com/b6qvpfh5?tk=1QOSPG`)
- **Rule compliance:** Spec, schema, seed JSON, and policy rulebook only before Dec 25. Write all repo code inside the Dec 25–30 window.
- **Stealth rule:** 100% fictional 2-outlet brand (*Spice Courtyard — Indiranagar & Koramangala*), 100% dummy POS data, framed strictly as **Live Kitchen & Floor Ops**.

---

## Pre-Dec 25 Setup Checklist (from Confirmation Email)
1. **Log in to the Indus platform (required first for hackathon credits):** https://luma.link/Tzzhh7PYpJ
2. **Join the Sarvam Discord:** https://luma.link/imqfWLpFET (`#introductions`, `#find-a-teammate`, `#community-corner`, `#community-buildathons`)
3. **Explore Sarvam docs:** https://luma.link/q6Gii5jSqU
4. **Create first API key:** https://luma.link/mScXb0mHEN

---

## 10/10 Track #5 Pitch Hook — The "3 Procrastination Lies"
- **6:30 PM:** *"I'll update the stock sheet after dinner rush."* (never happens -> waiter sells an 86'd dish)
- **8:00 PM:** *"I'll call that 10-person booking back in 10 minutes."* (never happens -> ₹12,000 table walks next door)
- **11:30 PM:** *"I'll check POS vs kitchen stock and text the supplier tomorrow."* (never happens -> morning stockout)
- **Payoff:** *"Owners don't procrastinate because they're lazy — they procrastinate because software asks them to stop working and type into dashboards. We killed the dashboard: all 3 chores happen in 10 seconds of Tamil, Hindi, Kannada, or English voice."*

---

## Core 3-Loop Architecture (One Shared State Engine + One Sarvam Stack)
- **Sarvam Stack:** `saaras:v4` (STT with Tamil/Hindi/Kannada/Hinglish/Tanglish code-switching + 50 custom key terms) -> `sarvam-105b` / `sarvam-105b-conversations` (`POST /v2/chat/completions`, tool calling & structured JSON; `Sarvam-M` is deprecated) -> `bulbul:v4-flash` (natural Indian voice TTS) — or `Samvaad` directly if workspace access is granted.
- **Shared Real-Time State:** `outlets`, `tables`, `reservations`, `waitlist`, `menu_stock`, `mock_pos_sales`, `variance_alerts`, `restock_drafts`, `call_telemetry`.

### Loop 1 — Unified Ops Voice Note (Telegram Bot + Browser Mic Fallback)
- Outlet manager (or live judge) sends a 10-sec noisy Tamil/Hindi/Kannada/Hinglish voice note: *"Indiranagar rooftop full for 8 PM, Koramangala has two 6-tops free, Mutton Biryani finished, Paneer down to 3 kg."*
- `saaras:v4` + `sarvam-105b` updates live multi-outlet tables + 86'd dishes in <3 seconds, reconciles against dummy POS dish counts (8–10 hero dishes), flags a 1-line variance badge (`POS: 4 vs Physical: 0 -> Marked 86'd`), and drafts a vernacular supplier restock WhatsApp/Telegram alert when below par.

### Loop 2 — Live Diner Reservation & Negotiation Agent (60% of Build Effort)
- Inbound multilingual voice call with fast turn-taking, barge-in/interruption handling, and instant 5-second causality from Loop 1.
- **Bounded Policy Engine (OS Kernel):**
  - Peak 8 PM Indiranagar rooftop full -> offers 7:15 PM / 9:15 PM shoulder slot OR Koramangala overflow with incentive.
  - Group bookings (`8+ pax`): rooftop requires `₹1,200/head` min-spend + `₹2,000` refundable token deposit.
  - Concession ceiling: `<= 10%` on pre-fixed menu OR 1 complimentary starter (steers groups toward high-stock hero dishes, never promises 86'd items).
  - Hard guardrail: `0` violations; `>20 pax` buyout or off-policy discount after 2 counters -> `escalate_manager()` with structured brief.
- Writes confirmed/waitlisted/escalated bookings to the live board + local-language WhatsApp confirmation draft + 1-click "Table Freed -> Notify Waitlist" trigger.
- **Deliberate "Try to Break It" Demo Moment:** Caller interrupts mid-sentence in Hinglish/Tanglish, asks for the exact dish 86'd 15 seconds earlier, demands 25% off at full 8 PM -> agent holds the 10% cap (`0` violations) and closes Koramangala overflow + deposit.

### Loop 3 — Founder Spoken Brief (`bulbul:v4-flash`) + Live ROI & Engineering Telemetry
- Ask in Tamil/Hindi/English (*"How's tonight looking?"*) -> 15-sec spoken brief via `bulbul:v4-flash`.
- **Top-of-Screen Counter:** Live `"Procrastination Tax Saved Tonight"` (`₹0 -> +₹2,800 variance caught -> +₹12,000 group booking rescued = ₹14,800 Saved`) right next to `Sarvam Voice Cost: live measured ₹` (~₹3–4 custom pipeline / ~₹7 on Samvaad 2x60s blocks), p50/p95 latency, and `0` guardrail violations.

---

## 5-Day Build Sequence (Dec 25–30)
- **Day 1 (Dec 25):** Confirm Discord rubric + Sarvam API/Samvaad access. Build unified state DB + dummy POS feed + Loop 1 (Telegram + mic fallback) + Loop 3 (Founder spoken brief).
- **Days 2–3 (Dec 26–27):** Build & stress-test Loop 2 (live multilingual negotiation, barge-in, code-switching, `0` guardrail violations, cross-outlet overflow).
- **Day 4 (Dec 28):** Observer Command UI + live `"Procrastination Tax Saved Tonight"` & latency/pulse-cost strip.
- **Day 5 (Dec 29–30):** Rehearse & record 90-second Domino Demo, polish pitch with Typesafe Ai, submit before Dec 30 close.

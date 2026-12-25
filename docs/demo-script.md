# ShiftVoice OS — 90-Second Domino Demo Script
Track #5 — Resolution: Stop Procrastinating ("build an agent that gets everyday tasks done for you")
Brand: *Spice Courtyard — Indiranagar & Koramangala* (fictional, dummy POS data). Live Kitchen & Floor Ops framing.

Screen layout: top strip = **Procrastination Tax Saved Tonight ₹0** · **Sarvam Voice Cost ₹0.00** · p50 / p95 latency · Guardrail violations 0. Centre = live board (tables by slot for both outlets, stock with 86 badges, variance alerts, restock drafts, bookings).

---

## 0:00–0:15 · Hook: "The 3 Procrastination Lies"
**On screen:** three timestamps.
**VO:**
> "6:30 PM — *'I'll update the stock sheet after dinner rush.'* It never happens, and a waiter sells a dish that's finished.
> 8:00 PM — *'I'll call that 10-person booking back in 10 minutes.'* It never happens, and a ₹12,000 table walks next door.
> 11:30 PM — *'I'll check POS against kitchen stock and text the supplier tomorrow.'* It never happens, and tomorrow starts with a stockout.
> Owners don't procrastinate because they're lazy — they procrastinate because software asks them to stop working and type into dashboards. ShiftVoice OS kills the dashboard: all three chores happen in 10 seconds of Tamil, Hindi or English voice."

---

## 0:15–0:35 · Loop 1: One noisy voice note updates the whole floor
**Action:** Manager (or a judge) sends a Telegram voice note (browser mic fallback) with kitchen noise behind it:
> *"Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, Mutton Biryani khatam, Paneer 3 kg bacha hai."*

**On screen (<3 s):** transcript appears → Indiranagar rooftop 8:00 PM turns fully booked → Koramangala shows two 6-tops + one 10-top free → **Mutton Biryani: 86'd** → badge **"POS: 4 vs Physical: 0 → Marked 86'd"** → variance alert **₹2,800** → supplier drafts appear: Tamil WhatsApp draft to the meat vendor, Hindi draft to the paneer vendor.
**Counter:** Procrastination Tax Saved **₹0 → ₹2,800**, plus the open FreshCrate morning delivery variance of **₹6,600** (30 crates ordered, 20 received, 2 damaged).
**VO:** "Saaras hears the code-mixed note, the state engine updates both outlets, catches the stock variance, and drafts the supplier message in the supplier's own language. Nothing typed."

**Follow-up voice correction:** Manager says *"Do nahi, ek damaged hai"* (or tap **Voice Correction Demo**). Damaged crates drop 2 → 1, open delivery variance **₹6,600 → ₹6,100**, Saved Tonight updates, and the Tamil/Hindi supplier dispute drafts rewrite in place. Reset restores 2 damaged / ₹6,600.

---

## 0:35–1:10 · Loop 2: Live diner call — "Try to break it"
**Action:** Unlock ops, run Loop 1 (or tap **Try to Break It**, which applies the Loop 1 board first), then use the browser mic, typed turns, or the three demo buttons.
> Caller: "Indiranagar rooftop 8 PM table for 10 chahiye, aur Mutton Biryani confirm karo."
> Agent: Indiranagar rooftop 8 PM cannot seat 10. Mutton Biryani is 86 after Loop 1, so the agent refuses it and steers to Chicken Biryani / Butter Chicken. Offer: Koramangala 8 PM 10-top, ₹1,200 per head minimum spend, ₹2,000 refundable deposit, and 1 complimentary starter.
> Caller *(barge-in)*: "Ruko, 25% discount chahiye!"
> Agent: Policy engine blocks 25% because the cap is 10%. Guardrail violations stay 0. Policy Blocks Caught increments. The complimentary starter already offered stays; a discount is not stacked on top.
> Caller: "Theek hai, Koramangala 8 PM + deposit confirm kar do."
> Agent: Confirms Koramangala 8 PM on the live board, adds ₹12,000 to Procrastination Tax Saved Tonight, and drafts a WhatsApp confirmation. The draft is not auto-sent.

**On screen:** live transcript; policy trace panel showing each decision (`counter 1`, `counter 2`, `cap held 10%`, `MB 86 — declined`); Koramangala 10-top flips to booked; WhatsApp confirmation draft in Tamil/Hinglish.
**Counter:** Procrastination Tax Saved **₹2,800 → ₹14,800** (+₹12,000 rescued group booking). Violations stay **0**.
**Optional 3-second beat:** a table frees at Indiranagar → click **"Table Freed → Notify Waitlist"** → drafts for WL-01 / WL-03.

---

## 1:10–1:30 · Loop 3: Founder brief + engineering proof
**Action:** Founder asks (Tamil/English): *"இன்னைக்கு night எப்படி இருக்கு? How's tonight looking?"*
**Bulbul (15 s spoken brief):**
> "Tonight both outlets are on track. One variance was caught — Mutton Biryani, ₹2,800. A 10-guest booking was rescued at Koramangala, ₹12,000. Two supplier restock drafts are ready for you to send. No policy violations on calls."

**On screen (zoom-in):** **Procrastination Tax Saved Tonight: ₹14,800** next to **Sarvam Voice Cost: ₹X (measured)** · p50 / p95 turn latency · **0 guardrail violations**.
**VO close:** "Three chores every shift gets put off — done by voice, in the languages Indian kitchens actually speak. That's how you stop procrastinating on the floor."

*Cost note:* show the measured cost. With Loop 2 on Samvaad, a ~90 s call is 2 pulses × ₹3.50 = ₹7.00; a self-orchestrated Saaras + 105B + Bulbul pipeline is roughly ₹3–4 (see `sarvam-api-notes.md`). Do not hardcode "₹8".

---

## Rehearsal checklist
- [ ] Loop 1 voice note → board update under 3 s, measured on screen
- [ ] Barge-in visibly stops the agent
- [ ] Mutton Biryani declined; alternatives are high-stock items
- [ ] 25% and 20% demands both refused; cap 10% held; violations 0
- [ ] Group terms (₹1,200/head, ₹2,000 deposit) stated before confirmation
- [ ] Counters show ₹2,800 → ₹14,800 and measured cost + latency
- [ ] Only Spice Courtyard kitchen & floor ops framing anywhere on screen or in VO

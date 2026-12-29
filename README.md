# ShiftVoice OS

**A voice-based OS for restaurants**

**Live App:** [https://shiftvoice-os.vercel.app/](https://shiftvoice-os.vercel.app/) · **Final 1:59 Demo Video (YouTube):** [https://youtu.be/VRuF0dJjAo8](https://youtu.be/VRuF0dJjAo8)

**Why calls ring in the browser:** the in-browser voice twin lets a judge try both sides of a call in one tap, with no phone number or app to set up. The voice loop runs over one WebSocket (`/shift-cover/api/live`), so WhatsApp Business and Exotel are the planned next channels, each through its own adapter.

## Track #5: Stop Procrastinating (Built for Indian Kitchens)

In a busy restaurant, procrastination is not forgetting a to-do list. It is putting off **8 phone calls in 4 languages** when a cook drops out mid-rush, waiting until after dinner to update the stock sheet, and promising verbal overtime pay that never makes it to the payroll sheet.

**ShiftVoice OS** turns 45 minutes of multilingual kitchen chaos into sub-minute voice workflows: one voice note updates the kitchen and triggers shift cover, one AI voice call negotiates cover within the owner's pay cap, and one spoken brief closes the night across **10 Indian languages + English**.

The hosted sample restaurants, **Erode Mess** and **Delhi Dhaba**, use 100% fictional staff, POS, and kitchen data. The companion app (`app.py`), which runs separately from the hosted app, adds a third sample, **Spice Courtyard**.

---

## 2-Minute Judge Quickstart

1. **Open [https://shiftvoice-os.vercel.app/](https://shiftvoice-os.vercel.app/)** to launch the light-mode Shift Cover, Kitchen, Deliveries, and Handover workspace.
2. **Use the private judge sign-in link from the Sarvam submission portal** (or open `/judges`) to pick a sample restaurant (**Erode Mess** or **Delhi Dhaba**) and sign in as **Vijay (Owner)**, **Karthik (Manager)**, or **Ramesh / Murugan (Staff)** with zero API keys required.
3. **Run the end-to-end flow:** tap **Ramesh** on a phone to report he cannot come tomorrow, answer as **Murugan** on a second tab or phone to negotiate shift cover in Tamil under Vijay's ₹1,500 pay cap, then open **Pay**, **Limits**, and **Content Studio** (`/studio`) to see the live roster, deterministic limits, and 30-second multilingual audio SOP briefs.

---

## 8 Sarvam AI Products in ShiftVoice OS

| # | Sarvam Product | Model / Endpoint | Code Location | What It Does & Verified Proof |
| --- | --- | --- | --- | --- |
| 1 | **Sarvam 105B** | `sarvam-105b`, `sarvam-105b-conversations` | `shiftvoice/sarvam.py`, `shiftvoice/policy.py`, `bot/agent.py` | Structured floor extraction with mid-note undo, plus bilingual diner & shift-cover negotiation phrased strictly inside deterministic policy caps |
| 2 | **Saaras** | `saaras:v4` (`POST /speech-to-text`) | `shiftvoice/sarvam.py`, `bot/speech.py`, `bot/live.py` | Hinglish, Tanglish, and regional Indian voice transcription from browser mic and live voice calls |
| 3 | **Bulbul** | `bulbul:v4-flash` (`POST /text-to-speech`) | `shiftvoice/sarvam.py`, `bot/speech.py`, `bot/live.py` | Streaming first-sentence voice reply (`1229 ms` verified live TTFA) with cached language-matched waiting cues only when a turn is slow |
| 4 | **Mayura / Sarvam Translate** | `mayura:v1` (`POST /translate`) | `shiftvoice/sarvam.py`, `bot/flows.py`, `bot/speech.py` | Owner messages to the whole team, plus supplier restock and delivery-dispute drafts in the companion app, across 10 Indian languages (`2638 ms` verified live) |
| 5 | **Document AI** | `sarvam-vision-v1` | `shiftvoice/stockin.py`, `shiftvoice/sarvam.py` | Kitchen delivery-slip OCR and automated stock-in (`4938 ms` verified live) |
| 6 | **Sarvam Prism** | `sarvam-prism` (`POST /v2/systemone`) | `shiftvoice/sarvam.py`, `shiftvoice/loops.py` | In the companion app: calibrated Loop 1 triage for mid-note undo, escalation, urgency, and guest impact |
| 7 | **Dictate** | `POST /v2/dictate`, reached through `/shift-cover/api/handover` (hosted) and `POST /api/dictate/handover` (companion app) | `shiftvoice/dictate.py`, `shiftvoice/sarvam.py`, `bot/kitchen.py` | Turns a floor manager's spoken shift handover in any language into short English notes for the next shift, with the team's names as vocabulary. Falls back to Saaras if Dictate is busy |
| 8 | **Token Factory** | `POST /v2/chat/completions`, `POST /v2/systemone` | `bot/speech.py`, `shiftvoice/sarvam.py` | The API that serves Sarvam 105B to every live call and Prism to the companion app's triage. Only Sarvam's own models are used, no open-weight ones |

### Two features we built ourselves on those models

The voice agent and the Content Studio are our own code. They call Sarvam's models directly and do not use Sarvam's managed Voice Agents platform or its Content Studio product.

| Feature | Where it runs | Built on | Code Location | What It Does |
| --- | --- | --- | --- | --- |
| **Voice agent** | `/shift-cover/api/live` (hosted), `POST /api/voice-agent/shift-cover` (companion app) | Saaras, `sarvam-105b-conversations`, Bulbul | `shiftvoice/shift_cover.py`, `bot/engine.py`, `bot/live.py` | Auto-calls rested staff in their native language, enforces owner overtime/pay caps deterministically, and updates the live roster + payroll sheet |
| **Content Studio** | `/shift-cover/studio` | `sarvam-105b-conversations` + `bulbul:v4-flash` | `bot/studio.py`, `web/src/lead/studio.tsx` | Turns a manager's rough notes into verified 30-second audio SOP & first-shift onboarding briefs in Tamil, Hindi, Kannada, and Telugu with number-consistency checks |

---

## Why Only Sarvam & What Makes This Original

- **Deterministic Policy Kernel, Not Prompt-Only Guardrails:** In `shiftvoice/policy.py` and `bot/engine.py`, Python code decides every table hold, 86 refusal, overtime cap, and concession (`MAX_DISCOUNT_PCT = 10`, owner-locked shift pay limits, rest hours, and blackout days). The LLM only phrases the approved decision, keeping **guardrail violations at `0`**.
- **Built for Code-Mixed Indian Kitchens:** Restaurant teams do not speak textbook English or single-script Hindi. ShiftVoice combines `saaras:v4` transcription, domain key-term normalization (`shiftvoice/normalize.py`), and mid-note undo-and-replace (`shiftvoice/corrections.py`) so a cook saying *"Butter chicken 86... nahi ruko, mutton biryani 86 karo"* commits `1 action · 1 superseded · 0 duplicates`.
- **10 Indian Languages + English:** `hi-IN` (Hindi), `ta-IN` (Tamil), `kn-IN` (Kannada), `te-IN` (Telugu), `ml-IN` (Malayalam), `mr-IN` (Marathi), `gu-IN` (Gujarati), `bn-IN` (Bengali), `pa-IN` (Punjabi), `od-IN` (Odia), plus `en-IN`.

---

## Architecture

```mermaid
flowchart LR
  mic[Browser mic on phone or laptop] --> stt[Saaras saaras:v4]
  stt --> norm[Domain key-term normalize]
  norm --> undo[Mid-note undo and replace]
  undo --> prism[Sarvam Prism triage, companion app]
  undo --> kernel[Deterministic policy & shift-cover kernel]
  kernel --> board[(Shared Postgres / SQLite state)]
  kernel --> llm[Sarvam 105B conversations stream]
  llm --> tts[Bulbul bulbul:v4-flash first sentence]
  board --> studio[Content Studio 30s audio briefs]
  studio --> writer[Sarvam 105B conversations writes and translates]
  writer --> tts
  board --> translate[Mayura team messages and supplier drafts]
  slip[Kitchen delivery slip] --> docai[Document AI sarvam-vision-v1]
  docai --> board
  board --> feed[Live causality feed & payroll CSV]
```

---

## Verified Metrics

| Metric | Result |
| --- | --- |
| Live Bulbul TTFA | `1229 ms` verified live; waiting cue plays only if a reply exceeds `2.0s` |
| Live Mayura / Document AI | `2638 ms` translation · `4938 ms` delivery-slip OCR. Crumpled handwritten Erode sample bill lists Paneer `20 kg`, Mutton `12 kg`, Basmati Rice `25 kg` |
| Guardrail violations | `0` (enforced in `shiftvoice/policy.py` and `bot/engine.py`) |
| Test suite | `258` passed (`python3 -m pytest tests`), plus `234` runs of the hosted app's tests on Postgres (`tests.test_hosted`) |
| Hosted backend | `/healthz` `200 OK` on Vercel + Postgres |

---

## Routes

| Path | What Opens |
| --- | --- |
| `/` | Light-mode Shift Cover, Kitchen, Deliveries, and Handover workspace |
| `/judges` | Sample sign-ins for hosted reviewers (Erode Mess & Delhi Dhaba) |
| `/owner` | Owner sign-in, payroll sheet, and deterministic Limits desk |
| `/manager` | Manager sign-in and floor shift desk |
| `/staff` | Staff sign-in and multilingual voice phone |
| `/studio` | Content Studio 30-second multilingual audio SOP & onboarding briefs |

---

## Local Setup

```bash
python3 -m pip install -r requirements.txt
python3 -m pytest tests
python3 app.py            # http://127.0.0.1:8765
```

| Variable | Required | Purpose |
| --- | --- | --- |
| `SARVAM_API_KEY` | For live Sarvam calls | Enables live Saaras, Sarvam 105B, Bulbul, Mayura, Prism, and Document AI |
| `SHIFTVOICE_PASSCODE` | For Judge Mode | Unlocks live actions, paid Sarvam calls, and `POST /api/reset` |
| `DATABASE_URL` | Published host | Shared Postgres state |

---

## Repository Layout

- `app.py`: Flask server, Judge Mode passcode gate, rate limits, admin reset
- `bot/` & `web/`: Unified light-mode Shift Cover workspace, live voice engine (`bot/live.py`, `bot/engine.py`), and Content Studio (`bot/studio.py`)
- `shiftvoice/policy.py`: Deterministic Loop 2 policy kernel and streaming turns
- `shiftvoice/shift_cover.py`: Shift Cover Auto-Caller and owner-limit guardrails
- `shiftvoice/corrections.py` & `shiftvoice/normalize.py`: Mid-note undo-and-replace and post-STT domain normalization
- `shiftvoice/sarvam.py`: Sarvam API client (105B, Saaras, Bulbul, Mayura, Document AI, Prism)
- `shiftvoice/dictate.py`: Dictate Shift Handover
- `shiftvoice/loops.py`: Loop 1 kitchen extraction and Loop 3 owner brief

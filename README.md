# ShiftVoice OS

**Live Demo: [https://shiftvoice-os.vercel.app/](https://shiftvoice-os.vercel.app/)**

**Demo Video (90s):** [Watch the 90-second Domino Demo (MP4)](https://github.com/raghavraja5-ops/Shiftvoice_ops/releases/download/v0.2-demo/shiftvoice-domino-demo-90s.mp4) · [X demo post](https://x.com/raghav_raja_/status/2136412587856474204)

![ShiftVoice OS 15s Domino Demo](docs/demo.gif)

One voice note updates the kitchen, one diner call rescues the table, and the owner hears tonight’s brief before the rush is over.

ShiftVoice OS is one multi-outlet voice platform. The sample outlets are **Erode Mess**, **Delhi Dhaba**, and **Spice Courtyard** (Indiranagar and Koramangala). All three are 100% fictional, with dummy POS and kitchen data only.

## Routes

| Path | What opens |
| --- | --- |
| `/` | Redirects to `/shift-cover`, the unified Shift Cover, Kitchen, Deliveries, and Handover console |
| `/shift-cover` | Unified light-mode console for the sample restaurants |
| `/shift-cover/judges` | Sample sign-ins for the two hosted restaurants |
| `/shift-cover/owner` | Owner sign-in and desk |
| `/shift-cover/manager` | Manager sign-in and desk |
| `/shift-cover/staff` | Staff sign-in and phone |
| `/console` | Full multi-outlet ops board |

## 8 Live Sarvam AI Products

| Product | Model | What it does in ShiftVoice OS |
| --- | --- | --- |
| **Sarvam 105B** | `sarvam-105b`, `sarvam-105b-conversations` | Loop 1 structured floor extraction with multilingual mid-note undo, plus Loop 2 bilingual diner negotiation and deterministic policy guardrails |
| **Saaras** | `saaras:v4` | Hinglish, Tanglish, and regional Indian voice-note transcription from the browser mic and live Telegram `@shiftvoice_ops_bot` |
| **Bulbul** | `bulbul:v4-flash` | Streaming voice reply (`1229 ms` verified live TTFA) |
| **Mayura / Sarvam Translate** | `mayura:v1` | Live supplier restock and delivery-dispute translation (`2638 ms` verified live) |
| **Document AI** | `sarvam-vision-v1` | Kitchen delivery-slip OCR and automated stock-in (`4938 ms` verified live) |
| **Sarvam Prism** | `sarvam-prism` via Decisions API `POST /v2/systemone` | Calibrated Loop 1 triage for mid-note undo, Telegram escalation, urgency, and guest impact |
| **Sarvam Voice Agents** | `POST /api/voice-agent/shift-cover` calling `saaras:v4` `POST /speech-to-text`, `sarvam-105b-conversations` `POST /v2/chat/completions`, `bulbul:v4-flash` `POST /text-to-speech`, and `mayura:v1` `POST /translate` | Shift Cover Auto-Caller: calls rested staff in their language, keeps extra pay inside owner limits, and updates the schedule |
| **Dictate** | `saaras:v4` via `POST /api/dictate/handover` | Dictate Shift Handover: turns a floor-manager voice note into a structured handover log |

## 10 Indian Languages + English

The language selector on the board and `GET /api/languages` expose these working languages:

1. Hindi (`hi`)
2. Tamil (`ta`)
3. Kannada (`kn`)
4. Telugu (`te`)
5. Malayalam (`ml`)
6. Marathi (`mr`)
7. Gujarati (`gu`)
8. Bengali (`bn`)
9. Punjabi (`pa`)
10. Odia (`od`)

English (`en-IN`) is also supported.

| Code | Language | Script |
| --- | --- | --- |
| `hi-IN` | Hindi | Devanagari |
| `ta-IN` | Tamil | Tamil |
| `kn-IN` | Kannada | Kannada |
| `te-IN` | Telugu | Telugu |
| `ml-IN` | Malayalam | Malayalam |
| `mr-IN` | Marathi | Devanagari |
| `gu-IN` | Gujarati | Gujarati |
| `bn-IN` | Bengali | Bengali |
| `pa-IN` | Punjabi | Gurmukhi |
| `od-IN` | Odia | Odia |
| `en-IN` | English | Latin |

Language catalog: [`GET /api/languages`](https://shiftvoice-os.vercel.app/api/languages)

## Verified live metrics

| Metric | Result |
| --- | --- |
| Streaming TTFA | First sentence streams as soon as it is ready. A cached language-matched acknowledgement starts the live turn without an extra Bulbul call. |
| Guardrail violations | `0` |
| Pytest | `219/219` passing |
| Live Telegram webhook | `@shiftvoice_ops_bot` |

## The 90-second domino

1. **Lie 1: Kitchen.** “I’ll update the stock sheet after dinner rush.” Loop 1 takes a Hinglish/Tanglish voice note, marks the named dish 86, and can undo a mid-note correction without writing the same stock row twice.
2. **Lie 2: Floor.** “I’ll call that 10-person booking back.” Loop 2 reads the live board, refuses the 86’d dish, blocks a 25% discount, and books Koramangala KOR-R4. The rescued table is worth ₹12,000.
3. **Lie 3: Close.** “I’ll check the vendor receipt tomorrow.” Loop 3 speaks the owner brief. The FreshCrate morning check and “Do nahi, ek damaged hai” correction sit in the vendor tab.

## Two ways to try the board

**Interactive Sandbox Mode (Zero-Passcode).** Anyone can open the public board and run the 60-second guided demo, Loop 1 kitchen notes, Prism triage replay, Loop 2 table rescue, Document AI scan replay, 10-language translation replay, and **Simulate: Ramesh can't come tomorrow** in the browser. These sandbox actions update local board state only. They are labeled Sandbox Replay and do not call paid Sarvam APIs or write the shared server snapshot. **Reset Sandbox** restores the local board.

**Live Sarvam Mode (passcode-gated).** Enter `SHIFTVOICE_PASSCODE` once with **Unlock Live Sarvam Mode**. Live kitchen notes, diner calls, scans, translations, Prism triage, the guided demo, Telegram alerts, and admin reset then call the real backend.

## Architecture

```mermaid
flowchart LR
  mic[Browser mic or Telegram] --> stt[Saaras saaras:v4]
  stt --> norm[Domain key-term normalize]
  norm --> undo[Mid-note undo and replace]
  undo --> loop1[Loop 1 state engine]
  undo --> loop2[Loop 2 policy kernel]
  loop1 --> board[(Shared SQLite / Postgres snapshot)]
  loop2 --> board
  loop2 --> phrase[Sarvam 105B conversations stream]
  phrase --> tts[Bulbul bulbul:v4-flash first sentence]
  board --> loop3[Loop 3 owner brief]
  loop3 --> tts
  loop1 --> translate[Mayura / Sarvam Translate]
  slip[Kitchen delivery slip] --> docai[Document AI sarvam-vision-v1]
  docai --> board
  board --> feed[Live causality feed]
```

The policy kernel decides the table, the 86 refusal, and every concession. The model only phrases that decision. A mid-note correction supersedes the earlier tentative action in the same turn: `1 action committed · 1 superseded · 0 duplicates`. A cancelled dish such as Butter Chicken stays available. A named hold such as Table 7 for Sharma changes one table, not the whole outlet.

## Local setup

```bash
python3 -m pip install -r requirements.txt
python3 -m pytest tests
python3 app.py            # http://127.0.0.1:8765
```

Required and optional environment variables:

| Variable | Required | Purpose |
| --- | --- | --- |
| `SARVAM_API_KEY` | For live Sarvam calls | Enables live Saaras, Sarvam 105B, Bulbul, Mayura, and Document AI |
| `SHIFTVOICE_PASSCODE` | For Judge Mode | Unlocks live actions, paid Sarvam calls, Telegram alerts, and `POST /api/reset` |
| `TELEGRAM_BOT_TOKEN` | Optional | Live Telegram webhook for `@shiftvoice_ops_bot` |
| `TELEGRAM_ALLOWED_CHAT_IDS` | Optional | Comma-separated chat IDs allowed to update the board |
| `DATABASE_URL` | Published host | Shared Postgres snapshot |

Without `SARVAM_API_KEY`, Live Sarvam Mode still uses fixture and typed demo notes after the passcode unlock. Interactive Sandbox Mode works with no passcode and records ₹0.00.

Telegram stays optional. `TELEGRAM_BOT_TOKEN` is stripped of whitespace and an accidental leading `bot` prefix. Only allowlisted chat IDs can update the board. On the published app, startup registers `https://shiftvoice-os.vercel.app/api/telegram/webhook`.

## Shared state

- Local: SQLite at `data/shiftvoice.db`, seeded from `seed-data.json`.
- Published: the same SQLite engine, with the snapshot stored in the app Postgres database.

## API

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/health` | Liveness, demo vs live Sarvam, Telegram delivery badge |
| GET | `/api/state` | Shared ops board, causality feed, TTFA, cost |
| GET | `/api/languages` | Supported Indian languages and English |
| POST | `/api/auth/unlock` | Unlock Judge Mode for this browser session |
| POST | `/api/loop1` | Kitchen voice note or text. Requires Judge Mode passcode. Rate limited. |
| POST | `/api/loop1/midnote` | Mid-note undo-and-replace demo |
| POST | `/api/loop1/correct` | FreshCrate voice correction |
| POST | `/api/loop2` | Diner turn with first-audio chunks |
| POST | `/api/loop2/stream` | SSE stream of Loop 2 audio |
| POST | `/api/loop2/barge-in` | Cancel queued audio and log BARGE-IN |
| POST | `/api/judge/guided` | 60-second Loop 1 → Loop 2 domino |
| POST | `/api/loop3` | Owner spoken brief |
| POST | `/api/restock/translate` | Translate supplier restock drafts into the chosen language |
| POST | `/api/translate` | Same translate call, shorter path |
| POST | `/api/stockin/scan` | Scan a kitchen delivery slip and update stock |
| POST | `/api/scan-slip` | Same delivery-slip scan, shorter path |
| POST | `/api/prism-triage` | Sarvam Prism decision triage for a floor note. Requires Judge Mode passcode. |
| POST | `/api/voice-agent/shift-cover` | Shift Cover Auto-Caller. Requires Judge Mode passcode. |
| GET | `/api/voice-agent/payroll.csv` | Export Payroll CSV. Requires Judge Mode passcode. |
| GET | `/` | Redirects to the unified Shift Cover console |
| GET | `/console` | Full multi-outlet ops board |
| GET | `/shift-cover` | Unified Shift Cover, Kitchen, Deliveries, and Handover console |
| POST | `/api/dictate/handover` | Dictate Shift Handover. Live mode requires Judge Mode passcode. Sandbox replay stays open. |
| GET | `/api/live` | Live Shift Cover voice socket. Requires Judge Mode passcode. |
| POST | `/api/reset` | Admin reload of seed data. Requires Judge Mode passcode. |
| POST | `/api/telegram/webhook` | Allowlisted Telegram updates only |

## Layout

- `app.py`: Flask server, Judge Mode passcode gate, rate limits, admin reset
- `shiftvoice/policy.py`: Loop 2 policy kernel and streaming turns
- `shiftvoice/corrections.py`: mid-note undo-and-replace
- `shiftvoice/normalize.py`: post-STT domain normalization
- `shiftvoice/loops.py`: Loop 1 and Loop 3
- `shiftvoice/sarvam.py`: Sarvam client, including Prism Decisions API
- `shiftvoice/shift_cover.py`: Shift Cover Auto-Caller and owner-limit guardrails
- `shiftvoice/dictate.py`: Dictate Shift Handover
- `bot/` and `web/`: unified Shift Cover console served at `/` and `/shift-cover`
- `shiftvoice/static/index.html`: full ops board served at `/console`
- `bot/static/ack/`: cached acknowledgement clips for live voice turns

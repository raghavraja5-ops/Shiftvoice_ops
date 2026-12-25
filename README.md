# ShiftVoice OS

One voice note updates the kitchen, one diner call rescues the table, and the owner hears tonight’s brief before the rush is over.

Live app: https://shiftvoice-os.apps.grok.bot

Brand: Spice Courtyard — Indiranagar & Koramangala (fictional). Dummy POS data only. Live Kitchen & Floor Ops.

## The 90-second domino

1. **Lie 1 — Kitchen.** “I’ll update the stock sheet after dinner rush.” Loop 1 takes a Hinglish/Tanglish voice note, marks Mutton Biryani 86, and can undo a mid-note correction without writing the same stock row twice.
2. **Lie 2 — Floor.** “I’ll call that 10-person booking back.” Loop 2 reads the live board, refuses the 86’d dish, blocks a 25% discount, and books Koramangala KOR-R4. The rescued table is worth ₹12,000.
3. **Lie 3 — Close.** “I’ll check the vendor receipt tomorrow.” Loop 3 speaks the owner brief. The FreshCrate morning check and “Do nahi, ek damaged hai” correction sit in the vendor tab.

Judges can tap **Judge 60-Second Guided Mode**. Admin reset stays behind `SHIFTVOICE_PASSCODE`.

## Architecture

```mermaid
flowchart LR
  mic[Browser mic or Telegram] --> stt[saaras:v4]
  stt --> norm[Domain key-term normalize]
  norm --> undo[Mid-note undo and replace]
  undo --> loop1[Loop 1 state engine]
  undo --> loop2[Loop 2 policy kernel]
  loop1 --> board[(Shared SQLite / Postgres snapshot)]
  loop2 --> board
  loop2 --> phrase[sarvam-105b-conversations stream]
  phrase --> tts[bulbul:v4-flash first sentence]
  board --> loop3[Loop 3 owner brief]
  loop3 --> tts
  board --> feed[Live causality feed]
```

The policy kernel decides the table, the 86 refusal, and every concession. The model only phrases that decision. A mid-note correction supersedes the earlier tentative action in the same turn: `1 action committed · 1 superseded · 0 duplicates`.

## Why Sarvam's stack

- `saaras:v4` hears Hinglish and Tanglish code-switching, with restaurant key terms such as Indiranagar, Koramangala, 6-top, 10-top, Mutton Biryani, and KOR-R4.
- `sarvam-105b` extracts Loop 1 updates. `sarvam-105b-conversations` streams Loop 2 phrasing sentence by sentence.
- `bulbul:v4-flash` speaks the first sentence as soon as it is ready, so time-to-first-audio is measured on the engineering strip.
- The board shows measured ₹ cost per shift from actual token, audio-second, and character usage. Demo mode records ₹0.00 when `SARVAM_API_KEY` is unset.

## Run locally

```bash
python3 -m pip install -r requirements.txt
python3 app.py            # http://127.0.0.1:8765
```

Judge actions are open and rate limited per IP and session. Paid live Sarvam audio has a tighter limit. `POST /api/reset` stays locked until `SHIFTVOICE_PASSCODE` is set and the admin unlocks.

Without `SARVAM_API_KEY`, fixture buttons and typed demo notes still update the board.

Telegram stays optional. Only chat IDs in `TELEGRAM_ALLOWED_CHAT_IDS` can update the board. When the bot token and allowlist are both set, the board shows **Telegram: ready**, and a kitchen or booking update is sent only to those chats. After a successful send the badge shows **Sent via Telegram**. Otherwise the badge stays **Draft / Local Mode**. On the published app, startup registers `https://shiftvoice-os.apps.grok.bot/api/telegram/webhook`.

## Shared state

- Local: SQLite at `data/shiftvoice.db`, seeded from `seed-data.json`.
- Published: the same SQLite engine, with the snapshot stored in the app Postgres database.

## API

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/health` | Liveness, demo vs live Sarvam, Telegram delivery badge |
| GET | `/api/state` | Shared ops board, causality feed, TTFA, cost |
| POST | `/api/loop1` | Kitchen voice note or text. Rate limited. |
| POST | `/api/loop1/midnote` | Mid-note undo-and-replace demo |
| POST | `/api/loop1/correct` | FreshCrate voice correction |
| POST | `/api/loop2` | Diner turn with first-audio chunks |
| POST | `/api/loop2/stream` | SSE stream of Loop 2 audio |
| POST | `/api/loop2/barge-in` | Cancel queued audio and log BARGE-IN |
| POST | `/api/judge/guided` | 60-second Loop 1 → Loop 2 domino |
| POST | `/api/loop3` | Owner spoken brief |
| POST | `/api/reset` | Admin reload of seed data. Requires passcode. |
| POST | `/api/telegram/webhook` | Allowlisted Telegram updates only |

## Layout

- `app.py` — Flask server, judge rate limits, admin reset
- `shiftvoice/policy.py` — Loop 2 policy kernel and streaming turns
- `shiftvoice/corrections.py` — mid-note undo-and-replace
- `shiftvoice/normalize.py` — post-STT domain normalization
- `shiftvoice/loops.py` — Loop 1 and Loop 3
- `shiftvoice/static/index.html` — voice-first causality board

# ShiftVoice OS — Spice Courtyard Kitchen & Floor Ops

Live Kitchen & Floor Ops for **Spice Courtyard — Indiranagar & Koramangala** (fictional). Dummy POS data only.

Loop 1 takes a manager voice note (browser mic or Telegram), updates tables and kitchen stock, and runs the FreshCrate morning receiving check. Loop 3 speaks a founder brief. Loop 2 (live diner calls) is not in this Day 1 drop.

## 3-step local setup

1. Export the Sarvam key (required for live mic / Loop 3; the seeded Loop 1 demo note and FreshCrate correction also run from typed text):

```bash
export SARVAM_API_KEY=your_sarvam_key
```

2. Optional Telegram bot. Unknown chats stay pending until approved.

```bash
export TELEGRAM_BOT_TOKEN=your_bot_token          # optional
export TELEGRAM_ALLOWED_CHAT_IDS=123456789        # optional comma-separated allowlist
export TELEGRAM_WEBHOOK_URL=https://your.host/api/telegram/webhook   # optional; otherwise local polling
export TELEGRAM_WEBHOOK_SECRET=optional_secret    # optional
```

3. Start the server (Python stdlib only; `ffmpeg`/`ffprobe` used for audio duration):

```bash
python3 server.py            # http://127.0.0.1:8765
```

Open http://127.0.0.1:8765. Use **Reset to seed state**, then **1-click: Do nahi, ek damaged hai** to recalculate the FreshCrate morning check.

## FreshCrate morning check (Loop 1)

Seeded kitchen receiving check:

- 30 crates ordered / 20 received / 2 damaged / ₹6,600 variance
- Saying or typing `Do nahi, ek damaged hai`, or clicking the 1-click demo button, recalculates damaged crates **2 → 1** and variance **₹6,600 → ₹6,100**
- The board shows a Before → After banner, updates Saved Tonight, rewrites the Tamil and Hindi supplier dispute drafts, and logs the audit line
- `POST /api/reset` restores 30 / 20 / 2 / ₹6,600

Variance math: 10 short crates × ₹560 + damaged crates × ₹500.

## What is here

- `state.py` — shared SQLite state (`data/shiftvoice.db`) seeded from `seed-data.json`
- `sarvam.py` — Sarvam client (stdlib). Reads `SARVAM_API_KEY`; never logs it
- `loops.py` — Loop 1 (ops note + FreshCrate correction) and Loop 3 (spoken brief)
- `server.py` — HTTP server, ops board, Telegram webhook + allowlist
- `static/index.html` — kitchen & floor ops board
- `fixtures/` — demo audio for Loop 1 and Loop 3

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness, Sarvam key present, Telegram status |
| GET | `/api/state` | Full ops board snapshot, including FreshCrate check |
| GET | `/api/pos` | Dummy POS lines and recent feed |
| POST | `/api/reset` | Restore seed state, including FreshCrate 30/20/2/₹6,600 |
| POST | `/api/loop1` | Multipart `audio` or JSON `{"transcript":"..."}`. Correction phrase recalculates damaged crates |
| POST | `/api/loop3` | Multipart `audio` or JSON `{"question":"..."}` → brief text + base64 wav |
| POST | `/api/sarvam/ping` | Sarvam connectivity check |
| POST | `/api/telegram/webhook` | Telegram update handler with approved-chat allowlist |
| GET | `/api/telegram/pending` | Chats waiting for manager approval |
| GET | `/api/telegram/chats` | All recorded Telegram chats |
| POST | `/api/telegram/approve` | JSON `{"chat_id":"..."}` approve a pending chat |
| POST | `/api/telegram/reject` | JSON `{"chat_id":"..."}` reject a pending chat |

Examples:

```bash
curl -s localhost:8765/api/health
curl -s localhost:8765/api/state
curl -X POST localhost:8765/api/reset
curl -X POST localhost:8765/api/loop1 -H 'Content-Type: application/json' \
  -d '{"transcript":"Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, Mutton Biryani khatam, Paneer 3 kg bacha hai."}'
curl -X POST localhost:8765/api/loop1 -H 'Content-Type: application/json' \
  -d '{"transcript":"Do nahi, ek damaged hai"}'
```

Telegram webhook (after the bot token is set):

```bash
curl -X POST localhost:8765/api/telegram/webhook -H 'Content-Type: application/json' \
  -d '{"update_id":1,"message":{"chat":{"id":999,"first_name":"Judge"},"text":"Do nahi, ek damaged hai"}}'
curl localhost:8765/api/telegram/pending
curl -X POST localhost:8765/api/telegram/approve -H 'Content-Type: application/json' -d '{"chat_id":"999"}'
```

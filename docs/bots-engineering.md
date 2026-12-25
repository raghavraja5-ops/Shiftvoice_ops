# ShiftVoice: how it's built and who can do what

**What it does:** when someone can't come to work, ShiftVoice calls the team, agrees the terms and updates the roster. Every extra shift, day off and advance goes into that person's hisaab (pay record).

The server is in `bot/`, the app is in `web/`. Neither changes nor depends on the older demo in `app.py`.

## What happens when someone can't come
1. They tell ShiftVoice by voice or tap, or say so when it calls the evening before. If nobody checks in 20 minutes after the start, the search begins by itself.
2. Code picks who can be asked: knows the station, has had enough rest, isn't working, hasn't done too many extra shifts. Fewest recent extras first, then lowest cost.
3. One phone rings at a time. The agent can offer extra pay or a different day off, inside the owner's limits.
4. The first clear yes gets the shift. The roster and the hisaab change together.
5. If nobody agrees, the manager sees who was asked and what each said, and chooses: offer more, pick someone, or run short.
6. If the person drops out later, the deal is taken back and the search starts again.

## Who can do what
| | Staff | Manager | Owner |
|---|---|---|---|
| Own shifts, own hisaab, ask for an advance | Yes | Yes | Yes |
| Everyone's shifts and staff pay | No | Own outlet | All outlets |
| Change the roster, call for cover, approve pay | No | Own outlet | All outlets |
| Add people | No | Staff at own outlet | Anyone |
| Change limits | No | No | Yes |

`access.py` holds this one table. Every tap and every spoken request goes through it on the server. The agent is only given the facts and tools its caller's role allows, so it can't reveal what it never received. Calls that staff start themselves are private to them.

## How a live call works
`browser microphone → /api/live (WebSocket) → Sarvam`

| Step | Sarvam model |
|---|---|
| Hears, in two live transcripts: the person's language and automatic detection | `saaras:v4` |
| Thinks, looks things up and acts, with tools | `sarvam-105b-conversations` |
| Speaks as soon as the first phrase is ready | `bulbul:v4-flash` |
| English for the manager | `sarvam-105b-conversations`, then `mayura:v1` if that fails |

- **It never uses fixed sentences.** Facts are read from the database before every reply.
- **It can be interrupted.** The voice stops, and only what the person actually heard is remembered.
- **Talking changes nothing by itself.** A deal is held until the next reply is a clear yes. Code decides that, checks the limits again, then saves it.
- **It can't claim what didn't happen.** Sentences such as "it's confirmed" or "I asked the manager" are checked before they're spoken.

## Code
| File | Job |
|---|---|
| `config.py` | Sample restaurant, stations, default limits, languages |
| `access.py` | Who can do what |
| `store.py` | SQLite |
| `engine.py` | Roster, cover, limits, hisaab. No AI in here |
| `agent.py` | What the agent knows, its tools, holding and saving a yes |
| `speech.py` | Sarvam: hearing, thinking, speaking |
| `live.py` | One live call: turns, interruptions, silence |
| `view.py`, `server.py` | What each role is sent, and the web addresses |

## Run it
```bash
pip install -r bot/requirements.txt
```
```bash
cd web && npm install && npm run build
```
```bash
SARVAM_API_KEY=your-key python -m bot.server
```
Tests need no key:
```bash
python -m unittest tests.test_bots
```
In production run one gunicorn worker with threads, because live calls are held in memory: `gunicorn -w 1 --threads 64 bot.wsgi:app`. Set `BOT_DB` to the database file and `BOT_URL` to the public address.

## Limits today
- Calls ring inside the web app, so it has to be open. Ringing a phone number needs a telephony provider.
- The sample restaurant's past month is made-up data.
- No restaurant has used it yet, and it hasn't been tested with kitchen noise.

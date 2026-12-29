# ShiftVoice: how it's built and who can do what

**What it does:** when someone can't come to work, ShiftVoice calls the team, agrees the terms and updates the roster. Every extra shift, day off and advance goes into that person's pay record.

The server is in `bot/`, the app is in `web/`. Neither changes nor depends on the older demo in `app.py`.

## What happens when someone can't come
1. They tell ShiftVoice by voice or tap, or say so when it calls the evening before. If nobody checks in 20 minutes after the start, the search begins by itself.
2. Code picks who can be asked: knows the station, has had enough rest, isn't working, hasn't done too many extra shifts. People with no shifts that week come first, then fewest recent extras, then lowest cost.
3. One phone rings at a time. The agent can offer extra pay or a different day off, inside the owner's limits.
4. The first clear yes gets the shift. The roster and the pay record change together.
5. If nobody agrees, the manager sees who was asked and what each said, and chooses: offer more, pick someone, or run short.
6. If the person drops out later, the deal is taken back and the search starts again.

## Who can do what
| | Staff | Manager | Owner |
|---|---|---|---|
| Own shifts, own pay, ask for an advance | Yes | Yes | Yes |
| Everyone's shifts and staff pay | No | Own outlet | All outlets |
| Change the roster, call for cover, approve pay | No | Own outlet | All outlets |
| Say what's finished, or what a supplier brought | Own outlet | Own outlet | All outlets |
| See the kitchen, supplier claims and messages | No | Own outlet | All outlets |
| Leave and read handover notes | No | Own outlet | All outlets |
| Add people | No | Staff at own outlet | Anyone |
| Change limits and station hours | No | Asks the owner | Yes |
| Change one person's shift time | No | Own outlet | All outlets |
| Read calls about a shift | No | Own outlet | All outlets |
| Read calls people start themselves | No | Only their own | Everyone's |

`access.py` holds this one table. Every tap and every spoken request goes through it on the server. The agent is only given the facts and tools its caller's role allows, so it can't reveal what it never received. Every call shows the person on it who can read it.

## What a call knows about other calls
- Each call starts from the live roster, pay and limits. Nothing is copied from one phone to another, so everyone hears the same facts.
- A second call to the same person within two days carries on from what they said before.
- What one staff member says is never repeated to another. They only learn what they need, such as "Ramesh can't come".
- The manager and the owner get the outcome and the reason, and can ask "what did Murugan say?". `what_was_said` checks the same rule as the Calls page.

## How a call begins
The first line is written in code (`HELLO` in `config.py`): the restaurant's name, then who asked for the call or whose outlet it's for. The model adds the reason. It never calls itself an assistant or AI. If someone asks outright whether it's a person, it says it's an automatic call.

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
- **Talking changes nothing by itself.** A deal is held until the next reply is a clear yes. Code decides that, checks the limits again, then saves it. A clear yes to a shift is also set up by code, so it can't be lost if the model forgets.
- **It can't claim what didn't happen.** Sentences such as "it's confirmed" or "I asked the manager" are checked before they're spoken.

## Language
- The transcript in the person's own language is trusted. The call changes language only for a clear sentence in another one, or when they ask. "Thanks", "okay" and "bye" never change it.
- A reply in the wrong language or script is held before it's spoken, written again, and translated if it's still wrong.
- Words that make no sense on the call are ignored, not passed to the manager.
- Once a call has settled in a language, one sentence in another doesn't move it, because that is often someone else in the room. Two in a row do, and so does asking.

## When the words aren't clear
These rules are in code (`speech.py`, `live.py`), and each has a test taken from a real call that went wrong.
- **Paused mid-sentence** ("his name…"): it waits 1.1 seconds for the rest before answering.
- **A stray sound** written down as one letter is never an answer. If something had been asked, it asks again.
- **Two hearings that disagree** are both kept. The second is used only if the first makes no sense.
- **Its own voice** picked up by the microphone is dropped.
- **"No, thanks" after "anything else?"** ends the call.
- **It can't act or hang up before the person has spoken.**
- The record shows each reply once, and only as far as it was heard. English lines are translated with the lines before them.

## Changing things by voice
Every limit on the Limits page can be changed by voice, with the same checks as the page.
1. The agent says what the change would mean, such as how many shifts move.
2. The owner's yes saves it. A manager's yes sends it to the owner, who agrees on Home or by voice.
3. A change that would cut someone's rest below the limit is refused.

Adding a person fills a form as they speak: name, role, station, outlet, language, monthly pay. Only details they actually said go in. A job, a name or an outlet is never guessed from an answer to something else. Everything is read back, and "no, 21,000" corrects it before anything is saved. The agent says so if the pay is far from what others at that station get.

By voice, a manager can also have one person called to check they're coming, ask what everyone is owed, and take someone off the team.

## The kitchen and deliveries
The counting, restock, delivery and slip rules are the ones in `shiftvoice/`, used as they are. `kitchen.py` connects them:
- Each outlet has its own board, a small SQLite file in `<BOT_DB>-kitchen/`. The original app keeps its one shared board and doesn't change.
- "Chicken biryani is finished" is saved at once by voice, because it's easy to undo. "No, I meant mutton" puts the first dish back.
- When something runs low, the order message is written and put into the supplier's language. A person always sends it.
- "One damaged, not two" recalculates the claim and its Tamil and Hindi messages.
- A slip photo is read by Sarvam Document AI and added to the stock. The same photo counts once.
- **Handover** turns a spoken note, up to 28 seconds in any language, into a few English lines for the next shift through Sarvam Dictate (`shiftvoice/dictate.py`). "Try a sample note" costs nothing.
- Staff can report, but they never hear or see supplier money.
- The boards start from sample stock and sample bills. A real restaurant needs its own dishes, suppliers and billing connected.

## A new person's phone
1. Adding someone, by form or by voice, brings up their sign-in code. It works once, for a day.
2. Scanning it or opening the link signs their phone in. The iPad shows that they're signed in.
3. In `/demo` they're in the iPhone list at once. Copying the link, or scanning it on a real phone, opens the drawn iPhone as them (`POST /api/demo/phone`, only for someone allowed to add that person).
4. Their pay counts from the day they joined. With no shifts yet, they're called first when a shift at their station opens.

## Code
| File | Job |
|---|---|
| `config.py` | The two sample restaurants, stations, default limits, languages |
| `access.py` | Who can do what |
| `store.py` | SQLite |
| `engine.py` | Roster, cover, limits, pay. No AI in here |
| `agent.py` | What the agent knows, its tools, holding and saving a yes |
| `kitchen.py` | Connects the kitchen and delivery rules in `shiftvoice/` |
| `speech.py` | Sarvam: hearing, thinking, speaking |
| `live.py` | One live call: turns, interruptions, silence |
| `studio.py` | Content Studio: turns a manager's words into a brief of about 30 seconds in five languages, checks it, records it and sends it |
| `view.py`, `server.py` | What each role is sent, and the web addresses |

## The sample restaurants and the demo
- **Erode Mess**: everyone speaks Tamil. **Delhi Dhaba**: Hindi, Tamil, Telugu and Kannada, and the three people who can cover the tandoor each speak a different one.
- The intro (`web/src/demo/intro.tsx`) shows once on the first visit, and at `/intro` after that. Its voices are recordings of `bulbul:v4-flash`.
- `/demo` shows the owner's or manager's iPad and a staff iPhone side by side. Both are the real app. The line above them reads the live state and says what to do next. On a phone it shows one at a time.

## Where it runs
The built app asks for everything under `/shift-cover`, so one build works in both places:
| Command | What it serves |
|---|---|
| `python -m bot.server` | This app by itself. `/` leads to it. Live voice needs `BOT_OPEN=1` or the passcode |
| `python -m bot.site` | The main board at `/` and this app at `/shift-cover`, live calls included |
| `python app.py` | The main board and this app's screens. Live calls can't connect, because `app.py` forwards ordinary requests only |

`SHIFTVOICE_PASSCODE` locks everything that costs money: live calls, recorded notes, slip photos and adding people. Someone who unlocked the main board can use them here too. `BOT_OPEN=1` removes that lock, so only set it where the daily caps (`BOT_CAP_DAY`, `BOT_CAP_WS`, `BOT_CAP_IP`) are enough.

Content Studio has its own daily cap, `BOT_CAP_STUDIO` (60 unless set), so briefs can't use up the calls and calls can't use up the briefs. One credit is one brief written in all five languages, one recording, or one spoken note written down. A new brief with its four recordings takes 5. One restaurant can use two thirds of the day's credits. Playing a recording again is free. The count starts again at midnight in India.

## Run it
```bash
pip install -r bot/requirements.txt
```
```bash
cd web && npm install && npm run build
```
```bash
SARVAM_API_KEY=your-key BOT_OPEN=1 python -m bot.server
```
Tests need no key:
```bash
python -m unittest tests.test_bots tests.test_real_app tests.test_studio
```
In production run one gunicorn worker with threads, because live calls are held in memory: `gunicorn -w 1 --threads 64 bot.site:app`, or `bot.wsgi:app` for this app alone. Set `BOT_DB` to the database file and `BOT_URL` to the public address.

## Limits today
- Calls ring through the web app and its notifications. Ringing a phone number needs a telephony provider.
- Names can be misheard. They're read back and shown on screen before saving.
- The sample restaurants' past month, earlier calls included, is made-up data.
- Speech was tested with generated voices in Tamil, Hindi, Telugu and Kannada, not yet with native speakers.
- No restaurant has used it yet, and it hasn't been tested with kitchen noise.

## Content Studio
A manager types or says how a job is done, or what a new person should know. `studio.py` returns a brief in English, Tamil, Hindi, Kannada and Telugu, records it, and sends it to a station, to new people as they join, or to one person. Staff play it on their phone in their own language, with the spoken line highlighted. The manager sees who has heard it.

| Check | What happens |
|---|---|
| A number, step or "never" that was said is missing | Written again, up to three times. If it's still missing, the manager sees a note before sending |
| A number or line that nobody said | Taken out if nothing else goes with it, otherwise a note |
| "By 11", with no morning or night | The station's hours decide, and a note says so |
| Another language has a different number or name | Translated again, then marked in that language |
| Hours, check-in, who to ask in a first-shift brief | Filled in by the app from the roster, never by the model |
| The shift's hours or the manager change later | The brief is marked out of date, with one button to update it |
| Words are changed after sending | It leaves everyone's phone until it's sent again |

Writing uses `sarvam-105b-conversations`, the voices are `bulbul:v4-flash`. A recording is made once and kept in the database until its words change. The two sample restaurants each start with one brief whose recordings are in `bot/samples/briefs`.

## The shift loop, case by case

A search starts in one of three ways: someone says they can't come, the evening check finds out, or someone doesn't turn up. ShiftVoice makes the calls.

| What happens | What the code does |
|---|---|
| Said yes to the terms | Roster, pay record and phone messages change together, or not at all |
| Said no, about money | Next person; asked again if the manager raises the offer |
| Said no, any other reason | Next person; never called again about that shift |
| Didn't answer | Next person, then one more try after 2 minutes; they can also ring back from the app |
| "Call me later" | Rung again at that time, others are asked meanwhile |
| Phone busy with another call | Skipped and returned to |
| Agreed to another shift that day | Dropped from the list; checked again at the moment of saving |
| Nobody agrees | Manager: offer more, pick someone, run short. After 10 minutes the owner is told |
| Manager picks someone | That person is phoned and can refuse, unless the manager marks that they've agreed |
| Absent person can come after all | Gets the shift back if nobody has taken it, and the calls stop |
| Coverer drops out | Extra pay or day off is taken back, and the search starts again |
| Evening check, no clear answer | Second call after 10 minutes, then a card for the manager |
| Not checked in | Phoned 5 minutes after the start; replaced at 20, or 60 if they said they're on the way |
| Night | With quiet hours on, calls wait for 7 am unless the shift starts before 11 am |
| Under 2 hours of the shift left | Nobody new is called; the manager decides |
| Shift time or station changed | The old yes no longer counts; they're told and asked again |
| Person removed from the team | Their coming shifts open up |

Phone notifications use Web Push (`bot/push.py`, `web/public/sw.js`). They leave only after the change is committed. The key pair is made on first use in `push.pem`, next to the database.

## Interface rules

The tokens are in `web/src/styles.css` and the shared components in `web/src/ui/base.tsx`. Screens use those and add no sizes of their own.

- Flat: colour and hairlines separate things, never shadows.
- One typeface, Lexend Deca. Hindi, Tamil, Telugu and Kannada use Anek, because Lexend has no letters for them.
- Corners are 8, 12 or 16 px. Controls are 40 or 48 px high, and 56 px for anything that starts or runs a call. List rows are at least 64 px.
- A shift is always a block in its station's colour. Tags use green, amber, red or grey for status.
- The logo's four bars are the voice: they move with the sound on the line.

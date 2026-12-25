# ShiftVoice bots: how it's built and who can do what

**The promise:** say a dish is finished once, and nobody sells it again tonight.

The app lives in `bot/`. It doesn't change or depend on the older demo in `app.py`.

## The idea
A restaurant gets a small team of bots, each with one job. Your role decides which bots are on your team.

| Bot | Job | Who has it |
|---|---|---|
| Kitchen | Stops dishes the moment they finish | Cook, manager, owner |
| Counter | One timed task per delivery app | Counter, manager, owner |
| Orders | Finds orders that can't be cooked, offers swaps | Waiter, counter, manager, owner |
| Bookings | Answers guests, books free tables | Waiter, counter, manager, owner |
| Stores | Writes supplier orders for approval | Manager, owner |
| Munshi | Knows the night, writes the slip, takes rules | Manager, owner |

## Who can do what
The table is `PERMS` in `bot/access.py`. It's checked on the server for every tap and every spoken word.

| Action | Cook | Counter | Waiter | Manager | Owner |
|---|---|---|---|---|---|
| Say a dish is finished or back | Yes | Asks the kitchen | Asks the kitchen | Yes | Yes |
| Undo | Own, for 60 seconds | | | Yes | Yes |
| Mark a dish off Swiggy or Zomato | | Yes | | Yes | Yes |
| Swap or cancel a table's order | | | Yes | Yes | Yes |
| Swap or cancel a delivery order | | Yes | | Yes | Yes |
| See prices | | Yes | | Yes | Yes |
| Approve supplier orders | | | | Up to a limit | Yes |
| Add staff | | | | Floor staff, own outlet | Yes |
| Change rules | | | | | Yes |

- Everyone except the owner acts only at their own outlet. The outlet comes from their sign-in, not from the browser.
- What a role can't see is never sent to that phone.
- Refusals are recorded in "Who did what".
- Work goes to the nearest person first. The manager sees it after 2 minutes, the owner after 4. The owner can change both.

## One spoken sentence
1. The phone records. Sarvam `saaras:v4` turns it into text.
2. `understand.py` reads it. Simple phrases match word lists instantly. Anything else goes to `sarvam-105b-conversations`.
3. Code, not the model, decides which dish was meant. Unclear dish or unclear "not": the bot asks and changes nothing.
4. `access.py` checks the role and outlet.
5. `engine.py` records the stop and works out the rest: dishes, apps, open orders, supplier draft.
6. The reply is written by code and spoken by `bulbul:v4-flash`.

The model never decides permissions, prices, tables or stock. An answer containing a number that isn't in the facts is thrown away.

## Real and simulated
| Real | Simulated |
|---|---|
| Speech in, speech out, understanding | The restaurant, its staff, orders and suppliers |
| Roles, invites, sign-out, activity log | Swiggy and Zomato: a person taps Done, we don't connect to them |
| The chain reaction and all timings | The "Test delivery app" is our own page |
| Table availability and booking rules | No real table is booked |
| WhatsApp button opens WhatsApp with the text ready | Nothing is sent by itself |

## Running it
```bash
pip install -r bot/requirements.txt
```
```bash
SARVAM_API_KEY=your-key python -m bot.server
```
```bash
python -m unittest tests.test_bots
```
In production use one gunicorn process with threads (`gunicorn -w 1 --threads 24 bot.wsgi:app`), because the clock and the voice tickets live in memory.

Spending on the shared key is capped per day: `BOT_CAP_DAY` (all demos), `BOT_CAP_WS` (one demo), `BOT_CAP_IP` (new demos per network). Demos are deleted after 7 quiet days.

## Not done yet
- WhatsApp and Telegram messages. They would call the same `talk.turn`, so roles would apply there too.
- Editing the menu, and signing up a real restaurant.
- Hindi, Tamil and Kannada wording needs a check by native speakers.

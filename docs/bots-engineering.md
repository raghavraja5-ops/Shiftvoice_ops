# ShiftVoice: how it's built and who can do what

**The promise:** when a dish runs out, ShiftVoice helps save the order and shows the owner what it cost.

The server is in `bot/`, the app is in `web/`. Neither changes nor depends on the older demo in `app.py`.

## What happens when a dish runs out
1. The cook holds one button and says it. There are 60 seconds to undo.
2. Waiters, bookings and the online menu stop selling it straight away. The counter gets a timed task for Swiggy and Zomato.
3. A customer whose order has that dish chooses on their own phone: another dish, remove it, or cancel. Swiggy and Zomato customers are handled by the counter.
4. If nobody has answered in 2 minutes the manager is asked too, then the owner at 4.
5. The owner sees sales kept, sales lost and requests missed, for each dish.

## The screens
| Who | Address | What it's for |
|---|---|---|
| Customer | `/menu/<code>`, `/order/<private link>`, `/book/<code>` | Order, choose a replacement, book a table |
| Cook | `/` | One talk button, undo, what's finished |
| Counter, waiter | `/`, `/stock`, `/ask` | Orders to change, delivery app tasks, menu, questions |
| Manager, owner | The same, plus `/team` | Sales at risk, kept, lost and missed, suppliers, people, rules |
| Demo | `/demo` | Customer, cook and owner phones, all live |

## How the numbers are counted
- **Kept:** the final bill of every order that lost a dish but stayed. Sales, not profit.
- **Lost:** cancelled orders, plus the difference when someone chose something cheaper.
- **At risk:** orders still waiting for an answer.
- **Missed:** requests for a dish after it ran out. One person asking twice for the same dish counts once.

A report the cook undoes is not counted as kept.

## Rules that protect customers
- Plates are counted down as they're ordered, and an order bigger than what's left is refused. Delivery stops first, so tables get the last plates.
- A vegetarian dish is only ever replaced by another vegetarian dish, whoever makes the change.
- If a replacement also finishes, the customer is asked again.

## Who can do what
The table is `PERMS` in `bot/access.py`. It's checked on the server for every tap and every spoken word.

| Action | Cook | Counter | Waiter | Manager | Owner |
|---|---|---|---|---|---|
| Say a dish is finished or back | Yes | Asks the kitchen | Asks the kitchen | Yes | Yes |
| Undo | Own, for 60 seconds | | | Yes | Yes |
| Mark a dish off Swiggy or Zomato | | Yes | | Yes | Yes |
| Change a table's order | | | Yes | Yes | Yes |
| Change a delivery order | | Yes | | Yes | Yes |
| See prices | | Yes | Yes | Yes | Yes |
| Note that a guest asked for a finished dish | | Yes | Yes | Yes | Yes |
| Approve supplier orders | | | | Up to a limit | Yes |
| Add staff | | | | Floor staff, own outlet | Yes |
| Change rules | | | | | Yes |

- Everyone except the owner acts only at their own outlet. The outlet comes from their sign-in, not from the browser.
- What a role can't see is never sent to that phone.
- Refusals are recorded under Team, Activity.
- Work goes to the nearest person first. The manager sees it after 2 minutes, the owner after 4. The owner can change both.

## One spoken sentence
1. The phone records. Sarvam `saaras:v4` turns it into text.
2. `understand.py` reads it. Simple phrases match word lists instantly. Anything else goes to `sarvam-105b-conversations`.
3. Code, not the model, decides which dish was meant. Unclear dish or unclear "not": it asks and changes nothing.
4. `access.py` checks the role and outlet.
5. `engine.py` records the stop and works out the rest: dishes, apps, open orders, supplier draft.
6. The reply is written by code and spoken by `bulbul:v4-flash`.

The model never decides permissions, prices, tables or stock. An answer containing a number that isn't in the facts is thrown away.

## Real and simulated
| Real | Simulated |
|---|---|
| Speech in, speech out, understanding | The restaurant, its staff, orders and suppliers |
| Roles, invites, sign-out, activity log | Swiggy and Zomato: a person taps Done, we don't connect to them |
| The chain reaction and all timings | The online menu is our own page. No payment is taken |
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
The built app is already in `bot/static`. To change it, edit `web/` and rebuild:
```bash
cd web && npm install && npm run build
```
It uses React, Tailwind, Base UI and Phosphor icons.
In production use one gunicorn process with threads (`gunicorn -w 1 --threads 24 bot.wsgi:app`), because the clock and the voice tickets live in memory.

Spending on the shared key is capped per day: `BOT_CAP_DAY` (all demos), `BOT_CAP_WS` (one demo), `BOT_CAP_IP` (new demos per network). Demos are deleted after 7 quiet days.

## Not done yet
- Alerts when the customer's page is closed. They have to keep it open.
- WhatsApp and Telegram messages. They would call the same `talk.turn`, so roles would apply there too.
- Editing the menu, and signing up a real restaurant.
- Hindi, Tamil and Kannada wording needs a check by native speakers.

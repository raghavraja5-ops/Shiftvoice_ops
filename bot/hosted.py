"""Where a host that starts the app on request, such as Vercel, begins: calls, screens and data, all from here."""
import os

os.environ.setdefault("BOT_OPEN", "1")  # everyone signs in to a restaurant; there's no board in front asking for a passcode
from .server import start  # noqa: E402

app = start()

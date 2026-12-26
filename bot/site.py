"""The whole site in one process: the main board at /, and this app with live calls at /shift-cover.

    gunicorn -w 1 --threads 64 bot.site:app

The board's own forwarding in app.py can't carry a WebSocket, so a live call is answered here instead."""
from app import app as board

from . import server

server.ALONE = False
cover = server.start()


def app(environ, start_response):
    path = environ.get("PATH_INFO") or "/"
    mine = path == server.MOUNT or path.startswith(server.MOUNT + "/")
    return (cover if mine else board)(environ, start_response)


if __name__ == "__main__":
    import os

    from werkzeug.serving import run_simple
    run_simple(os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", 8080)), app, threaded=True)

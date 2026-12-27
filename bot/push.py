"""Reaches a phone when the app is closed, through the browser's own notification service.

Messages say only what the person's own screen would: their shift, or for a manager, what needs deciding."""
import base64
import json
import os
import queue
import re
import threading
import time
from urllib.parse import urlsplit

from . import pg, store
from .config import STATIONS
from .store import db

HOSTS = re.compile(r"^(fcm\.googleapis\.com|[a-z0-9.-]+\.push\.services\.mozilla\.com|[a-z0-9.-]+\.push\.apple\.com|[a-z0-9.-]+\.notify\.windows\.com)$")
WAIT = 60  # seconds a ringing message is worth delivering
_q, _started, _rung, _one = queue.Queue(maxsize=500), threading.Event(), {}, threading.Lock()

SAY = {
    "en-IN": {"ring": "{place} is calling", "missed": "You missed a call", "gone": "This call is no longer needed", "covered": "Your shift is covered", "new": "You have a new shift", "changed": "Your shift has changed", "removed": "This shift was removed", "brief": "A short brief for you", "reply": "The manager answered", "yes": "Your advance is approved", "no": "Your advance wasn't approved", "today": "today", "tomorrow": "tomorrow"},
    "hi-IN": {"ring": "{place} से कॉल", "missed": "आपका एक कॉल छूट गया", "gone": "इस कॉल की अब ज़रूरत नहीं", "covered": "आपकी शिफ्ट के लिए कोई मिल गया", "new": "आपकी नई शिफ्ट है", "changed": "आपकी शिफ्ट बदली है", "removed": "यह शिफ्ट हटा दी गई", "brief": "आपके लिए एक छोटी जानकारी", "reply": "मैनेजर का जवाब आया है", "yes": "आपका एडवांस मंज़ूर हो गया", "no": "आपका एडवांस मंज़ूर नहीं हुआ", "today": "आज", "tomorrow": "कल"},
    "ta-IN": {"ring": "{place} கூப்பிடறாங்க", "missed": "ஒரு கால் மிஸ் ஆயிடுச்சு", "gone": "இந்த கால் இனி தேவையில்லை", "covered": "உங்க ஷிப்டுக்கு ஆள் கிடைச்சாச்சு", "new": "உங்களுக்கு புது ஷிப்ட்", "changed": "உங்க ஷிப்ட் மாறியிருக்கு", "removed": "இந்த ஷிப்ட் நீக்கியாச்சு", "brief": "உங்களுக்கு ஒரு சின்ன தகவல்", "reply": "மேனேஜர் பதில் சொல்லியிருக்காங்க", "yes": "உங்க அட்வான்ஸ் ஒப்புதல் ஆச்சு", "no": "உங்க அட்வான்ஸ் ஒப்புதல் ஆகல", "today": "இன்று", "tomorrow": "நாளை"},
    "kn-IN": {"ring": "{place} ಇಂದ ಕಾಲ್", "missed": "ಒಂದು ಕಾಲ್ ಮಿಸ್ ಆಯ್ತು", "gone": "ಈ ಕಾಲ್ ಇನ್ನು ಬೇಕಿಲ್ಲ", "covered": "ನಿಮ್ಮ ಶಿಫ್ಟ್‌ಗೆ ಜನ ಸಿಕ್ಕಿದ್ದಾರೆ", "new": "ನಿಮಗೆ ಹೊಸ ಶಿಫ್ಟ್", "changed": "ನಿಮ್ಮ ಶಿಫ್ಟ್ ಬದಲಾಗಿದೆ", "removed": "ಈ ಶಿಫ್ಟ್ ತೆಗೆದಿದ್ದಾರೆ", "brief": "ನಿಮಗೆ ಒಂದು ಚಿಕ್ಕ ಮಾಹಿತಿ", "reply": "ಮ್ಯಾನೇಜರ್ ಉತ್ತರ ಕೊಟ್ಟಿದ್ದಾರೆ", "yes": "ನಿಮ್ಮ ಅಡ್ವಾನ್ಸ್ ಒಪ್ಪಿಗೆ ಆಯ್ತು", "no": "ನಿಮ್ಮ ಅಡ್ವಾನ್ಸ್ ಒಪ್ಪಿಲ್ಲ", "today": "ಇಂದು", "tomorrow": "ನಾಳೆ"},
    "te-IN": {"ring": "{place} నుంచి కాల్", "missed": "ఒక కాల్ మిస్ అయింది", "gone": "ఈ కాల్ ఇక అవసరం లేదు", "covered": "మీ షిఫ్ట్‌కి మనిషి దొరికారు", "new": "మీకు కొత్త షిఫ్ట్ ఉంది", "changed": "మీ షిఫ్ట్ మారింది", "removed": "ఈ షిఫ్ట్ తీసేశారు", "brief": "మీ కోసం ఒక చిన్న సమాచారం", "reply": "మేనేజర్ జవాబిచ్చారు", "yes": "మీ అడ్వాన్స్ ఒప్పుకున్నారు", "no": "మీ అడ్వాన్స్ ఒప్పుకోలేదు", "today": "ఈరోజు", "tomorrow": "రేపు"},
}


# ---------- what is sent ----------

def _about(s, lang):
    from .engine import date, iso, when
    w, d = SAY[lang], date(s["day"])
    day = w["today"] if s["day"] == iso() else w["tomorrow"] if s["day"] == iso(1) else f"{d.day}/{d.month}"
    return f"{STATIONS[s['station']][0]}, {day}, {when(s)}"


def _to(pid, title, body, **more):
    """Leaves only once the change it tells about is really saved."""
    db().after(lambda: _put((pid, {"title": title, "body": body, **more})))


def _put(x):
    if _started.is_set():
        try:
            _q.put_nowait(x)
        except queue.Full:
            pass


def staff(pid, what, s=None, body=""):
    p = db().one("select * from people where id=? and active=1", pid)
    if p:
        _to(pid, SAY[p["lang"]][what], _about(s, p["lang"]) if s else body)


def leads(ws, outlet, title, body, roles=("manager",)):
    """The outlet's managers, or the owner when it has none."""
    ps = [p for p in db().rows("select * from people where ws=? and active=1 and role!='staff'", ws) if p["role"] in roles and p["outlet"] in (outlet, None)]
    for p in ps or db().rows("select * from people where ws=? and active=1 and role='owner'", ws):
        _to(p["id"], title, body)


def call(cid):
    """Rings, or replaces the ringing message with how the call ended."""
    db().after(lambda: _call(cid))


def _call(cid):
    from . import flows
    from .engine import place
    c = db().one("select * from calls where id=?", cid)
    p = c and db().one("select * from people where id=? and active=1", c["person"])
    s = p and c["shift"] and db().one("select * from shifts where id=?", c["shift"])
    run = p and c["run"] and db().one("select * from runs where id=?", c["run"])
    if not s and not run:
        return
    what = "ring" if c["state"] == "ringing" else "missed" if c["state"] == "missed" else "gone" if c["outcome"] == "stopped" else None
    if what:
        if what == "ring":
            _rung[cid] = time.time()
        _put((p["id"], {"title": SAY[p["lang"]][what].format(place=place(c["ws"]).own.get(p["lang"], place(c["ws"]).name)), "body": _about(s, p["lang"]) if s else flows.message(run, p["lang"]) if run["flow"] == "tell" else "", "tag": cid, "ring": what == "ring", "quiet": what == "gone"}))


def again():
    """A phone rings more than once, so a call that's still ringing sounds again."""
    for cid, at in list(_rung.items()):
        c = db().one("select state from calls where id=?", cid)
        if not c or c["state"] != "ringing":
            _rung.pop(cid, None)
        elif time.time() - at > 18:
            _call(cid)


# ---------- the phones ----------

def keys():
    """One key pair for this server, kept beside its data."""
    from cryptography.hazmat.primitives import serialization as ser
    from py_vapid import Vapid
    f = os.path.join(os.path.dirname(os.path.abspath(store.PATH)), "push.pem")
    with _one:  # several senders may want it at the same moment the first time
        if store.URL:
            def new():
                x = Vapid()
                x.generate_keys()
                return x.private_pem().decode()
            v = Vapid.from_pem(pg.keep(db(), "push", new).encode())
        elif not os.path.exists(f):
            v = Vapid()
            v.generate_keys()
            with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as h:
                h.write(v.private_pem())
        if not store.URL:
            v = Vapid.from_file(f)
    pub = v.public_key.public_bytes(ser.Encoding.X962, ser.PublicFormat.UncompressedPoint)
    return v, base64.urlsafe_b64encode(pub).rstrip(b"=").decode()


def add(p, d):
    """This phone now rings for this person, and for nobody else who used it before."""
    e, k = str(d.get("endpoint") or ""), d.get("keys") or {}
    u = urlsplit(e)
    if u.scheme != "https" or u.port not in (None, 443) or not HOSTS.match(u.hostname or "") or len(e) > 1000 or not all(isinstance(k.get(x), str) and len(k[x]) < 200 for x in ("p256dh", "auth")):
        return False
    with db().tx():
        db().run("delete from push where endpoint=?", e)
        db().put("push", endpoint=e, ws=p["ws"], person=p["id"], p256dh=k["p256dh"], auth=k["auth"], at=time.time())
        db().run("delete from push where person=? and endpoint not in (select endpoint from push where person=? order by at desc limit 5)", p["id"], p["id"])
    return True


def drop(p, endpoint):
    db().run("delete from push where endpoint=? and person=?", str(endpoint), p["id"])


def send(pid, msg):
    import requests
    from pywebpush import WebPushException, webpush
    phones = db().rows("select * from push where person=?", pid)
    v = keys()[0] if phones else None
    for x in phones:
        try:
            webpush({"endpoint": x["endpoint"], "keys": {"p256dh": x["p256dh"], "auth": x["auth"]}}, json.dumps(msg, ensure_ascii=False), vapid_private_key=v,
                    vapid_claims={"sub": os.environ.get("BOT_URL") or "https://localhost"}, ttl=WAIT if msg.get("ring") else 6 * 3600, headers={"urgency": "high"}, timeout=8)
        except WebPushException as e:
            if e.response is not None and e.response.status_code in (404, 410):
                db().run("delete from push where endpoint=?", x["endpoint"])  # the app was removed from that phone
            else:
                print("push", e.response.status_code if e.response is not None else "failed", flush=True)
        except requests.RequestException as e:
            print("push", type(e).__name__, flush=True)


def flush(seconds=4):
    """A hosted copy may stop the moment it has answered, so what it's sending goes first."""
    end = time.time() + seconds
    while _q.unfinished_tasks and time.time() < end:
        time.sleep(0.02)


def start():
    def work():
        while True:
            pid, msg = _q.get()
            try:
                send(pid, msg)
            except Exception as e:
                print("push", type(e).__name__, flush=True)
            finally:
                _q.task_done()
    if not _started.is_set():
        _started.set()
        for _ in range(3):
            threading.Thread(target=work, daemon=True).start()

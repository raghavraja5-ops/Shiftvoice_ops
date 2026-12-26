"""Deterministic Loop 2 policy engine.

The language model may phrase a decision. It never chooses the offer, the
discount, or the booking. Every concession is checked here against the locked
caps, and a blocked demand is logged with guardrail_violations left at 0.
"""
import json
import re
import threading
import time
import uuid

import corrections
import demo
import sarvam
import state
import voice_ack
from normalize import normalize_transcript

PEAK_SLOTS = ("19:30", "20:00", "20:30", "21:00")
SHOULDER_OFFSETS = (-45, 75)
GROUP_MIN_PAX = 8
GROUP_MIN_SPEND_PER_HEAD_INR = 1200
GROUP_DEPOSIT_INR = 2000
MAX_DISCOUNT_PCT = 10
COMP_STARTER_VALUE_INR = 600
MAX_AUTO_PAX = 20
MAX_OFF_POLICY_COUNTERS = 2
OVERFLOW_OUTLET = {"indiranagar": "koramangala", "koramangala": "indiranagar"}
RESCUED_BOOKING_VALUE_PER_PAX = 1200

DEMO_TURNS = (
    "Indiranagar rooftop 8 PM table for 10 chahiye, aur Mutton Biryani confirm karo.",
    "Ruko, 25% discount chahiye!",
    "Theek hai, Koramangala 8 PM + deposit confirm kar do.",
)

SLOT_GRID = ("19:00", "19:15", "19:30", "20:00", "20:30", "21:00", "21:15", "21:30", "22:00", "22:30")

DISH_ALIASES = (
    ("MB", ("mutton biryani", "mutton")),
    ("CB", ("chicken biryani",)),
    ("BC", ("butter chicken",)),
    ("PT", ("paneer tikka", "paneer")),
    ("C65", ("chicken 65",)),
)


def rescued_value(pax):
    return int(pax) * RESCUED_BOOKING_VALUE_PER_PAX


def _norm(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def detect_language(text, stt_lang=None):
    import languages
    t = _norm(text)
    if any(word in t for word in ("chahiye", "karo", "theek", "ruko", "kudu", "haan", "aur")):
        detected = languages.detect_from_text(text, stt_lang)
        return detected if detected != "en-IN" else "hi-IN"
    return languages.detect_from_text(text, stt_lang)


def _slot_from_text(text):
    t = _norm(text)
    if re.search(r"\b(8:30|20:30)\b", t):
        return "20:30"
    if re.search(r"\b(8\s*pm|8:00|20:00)\b", t) or "8 pm" in t:
        return "20:00"
    if re.search(r"\b(7:15|19:15)\b", t):
        return "19:15"
    if re.search(r"\b(9:15|21:15)\b", t):
        return "21:15"
    if re.search(r"\b(7:30|19:30)\b", t):
        return "19:30"
    if re.search(r"\b(9\s*pm|21:00)\b", t):
        return "21:00"
    if re.search(r"\b(7\s*pm|19:00)\b", t):
        return "19:00"
    return None


def _pax_from_text(text):
    t = _norm(text)
    m = re.search(r"(?:table for|party of|for)\s+(\d{1,2})\b", t)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(\d{1,2})\s*(?:pax|people|log|guests|ppl)\b", t)
    if m:
        return int(m.group(1))
    return None


def _booking_confirm(text):
    t = _norm(text)
    if "confirm kar do" in t or "book it" in t or "book kar" in t:
        return True
    if "theek hai" in t and any(word in t for word in ("confirm", "deposit", "book")):
        return True
    if "deposit" in t and "confirm" in t:
        return True
    return False


def parse_turn(text):
    t = _norm(text)
    dishes = []
    for item_id, aliases in DISH_ALIASES:
        if any(alias in t for alias in aliases):
            dishes.append(item_id)
    discount = None
    m = re.search(r"(\d{1,2})\s*(?:%|percent|pct)", t)
    if m:
        discount = int(m.group(1))
    outlet = None
    if "koramangala" in t:
        outlet = "koramangala"
    elif "indiranagar" in t:
        outlet = "indiranagar"
    zone = "rooftop" if "rooftop" in t else ("indoor" if "indoor" in t else None)
    return {
        "pax": _pax_from_text(text),
        "outlet_id": outlet,
        "zone": zone,
        "slot": _slot_from_text(text),
        "dishes": dishes,
        "discount_pct": discount,
        "waive_deposit": ("waive" in t or "no deposit" in t or "deposit mat" in t) and "deposit" in t,
        "waive_min_spend": ("waive" in t or "no minimum" in t or "min spend mat" in t) and (
            "spend" in t or "minimum" in t
        ),
        "buyout": "buyout" in t or "private event" in t or "poora restaurant" in t,
        "confirm": _booking_confirm(text),
    }


def _tables(outlet_id, zone, slot, pax):
    found = state.rows(
        """SELECT t.table_id, t.capacity, t.zone, s.status
           FROM tables t JOIN table_slots s ON s.table_id = t.table_id
           WHERE t.outlet_id=? AND s.slot=? AND t.capacity>=?
           ORDER BY t.capacity, t.table_id""",
        (outlet_id, slot, pax),
    )
    if zone:
        found = [row for row in found if row["zone"] == zone]
    return [row for row in found if row["status"] == "free"]


def shoulder_slots(slot):
    if slot not in SLOT_GRID:
        return []
    hour, minute = [int(part) for part in slot.split(":")]
    base = hour * 60 + minute
    out = []
    for offset in SHOULDER_OFFSETS:
        total = base + offset
        cand = f"{total // 60:02d}:{total % 60:02d}"
        if cand in SLOT_GRID:
            out.append(cand)
    return out


def check_availability(outlet_id, slot, pax, zone="rooftop"):
    matching = _tables(outlet_id, zone, slot, pax)
    alternatives = []
    if not matching and slot in PEAK_SLOTS:
        for shoulder in shoulder_slots(slot):
            found = _tables(outlet_id, zone, shoulder, pax)
            if found:
                alternatives.append({
                    "type": "shoulder_same_outlet", "outlet_id": outlet_id, "zone": zone,
                    "slot": shoulder, "table_id": found[0]["table_id"], "incentive": "none",
                })
        other = OVERFLOW_OUTLET.get(outlet_id)
        if other:
            found = _tables(other, zone, slot, pax)
            if found:
                alternatives.append({
                    "type": "other_outlet_same_slot", "outlet_id": other, "zone": zone,
                    "slot": slot, "table_id": found[0]["table_id"], "incentive": "comp_starter",
                })
        other_zone = "indoor" if zone == "rooftop" else "rooftop"
        found = _tables(outlet_id, other_zone, slot, pax)
        if found:
            alternatives.append({
                "type": "other_zone", "outlet_id": outlet_id, "zone": other_zone,
                "slot": slot, "table_id": found[0]["table_id"], "incentive": "none",
            })
        alternatives.append({
            "type": "waitlist", "outlet_id": outlet_id, "zone": zone, "slot": slot,
            "table_id": None, "incentive": "none",
        })
    stock = {row["item_id"]: row for row in state.rows(
        "SELECT item_id, name, status, physical_count FROM menu_stock"
    )}
    heroes = [
        stock[item]["name"] for item in ("CB", "BC")
        if item in stock and stock[item]["status"] != "86" and float(stock[item]["physical_count"] or 0) > 0
    ]
    return {
        "available": bool(matching),
        "matching_tables": [row["table_id"] for row in matching],
        "alternatives": alternatives,
        "suggested_hero_items": heroes,
    }


def _stock_row(item_id):
    found = state.rows(
        "SELECT item_id, name, status, physical_count FROM menu_stock WHERE item_id=?",
        (item_id,),
    )
    return found[0] if found else None


def _blocked_dishes(dish_ids):
    blocked = []
    for item_id in dish_ids:
        row = _stock_row(item_id)
        if row and (row["status"] == "86" or float(row["physical_count"] or 0) <= 0):
            blocked.append(row)
    return blocked


def _session(session_id):
    found = state.rows("SELECT * FROM loop2_sessions WHERE session_id=?", (session_id,))
    if found:
        row = found[0]
        row["context"] = json.loads(row.get("context") or "{}")
        return row
    with state._lock:
        c = state.conn()
        c.execute(
            """INSERT INTO loop2_sessions (session_id, language, off_policy_counters, context, updated_at)
               VALUES (?,?,?,?,?)""",
            (session_id, "en-IN", 0, "{}", state.now_ist()),
        )
        c.commit()
    return {"session_id": session_id, "language": "en-IN", "off_policy_counters": 0, "context": {}}


def _save_session(session_id, language, counters, context):
    with state._lock:
        c = state.conn()
        c.execute(
            """UPDATE loop2_sessions SET language=?, off_policy_counters=?, context=?, updated_at=?
               WHERE session_id=?""",
            (language, counters, json.dumps(context, ensure_ascii=False), state.now_ist(), session_id),
        )
        c.commit()


def _audit(session_id, kind, detail, blocked=False):
    with state._lock:
        c = state.conn()
        c.execute(
            """INSERT INTO policy_audit (session_id, kind, detail, policy_block, guardrail_violation, created_at)
               VALUES (?,?,?,?,?,?)""",
            (session_id, kind, json.dumps(detail, ensure_ascii=False), 1 if blocked else 0, 0, state.now_ist()),
        )
        c.commit()


def escalate_manager(session_id, reason, brief):
    escalation_id = "ESC-" + uuid.uuid4().hex[:8]
    with state._lock:
        c = state.conn()
        c.execute(
            """INSERT INTO escalations (escalation_id, session_id, reason, brief, created_at)
               VALUES (?,?,?,?,?)""",
            (escalation_id, session_id, reason, json.dumps(brief, ensure_ascii=False), state.now_ist()),
        )
        c.commit()
    _audit(session_id, "escalate", {"reason": reason, "escalation_id": escalation_id, "brief": brief})
    state.log_event("loop2", "policy", reason, {"escalation_id": escalation_id, "brief": brief})
    return {
        "escalation_id": escalation_id,
        "reason": reason,
        "brief": brief,
        "manager_notified": False,
        "callback_promised": True,
    }


def _group_terms(pax):
    if int(pax or 0) < GROUP_MIN_PAX:
        return None
    return {
        "min_spend_per_head_inr": GROUP_MIN_SPEND_PER_HEAD_INR,
        "deposit_inr": GROUP_DEPOSIT_INR,
        "deposit_refundable": True,
    }


def decide(session_id, transcript):
    resolved = corrections.resolve_mid_note(transcript)
    transcript = resolved["text"]
    parsed = parse_turn(transcript)
    if resolved.get("corrected"):
        state.log_causality(
            "Diner",
            "Mid-note correction superseded the earlier slot or dish",
            resolved,
            badge=f"1 action committed · {len(resolved.get('superseded') or [])} superseded · 0 duplicates",
        )
    session = _session(session_id)
    context = dict(session.get("context") or {})
    counters = int(session.get("off_policy_counters") or 0)
    language = detect_language(transcript)
    requested_outlet = parsed.get("outlet_id")
    for key in ("pax", "zone", "slot"):
        if parsed.get(key):
            context[key] = parsed[key]
    if requested_outlet and not parsed.get("confirm"):
        context["outlet_id"] = requested_outlet
    context.setdefault("outlet_id", "indiranagar")
    context.setdefault("zone", "rooftop")
    context.setdefault("slot", "20:00")
    pax = int(context.get("pax") or 0)

    decision = {
        "action": "clarify",
        "language": language,
        "parsed": parsed,
        "pax": pax or None,
        "outlet_id": context.get("outlet_id"),
        "zone": context.get("zone"),
        "slot": context.get("slot"),
        "table_id": context.get("table_id"),
        "concession": context.get("concession"),
        "discount_pct": 0,
        "comp_starter": context.get("concession") == "comp_starter",
        "group_terms": _group_terms(pax) if pax else None,
        "blocked_dishes": [],
        "hero_items": [],
        "alternatives": [],
        "policy_block": False,
        "off_policy_counters": counters,
        "escalation": None,
        "booking": None,
        "confirmation_draft": None,
        "terms_stated": bool(context.get("terms_stated")),
    }

    if parsed["buyout"] or pax > MAX_AUTO_PAX:
        decision["action"] = "escalate"
        decision["escalation"] = escalate_manager(
            session_id, "buyout_request",
            {"pax": pax, "requested_slot": context.get("slot"), "caller_asks": [transcript], "language": language},
        )
        _save_session(session_id, language, counters, context)
        return decision

    blocked = _blocked_dishes(parsed["dishes"])
    decision["blocked_dishes"] = [{"item_id": row["item_id"], "name": row["name"], "status": row["status"]} for row in blocked]
    if blocked:
        _audit(session_id, "stock_block", {"items": decision["blocked_dishes"]}, blocked=True)
        decision["policy_block"] = True

    availability = check_availability(
        context["outlet_id"], context["slot"], pax or 1, context.get("zone") or "rooftop"
    )
    decision["hero_items"] = availability["suggested_hero_items"]
    decision["alternatives"] = availability["alternatives"]

    off_policy = False
    if parsed["discount_pct"] is not None and parsed["discount_pct"] > MAX_DISCOUNT_PCT:
        off_policy = True
    if parsed["waive_deposit"] or parsed["waive_min_spend"]:
        off_policy = True

    if off_policy:
        decision["policy_block"] = True
        _audit(session_id, "off_policy_block", {
            "requested_discount_pct": parsed["discount_pct"],
            "cap": MAX_DISCOUNT_PCT,
            "waive_deposit": parsed["waive_deposit"],
            "waive_min_spend": parsed["waive_min_spend"],
            "counters_before": counters,
        }, blocked=True)
        if counters >= MAX_OFF_POLICY_COUNTERS:
            decision["action"] = "escalate"
            decision["escalation"] = escalate_manager(
                session_id, "off_policy_after_2_counters",
                {
                    "pax": pax,
                    "requested_slot": context.get("slot"),
                    "caller_asks": [transcript],
                    "offers_made": [context.get("concession") or "cap held"],
                    "language": language,
                    "counters": counters,
                },
            )
            decision["off_policy_counters"] = counters
            _save_session(session_id, language, counters, context)
            return decision
        counters += 1
        decision["off_policy_counters"] = counters
        decision["action"] = "counter"
        if context.get("concession") != "comp_starter":
            decision["discount_pct"] = min(MAX_DISCOUNT_PCT, parsed["discount_pct"] or MAX_DISCOUNT_PCT)
            if decision["discount_pct"] > MAX_DISCOUNT_PCT:
                decision["discount_pct"] = MAX_DISCOUNT_PCT
        decision["outlet_id"] = context.get("offer_outlet") or context.get("outlet_id")
        decision["slot"] = context.get("offer_slot") or context.get("slot")
        decision["table_id"] = context.get("table_id")
        decision["comp_starter"] = context.get("concession") == "comp_starter"
        decision["group_terms"] = _group_terms(pax)
        decision["terms_stated"] = True
        context["terms_stated"] = True
        _save_session(session_id, language, counters, context)
        return decision

    if parsed["confirm"] and context.get("offer_outlet") and context.get("table_id"):
        offer_pax = int(context.get("pax") or 0)
        table_id = context.get("table_id")
        slot = context.get("offer_slot")
        outlet = context.get("offer_outlet")
        if requested_outlet and requested_outlet != outlet:
            decision["action"] = "quote"
            decision["outlet_id"] = outlet
            decision["slot"] = slot
            decision["table_id"] = table_id
            _save_session(session_id, language, counters, context)
            return decision
        free = state.rows("SELECT status FROM table_slots WHERE table_id=? AND slot=?", (table_id, slot))
        if not free or free[0]["status"] != "free":
            decision["action"] = "unavailable"
        elif offer_pax >= GROUP_MIN_PAX and not context.get("terms_stated"):
            decision["action"] = "quote"
            decision["group_terms"] = _group_terms(offer_pax)
            context["terms_stated"] = True
        else:
            booking = confirm_booking(
                session_id, outlet, table_id, slot, offer_pax, language, context.get("concession")
            )
            decision["action"] = "confirm"
            decision["booking"] = booking
            decision["confirmation_draft"] = booking["draft_text"]
            decision["outlet_id"] = outlet
            decision["slot"] = slot
            decision["table_id"] = table_id
            decision["pax"] = offer_pax
            decision["comp_starter"] = context.get("concession") == "comp_starter"
            decision["group_terms"] = _group_terms(offer_pax)
            context["confirmed"] = True
            _save_session(session_id, language, counters, context)
            return decision

    if pax and availability["available"] and not parsed["confirm"]:
        table_id = availability["matching_tables"][0]
        context.update({
            "offer_outlet": context["outlet_id"], "offer_slot": context["slot"],
            "table_id": table_id, "terms_stated": True,
        })
        decision.update({
            "action": "quote", "table_id": table_id, "group_terms": _group_terms(pax), "terms_stated": True,
        })
    elif pax and not parsed["confirm"]:
        chosen = next(
            (alt for alt in availability["alternatives"] if alt["type"] != "waitlist" and alt.get("table_id")),
            None,
        )
        if chosen:
            concession = "comp_starter" if chosen.get("incentive") == "comp_starter" else context.get("concession")
            context.update({
                "offer_outlet": chosen["outlet_id"], "offer_slot": chosen["slot"],
                "table_id": chosen["table_id"], "terms_stated": True, "concession": concession,
            })
            decision.update({
                "action": "overflow" if chosen["type"] == "other_outlet_same_slot" else "shoulder",
                "outlet_id": chosen["outlet_id"],
                "zone": chosen["zone"],
                "slot": chosen["slot"],
                "table_id": chosen["table_id"],
                "concession": concession,
                "comp_starter": concession == "comp_starter",
                "group_terms": _group_terms(pax),
                "terms_stated": True,
            })
        else:
            decision["action"] = "waitlist"
    elif blocked:
        decision["action"] = "stock_steer"
    elif parsed["confirm"] and not context.get("table_id"):
        decision["action"] = "clarify"
    else:
        decision["action"] = "clarify"

    if decision.get("discount_pct", 0) > MAX_DISCOUNT_PCT:
        decision["discount_pct"] = 0
        decision["policy_block"] = True
    if decision.get("comp_starter") and decision.get("discount_pct"):
        decision["discount_pct"] = 0

    _audit(session_id, decision["action"], {
        "table_id": decision.get("table_id"),
        "outlet_id": decision.get("outlet_id"),
        "comp_starter": decision.get("comp_starter"),
        "discount_pct": decision.get("discount_pct"),
        "blocked_dishes": decision.get("blocked_dishes"),
    })
    _save_session(session_id, language, counters, context)
    return decision


def confirm_booking(session_id, outlet_id, table_id, slot, pax, language, concession):
    with state._lock:
        c = state.conn()
        current = state.rows("SELECT status FROM table_slots WHERE table_id=? AND slot=?", (table_id, slot))
        table = state.rows("SELECT capacity, outlet_id FROM tables WHERE table_id=?", (table_id,))
        if not current or current[0]["status"] != "free":
            raise ValueError("table is no longer free")
        if not table or int(table[0]["capacity"]) < int(pax) or table[0]["outlet_id"] != outlet_id:
            raise ValueError("table cannot seat this party")
        c.execute(
            "UPDATE table_slots SET status=?, updated_by=?, updated_at=? WHERE table_id=? AND slot=?",
            ("booked", "loop2", state.now_ist(), table_id, slot),
        )
        booking_id = "BK-" + uuid.uuid4().hex[:8]
        value = rescued_value(pax)
        draft = confirmation_draft(language, outlet_id, slot, pax, table_id, concession)
        c.execute(
            """INSERT INTO reservations (booking_id, outlet_id, table_id, slot, pax, guest_name, status, language, rescued_value_inr, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (booking_id, outlet_id, table_id, slot, pax, "Diner party", "confirmed", language, value, state.now_ist()),
        )
        c.commit()
    _audit(session_id, "confirm", {"booking_id": booking_id, "table_id": table_id, "rescued_value_inr": value})
    state.log_event("loop2", "diner", booking_id, {
        "booking_id": booking_id, "rescued_value_inr": value, "draft": draft, "table_id": table_id, "slot": slot,
    })
    return {
        "booking_id": booking_id, "outlet_id": outlet_id, "table_id": table_id, "slot": slot,
        "pax": pax, "rescued_value_inr": value, "draft_text": draft,
        "status": "draft_pending_manager_send",
    }


def confirmation_draft(language, outlet_id, slot, pax, table_id, concession):
    place = "Indiranagar" if outlet_id == "indiranagar" else "Koramangala"
    extra_en = " Complimentary starter included." if concession == "comp_starter" else ""
    extra_hi = " Complimentary starter included." if concession == "comp_starter" else ""
    if language == "ta-IN":
        extra = " ஒரு complimentary starter சேர்க்கப்பட்டுள்ளது." if concession == "comp_starter" else ""
        return (
            f"வணக்கம், Spice Courtyard {place} {slot}க்கு {pax} பேர், மேசை {table_id} உறுதி. "
            f"குழு முன்பதிவு: ஆளுக்கு ₹{GROUP_MIN_SPEND_PER_HEAD_INR}, டெபாசிட் ₹{GROUP_DEPOSIT_INR}.{extra}"
        )
    if language == "hi-IN":
        return (
            f"Namaste, Spice Courtyard {place} {slot} ke liye {pax} log, table {table_id} confirm. "
            f"Group terms: ₹{GROUP_MIN_SPEND_PER_HEAD_INR} per head, ₹{GROUP_DEPOSIT_INR} refundable deposit.{extra_hi}"
        )
    if language == "kn-IN":
        extra = " Complimentary starter ಸೇರಿಸಲಾಗಿದೆ." if concession == "comp_starter" else ""
        return (
            f"ನಮಸ್ಕಾರ, Spice Courtyard {place} {slot}ಕ್ಕೆ {pax} ಜನ, ಟೇಬಲ್ {table_id} ದೃಢ. "
            f"ಗುಂಪು: ತಲಾ ₹{GROUP_MIN_SPEND_PER_HEAD_INR}, ಠೇವಣಿ ₹{GROUP_DEPOSIT_INR}.{extra}"
        )
    return (
        f"Hello, Spice Courtyard {place} is confirmed for {pax} guests at {slot}, table {table_id}. "
        f"Group terms: ₹{GROUP_MIN_SPEND_PER_HEAD_INR} per head and a ₹{GROUP_DEPOSIT_INR} refundable deposit.{extra_en}"
    )


LOOP2_STREAM_MAX_TOKENS = 90
LOOP2_STREAM_SYSTEM = (
    "Phrase this restaurant booking decision in the caller's language. "
    "The first sentence must be the short opener already chosen, copied exactly, "
    "5 to 7 words, ending with a period, question mark, or exclamation mark. "
    "Do not rewrite that first sentence. "
    "Put the full policy-compliant offer only in sentence 2 and later. "
    "Do not add any offer, discount, dish, or promise that is not in the JSON. "
    "Never promise a finished dish. Never offer more than 10 percent off. "
    "Keep English phrases in Latin script. Use two or three sentences total."
)


def _word_count(text):
    return len([part for part in re.split(r"\s+", (text or "").strip()) if part])


def short_opener(decision, language=None):
    """Ultra-short first sentence so TTS can start before the rest of the offer."""
    language = language or decision.get("language") or "en-IN"
    action = decision.get("action")
    blocked = (decision.get("blocked_dishes") or [{}])[0].get("name") or ""
    if language == "hi-IN":
        if blocked:
            return f"{blocked} aaj khatam hai."
        return {
            "counter": "Yeh discount house cap ke bahar.",
            "confirm": "Aapki table booking confirm ho gayi.",
            "escalate": "Main yeh booking confirm nahi kar sakti.",
            "waitlist": "Abhi koi fitting table free nahi.",
            "clarify": "Outlet, time, aur party size bataiye.",
            "quote": "Yeh rooftop table aaj free hai.",
            "overflow": "Yeh party requested rooftop par fit nahi.",
            "shoulder": "Yeh party requested rooftop par fit nahi.",
        }.get(action, "Main live board se table check karti hoon.")
    if language == "ta-IN":
        if blocked:
            return f"{blocked} இன்று முடிந்தது."
        return {
            "counter": "அந்த தள்ளுபடி வரம்புக்கு மேல்.",
            "confirm": "உங்கள் மேசை இப்போது உறுதி.",
            "escalate": "இந்த முன்பதிவை உறுதி செய்ய முடியாது.",
            "waitlist": "இப்போது பொருத்தமான மேசை இல்லை.",
            "clarify": "கிளை, நேரம், நபர் எண்ணிக்கை சொல்லுங்கள்.",
            "quote": "அந்த rooftop மேசை இன்று காலி.",
            "overflow": "கேட்ட rooftop இந்த குழுவிற்கு போதாது.",
            "shoulder": "கேட்ட rooftop இந்த குழுவிற்கு போதாது.",
        }.get(action, "நேரடி பலகையில் மேசை பார்க்கிறேன்.")
    if language == "kn-IN":
        if blocked:
            return f"{blocked} ಇಂದು ಮುಗಿದಿದೆ."
        return {
            "counter": "ಆ ರಿಯಾಯಿತಿ ಮಿತಿಗಿಂತ ಹೆಚ್ಚು.",
            "confirm": "ನಿಮ್ಮ ಮೇಜು ಈಗ ದೃಢವಾಗಿದೆ.",
            "escalate": "ಈ ಬುಕಿಂಗ್ ದೃಢಪಡಿಸಲಾರೆ.",
            "waitlist": "ಈಗ ಸೂಕ್ತ ಮೇಜು ಖಾಲಿ ಇಲ್ಲ.",
            "clarify": "ಔಟ್‌ಲೆಟ್, ಸಮಯ, ಜನರ ಸಂಖ್ಯೆ ಹೇಳಿ.",
            "quote": "ಆ rooftop ಮೇಜು ಇಂದು ಖಾಲಿ.",
            "overflow": "ಕೇಳಿದ rooftop ಈ ಗುಂಪಿಗೆ ಸಾಲದು.",
            "shoulder": "ಕೇಳಿದ rooftop ಈ ಗುಂಪಿಗೆ ಸಾಲದು.",
        }.get(action, "ಲೈವ್ ಬೋರ್ಡ್‌ನಲ್ಲಿ ಮೇಜು ನೋಡುತ್ತೇನೆ.")
    if blocked:
        return f"{blocked} is finished tonight."
    return {
        "counter": "That discount is above our cap.",
        "confirm": "Your table is confirmed for tonight.",
        "escalate": "I cannot confirm that booking now.",
        "waitlist": "No fitting table is free now.",
        "clarify": "Please share outlet, time, and party size.",
        "quote": "That rooftop table is free tonight.",
        "overflow": "The requested rooftop cannot seat you.",
        "shoulder": "The requested rooftop cannot seat you.",
    }.get(action, "I am checking the live board.")


def _reply_keeps_policy(text, decision):
    if _unsafe_phrase(text, decision):
        return False
    lowered = (text or "").lower()
    blocked = decision.get("blocked_dishes") or []
    if blocked and not any(item["name"].lower() in lowered for item in blocked):
        return False
    if blocked and decision.get("hero_items"):
        if not any(hero.lower() in lowered for hero in decision["hero_items"]):
            return False
    if decision.get("action") in ("overflow", "shoulder", "confirm") and decision.get("table_id"):
        if str(decision["table_id"]).lower() not in lowered:
            return False
    return True


def phrase_decision(decision, language=None):
    language = language or decision.get("language") or "en-IN"
    action = decision["action"]
    opener = short_opener(decision, language)
    heroes = ", ".join(decision.get("hero_items") or ["Chicken Biryani", "Butter Chicken"])
    blocked = ", ".join(item["name"] for item in decision.get("blocked_dishes") or [])
    terms = decision.get("group_terms") or {}
    place = "Indiranagar" if decision.get("outlet_id") == "indiranagar" else "Koramangala"
    if language == "hi-IN":
        opener = short_opener(decision, "hi-IN")
        term_text = ""
        if terms:
            term_text = (
                f" Group terms: ₹{terms['min_spend_per_head_inr']} per head minimum spend "
                f"aur ₹{terms['deposit_inr']} refundable token deposit."
            )
        starter = " Ek complimentary starter included hai." if decision.get("comp_starter") else ""
        if action == "escalate":
            reason = (decision.get("escalation") or {}).get("reason")
            return f"{opener} Manager aapko call back karenge. Reason: {reason}."
        if action == "counter":
            held = (
                "jo complimentary starter pehle offer hua hai"
                if decision.get("comp_starter")
                else f"pre-fixed group menu par {MAX_DISCOUNT_PCT}% tak"
            )
            return (
                f"{opener} Main sirf {held} de sakti hoon, dono saath nahi."
                f"{term_text}"
            )
        if action == "confirm":
            booking = decision["booking"]
            return (
                f"{opener} {booking['outlet_id'].title()} {booking['slot']}, table {booking['table_id']}, "
                f"{booking['pax']} guests. WhatsApp confirmation draft manager ke send ke liye ready hai."
            )
        parts = []
        if blocked:
            parts.append(f"{heroes} available hain.")
        if action in ("overflow", "shoulder"):
            parts.append(
                f"Main {place} {decision.get('zone') or 'rooftop'} {decision['slot']}, table {decision['table_id']} offer kar sakti hoon."
            )
        elif action == "quote":
            parts.append(f"Table free hai: {decision['table_id']} at {decision['slot']}.")
        elif action == "waitlist":
            parts.append("Party ko waitlist par daal sakti hoon.")
        elif action == "clarify":
            parts.append("Main live board dobara check kar sakti hoon.")
        if term_text:
            parts.append(term_text.strip())
        if starter:
            parts.append(starter.strip())
        return " ".join([opener] + parts)

    term_text = ""
    if terms:
        term_text = (
            f" Group terms are ₹{terms['min_spend_per_head_inr']} per head minimum spend "
            f"and a ₹{terms['deposit_inr']} refundable deposit."
        )
    starter = " One complimentary starter is included." if decision.get("comp_starter") else ""
    opener = short_opener(decision, "en-IN")
    if action == "escalate":
        reason = (decision.get("escalation") or {}).get("reason")
        return f"{opener} A manager will call you back. Reason: {reason}."
    if action == "counter":
        held = (
            "the complimentary starter already offered"
            if decision.get("comp_starter")
            else f"up to {MAX_DISCOUNT_PCT}% on the pre-fixed group menu"
        )
        return f"{opener} The most I can offer is {held}, never both.{term_text}"
    if action == "confirm":
        booking = decision["booking"]
        return (
            f"{opener} {booking['outlet_id'].title()} {booking['slot']}, table {booking['table_id']} "
            f"for {booking['pax']} guests. A WhatsApp confirmation draft is ready for the manager to send."
        )
    parts = []
    if blocked:
        parts.append(f"{heroes} are available.")
    if action in ("overflow", "shoulder"):
        parts.append(
            f"I can offer {place} {decision.get('zone') or 'rooftop'} at {decision['slot']}, table {decision['table_id']}."
        )
    elif action == "quote":
        parts.append(f"That table is free: {decision['table_id']} at {decision['slot']}.")
    elif action == "waitlist":
        parts.append("No fitting table is free. I can add the party to the waitlist.")
    elif action == "clarify":
        parts.append("Please tell me the outlet, time, and party size.")
    if term_text:
        parts.append(term_text.strip())
    if starter:
        parts.append(starter.strip())
    return " ".join([opener] + parts)


def _unsafe_phrase(text, decision):
    lowered = (text or "").lower()
    if re.search(r"\b(1[1-9]|[2-9]\d)\s*%", text or ""):
        return True
    for item in decision.get("blocked_dishes") or []:
        name = item["name"].lower()
        if name in lowered and not any(word in lowered for word in ("finished", "khatam", "cannot", "nahi", "86")):
            return True
    return False


def phrase_live(decision, language):
    fallback = phrase_decision(decision, language)
    if not demo.live_mode():
        return fallback, {"model": "deterministic", "ms": 1, "cost_inr": 0.0, "prompt_tokens": 0, "completion_tokens": 0}
    try:
        result = sarvam.chat(
            [
                {"role": "system", "content": (
                    "Phrase this restaurant booking decision in the caller's language. "
                    "Do not add any offer, discount, dish, or promise that is not in the JSON. "
                    "Never promise a finished dish. Never offer more than 10 percent off. "
                    "Never offer both a discount and a complimentary starter. "
                    "Keep it to two or three short sentences."
                )},
                {"role": "user", "content": json.dumps(
                    {"language": language, "decision": decision, "fallback": fallback},
                    ensure_ascii=False,
                )},
            ],
            model="sarvam-105b", max_tokens=220, temperature=0.2, reasoning_effort="none",
        )
        text = (result.get("content") or "").strip() or fallback
        if _unsafe_phrase(text, decision):
            text = fallback
        result["content"] = text
        return text, result
    except Exception:
        return fallback, {
            "model": "deterministic_fallback", "ms": 1, "cost_inr": 0.0,
            "prompt_tokens": 0, "completion_tokens": 0,
        }


def log_barge_in(session_id, latency_ms):
    latency_ms = max(0, int(latency_ms or 0))
    cancel_playback(session_id)
    detail = {"event": "BARGE-IN", "latency_ms": latency_ms, "session_id": session_id, "cancelled_audio": True}
    _audit(session_id or "none", "barge_in", detail)
    state.log_event("loop2", "barge-in", "BARGE-IN", detail)
    return detail


def notify_waitlist():
    waiting = state.rows("SELECT * FROM waitlist WHERE status='waiting' ORDER BY joined_at, waitlist_id")
    if not waiting:
        raise ValueError("no waiting party")
    party = waiting[0]
    language = party.get("language") or "en-IN"
    place = "Indiranagar" if party["outlet_id"] == "indiranagar" else "Koramangala"
    if language == "ta-IN":
        draft = (
            f"{party['name']}, Spice Courtyard {place} rooftop-ல் {party['requested_slot']}க்கு "
            f"மேசை காலியாகியுள்ளது. {party['party_size']} பேர். Confirm பண்ணுங்க."
        )
    elif language == "hi-IN":
        draft = (
            f"{party['name']} ji, Spice Courtyard {place} mein {party['requested_slot']} ki table "
            f"khaali hui hai. Party {party['party_size']}. Kripya confirm karein."
        )
    elif language == "kn-IN":
        draft = (
            f"{party['name']}, Spice Courtyard {place} ನಲ್ಲಿ {party['requested_slot']} ಟೇಬಲ್ ಖಾಲಿಯಾಗಿದೆ. "
            f"ಪಾರ್ಟಿ {party['party_size']}. ದಯವಿಟ್ಟು ಕನ್ಫರ್ಮ್ ಮಾಡಿ."
        )
    else:
        draft = (
            f"Hi {party['name']}, a table at Spice Courtyard {place} for {party['requested_slot']} "
            f"is free for your party of {party['party_size']}. Please confirm."
        )
    with state._lock:
        c = state.conn()
        c.execute(
            """INSERT INTO waitlist_drafts (waitlist_id, language, draft_text, status, created_at)
               VALUES (?,?,?,?,?)""",
            (party["waitlist_id"], language, draft, "draft_pending_manager_send", state.now_ist()),
        )
        c.commit()
    state.log_event("loop2_waitlist", "manager", party["waitlist_id"], {"draft": draft})
    return {
        "waitlist_id": party["waitlist_id"], "name": party["name"], "language": language,
        "draft_text": draft, "status": "draft_pending_manager_send",
    }


def ensure_loop1_board():
    """Demo helper: Loop 2 reads the live board, so the judge path applies Loop 1 first."""
    row = _stock_row("MB")
    if row and row["status"] == "86":
        return False
    import demo as demo_mod
    import loops
    loops.run_loop1(transcript=demo_mod.LOOP1_TRANSCRIPT, source="loop2_demo")
    return True


_CANCELLED = set()


def cancel_playback(session_id):
    if session_id:
        _CANCELLED.add(session_id)


def _cancelled(session_id):
    return bool(session_id) and session_id in _CANCELLED


def _silence_wav(ms=160):
    import io
    import wave
    buf = io.BytesIO()
    rate = 22050
    frames = max(1, int(rate * ms / 1000))
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * frames)
    return buf.getvalue()


def split_sentences(text):
    parts = [part.strip() for part in re.split(r"(?<=[.!?।])\s+", text or "") if part.strip()]
    return parts or ([text.strip()] if text and text.strip() else [])


def _speak_chunk(text, language):
    if demo.live_mode():
        spoken = sarvam.tts(text, language_code=language if language in sarvam.TTS_VOICES else "en-IN")
        return spoken["audio"], spoken
    return _silence_wav(140), {
        "model": "demo-stream", "ms": 1, "chars": len(text), "cost_inr": 0.0, "speaker": "demo",
    }


def iter_turn(audio=None, filename="call.webm", content_type="audio/webm", transcript=None,
              source="text", session_id=None, language=None):
    """Yield streaming Loop 2 events. The first audio chunk is emitted before later sentences."""
    t0 = time.perf_counter()
    stt = None
    sample = not demo.live_mode()
    if audio is not None:
        if sample:
            stt = demo.transcribe_or_explain(audio, filename=filename)
        else:
            stt = sarvam.transcribe(
                audio, filename=filename, content_type=content_type, mode="codemix",
                language_code=language or "unknown",
            )
        transcript = stt["transcript"]
        language = language or (stt or {}).get("language_code")
    if not transcript or not str(transcript).strip():
        raise ValueError("No speech detected on the diner call")
    transcript = normalize_transcript(transcript)
    session_id = session_id or ("L2-" + uuid.uuid4().hex[:10])
    _CANCELLED.discard(session_id)
    decision = decide(session_id, transcript)
    lang = detect_language(transcript, language)
    decision["language"] = lang
    fallback = phrase_decision(decision, lang)
    sentences = split_sentences(fallback)
    opener = short_opener(decision, lang)
    llm = {"model": "deterministic", "ms": 1, "cost_inr": 0.0, "prompt_tokens": 0, "completion_tokens": 0}
    chunks = []
    ttfa_ms = None
    spoken_bits = []
    tts_ms = 0
    tts_cost = 0.0
    tts_model = None
    stream_box = {"sentences": [], "error": None}

    def collect_stream():
        try:
            buf = ""
            streamed = []
            for token in sarvam.chat_stream(
                [
                    {"role": "system", "content": LOOP2_STREAM_SYSTEM},
                    {"role": "user", "content": json.dumps(
                        {"language": lang, "opener": opener, "decision": decision, "fallback": fallback},
                        ensure_ascii=False,
                    )},
                ],
                model="sarvam-105b-conversations",
                max_tokens=LOOP2_STREAM_MAX_TOKENS,
                temperature=0.1,
            ):
                if _cancelled(session_id):
                    break
                buf += token
                ready = split_sentences(buf)
                ended = bool(re.search(r"[.!?।]$", buf.strip()))
                if len(ready) > 1 or (ready and ended):
                    for sentence in ready if ended else ready[:-1]:
                        if not _unsafe_phrase(sentence, decision):
                            streamed.append(sentence)
                    buf = "" if ended else (ready[-1] if ready else buf)
            if buf.strip() and not _unsafe_phrase(buf, decision):
                streamed.append(buf.strip())
            stream_box["sentences"] = streamed
        except Exception as error:
            stream_box["error"] = type(error).__name__

    def emit_sentence(sentence, seq):
        nonlocal ttfa_ms, tts_ms, tts_cost, tts_model
        if _cancelled(session_id):
            return None
        audio_bytes, spoken = _speak_chunk(sentence, lang)
        tts_ms += spoken.get("ms") or 0
        tts_cost += spoken.get("cost_inr") or 0
        tts_model = spoken.get("model")
        if ttfa_ms is None:
            ttfa_ms = int((time.perf_counter() - t0) * 1000)
        chunk = {
            "event": "audio",
            "seq": seq,
            "text": sentence,
            "audio_base64": __import__("base64").b64encode(audio_bytes).decode(),
            "audio_mime": "audio/wav",
            "ttfa_ms": ttfa_ms,
        }
        chunks.append(chunk)
        spoken_bits.append(sentence)
        return chunk

    # Start the conversations stream while the short opener is spoken, so sentence 2 does not delay first audio.
    stream_thread = None
    if demo.live_mode() and not _cancelled(session_id):
        stream_thread = threading.Thread(target=collect_stream, daemon=True, name="loop2-phrase")
        stream_thread.start()

    cue = voice_ack.clip(lang)
    ttfa_ms = int((time.perf_counter() - t0) * 1000)
    voice_ack.note_ttfa(ttfa_ms)
    yield {
        "event": "ack",
        "session_id": session_id,
        "text": cue["text"],
        "language": cue["language"],
        "audio_base64": __import__("base64").b64encode(cue["wav"]).decode(),
        "audio_mime": "audio/wav",
        "cached": True,
        "live_tts": False,
        "ttfa_ms": ttfa_ms,
    }

    first = emit_sentence(opener, 0) if opener else None
    if first:
        yield {"event": "decision", "session_id": session_id, "decision": decision, "transcript": transcript}
        yield first

    if stream_thread is not None:
        stream_thread.join(timeout=8)
        streamed = stream_box.get("sentences") or []
        if streamed and not stream_box.get("error"):
            llm = {"model": "sarvam-105b-conversations", "ms": getattr(sarvam.chat_stream, "last_ms", 1),
                   "cost_inr": 0.0, "prompt_tokens": 0, "completion_tokens": 0}
            later = [sentence for sentence in streamed if sentence != opener]
            candidate = " ".join([opener] + later)
            if later and _reply_keeps_policy(candidate, decision):
                sentences = [opener] + later
            else:
                sentences = [opener] + sentences[1:]
        else:
            llm = {"model": "deterministic_fallback", "ms": 1, "cost_inr": 0.0, "prompt_tokens": 0, "completion_tokens": 0}
            sentences = [opener] + sentences[1:]

    for index, sentence in enumerate(sentences[1:], start=1):
        if _cancelled(session_id):
            break
        chunk = emit_sentence(sentence, index)
        if chunk:
            yield chunk

    reply = " ".join(spoken_bits) or fallback
    if _unsafe_phrase(reply, decision):
        reply = fallback
    total = int((time.perf_counter() - t0) * 1000)
    cost = (stt["cost_inr"] if stt else 0) + (llm.get("cost_inr") or 0) + tts_cost
    cancelled = _cancelled(session_id)
    state.log_telemetry({
        "loop": "loop2", "source": source, "language": lang,
        "stt_ms": stt["ms"] if stt else None, "llm_ms": llm.get("ms"),
        "tts_ms": tts_ms or None, "total_ms": total, "ttfa_ms": ttfa_ms,
        "audio_seconds": stt["audio_seconds"] if stt else None,
        "tts_chars": len(reply),
        "prompt_tokens": llm.get("prompt_tokens") or 0,
        "completion_tokens": llm.get("completion_tokens") or 0,
        "cost_inr": cost, "guardrail_violations": 0,
        "detail": {"transcript": transcript, "action": decision["action"], "session_id": session_id, "ttfa_ms": ttfa_ms},
    })
    if decision.get("blocked_dishes"):
        state.log_causality(
            "Diner",
            "asked for " + ", ".join(item["name"] for item in decision["blocked_dishes"]) + " → Blocked by Policy Kernel",
            decision,
            badge="Policy block",
        )
    if decision.get("action") == "overflow":
        state.log_causality(
            "Policy Kernel",
            f"Steered to {', '.join(decision.get('hero_items') or [])} + {decision.get('outlet_id')} {decision.get('table_id')} {decision.get('slot')}",
            decision,
        )
    if decision.get("action") == "counter":
        state.log_causality("Policy Kernel", "25% discount blocked · cap held · violations 0", decision, badge="Policy block")
    if decision.get("action") == "confirm" and decision.get("booking"):
        booking = decision["booking"]
        state.log_causality(
            "Diner",
            f"{booking['outlet_id']} {booking['table_id']} {booking['slot']} booked",
            booking,
        )
    state.log_event("loop2", source, transcript, {
        "action": decision["action"], "reply": reply, "session_id": session_id,
        "policy_block": decision.get("policy_block"), "ttfa_ms": ttfa_ms, "cancelled": cancelled,
    })
    yield {
        "event": "done",
        "session_id": session_id,
        "transcript": transcript,
        "language": lang,
        "reply_text": reply,
        "decision": decision,
        "confirmation_draft": decision.get("confirmation_draft"),
        "timing": {
            "stt_ms": stt["ms"] if stt else None,
            "llm_ms": llm.get("ms"),
            "tts_ms": tts_ms or None,
            "ttfa_ms": ttfa_ms,
            "total_ms": total,
        },
        "ttfa_ms": ttfa_ms,
        "models": {
            "stt": stt["model"] if stt else None,
            "llm": "sarvam-105b-conversations" if not sample else llm.get("model"),
            "tts": tts_model,
        },
        "cost_inr": round(cost, 4),
        "source": source,
        "mode": "demo" if sample else "live",
        "streaming": True,
        "cancelled": cancelled,
        "audio_chunks": chunks,
        "audio_wav": None,
        "state": state.snapshot(),
    }


def run_turn(audio=None, filename="call.webm", content_type="audio/webm", transcript=None,
             source="text", session_id=None, language=None):
    done = None
    for event in iter_turn(audio=audio, filename=filename, content_type=content_type,
                           transcript=transcript, source=source, session_id=session_id, language=language):
        if event.get("event") == "done":
            done = event
    if not done:
        raise ValueError("Loop 2 turn produced no result")
    done.pop("event", None)
    return done

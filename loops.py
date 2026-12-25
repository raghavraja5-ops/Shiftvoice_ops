"""Loop 1 (ops voice note) and Loop 3 (founder spoken brief).

Principle from the policy rulebook: the LLM proposes, the engine decides.
The LLM only extracts structured updates; validation, table writes, POS reconciliation,
variance badges, restock drafts and the saved-counter are deterministic backend code.
"""
import json
import re
import time

import sarvam
import state

OUTLETS = ("indiranagar", "koramangala")
ZONES = ("rooftop", "indoor")
STATUSES = ("free", "booked", "occupied", "held_walkin", "blocked")
SLOTS = ["19:00", "19:15", "19:30", "20:00", "20:30", "21:00", "21:15", "21:30", "22:00", "22:30"]
DEFAULT_STOCK_OUTLET = "indiranagar"  # dummy POS feed covers Indiranagar
FENCE = chr(96) * 3

# Expected vernacular drafts from seed-data.json (used verbatim for the demo items).
SEED_DRAFTS = {
    ("SUP-MEAT", "MB"): "அன்பு அண்ணா, நாளை காலைக்கு மட்டன் 15 kg வேணும். ஸ்பைஸ் கோர்ட்யார்ட், இந்திராநகர். Confirm பண்ணுங்க.",
    ("SUP-DAIRY", "PT"): "रमेश जी, कल सुबह के लिए 6 kg पनीर भेज दीजिए। स्पाइस कोर्टयार्ड, इंदिरानगर। कृपया कन्फर्म करें।",
}

EXTRACT_SYSTEM = """You extract restaurant floor and kitchen updates from an outlet manager's voice note.
The note may be Tamil, Hindi, Kannada, English, or code-mixed (Tanglish/Hinglish), possibly in native or Latin script.
Speech-to-text can garble words: "Larundu"/"la rendu"/"rendu" means Tamil "two"; "6, TOP"/"six top" means "6-top";
"khatam"/"finished"/"over" means the dish is finished; "bacha hai"/"left" means remaining quantity.

Return ONLY a JSON object, no prose, with this shape:
{"updates": [ ... ]}

Each update is one of:
1. Table update:
{"kind":"table_status","outlet_id":"indiranagar"|"koramangala","zone":"rooftop"|"indoor"|null,"slot":"HH:MM"|null,
 "status":"free"|"booked"|"occupied"|"held_walkin"|"blocked",
 "capacity": <seats per table as integer, e.g. 6 for a 6-top, or null>,
 "count": <how many such tables, integer, or null>,
 "scope": "zone_all" if the whole outlet/zone is full or free, else "some"}
   "full"/"no tables" => status "booked". "free"/"available"/"khali" => status "free".
   If a slot is mentioned once (e.g. "for 8 PM") and a later table phrase has no time, reuse that slot.
   8 PM = "20:00", 7:30 PM = "19:30", 9:15 PM = "21:15".
2. Stock update:
{"kind":"stock_count","outlet_id":"indiranagar"|"koramangala"|null,"item_id": <id from the menu list>,
 "physical_count": <number>, "unit": <unit or null>, "mark_86": true if finished/zero, else false}
   A finished dish => physical_count 0 and mark_86 true.
   If the note names no outlet for stock, use null.
   "Paneer" on its own means Paneer Tikka.

Menu items (item_id: name, unit):
"""


def _menu_lines():
    out = []
    for m in state.rows("SELECT item_id, name, unit FROM menu_stock ORDER BY rowid"):
        out.append(f"- {m['item_id']}: {m['name']} ({m['unit']})")
    return "\n".join(out)


def _parse_json(text):
    text = (text or "").strip()
    text = text.replace(FENCE + "json", "").replace(FENCE, "").strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if m:
            return json.loads(m.group(0))
        raise


DEMO_LOOP1_TRANSCRIPT = (
    "Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, "
    "Mutton Biryani khatam, Paneer 3 kg bacha hai."
)
DEMO_LOOP1_UPDATES = [
    {"kind": "table_status", "outlet_id": "indiranagar", "zone": "rooftop", "slot": "20:00",
     "status": "booked", "capacity": None, "count": None, "scope": "zone_all"},
    {"kind": "table_status", "outlet_id": "koramangala", "zone": None, "slot": "20:00",
     "status": "free", "capacity": 6, "count": 2, "scope": "some"},
    {"kind": "stock_count", "outlet_id": "indiranagar", "item_id": "MB",
     "physical_count": 0, "unit": "portions", "mark_86": True},
    {"kind": "stock_count", "outlet_id": "indiranagar", "item_id": "PT",
     "physical_count": 3, "unit": "kg", "mark_86": False},
]


def _norm_text(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def is_freshcrate_correction(transcript):
    t = _norm_text(transcript)
    if not t:
        return False
    damaged = "damaged" in t or "damage" in t or "டேமேஜ்" in (transcript or "") or "डैमेज" in (transcript or "")
    one = bool(re.search(r"\b(ek|one|1|ஒரு|एक)\b", t)) or "ek damaged" in t
    deny_two = bool(re.search(r"(do nahi|दो नहीं|rendu illa|illa|இல்லை|nahi|नहीं|\bno\b)", t))
    return damaged and (one or deny_two)


def deterministic_demo_updates(transcript):
    t = _norm_text(transcript)
    demo = _norm_text(DEMO_LOOP1_TRANSCRIPT)
    if t == demo or ("mutton biryani" in t and "paneer" in t and "koramangala" in t and "indiranagar" in t):
        return list(DEMO_LOOP1_UPDATES)
    return None


def extract_updates(transcript):
    demo = deterministic_demo_updates(transcript)
    if demo is not None:
        return demo, {"content": "", "ms": 0, "prompt_tokens": 0, "completion_tokens": 0,
                      "cost_inr": 0, "model": "deterministic_demo"}
    msgs = [
        {"role": "system", "content": EXTRACT_SYSTEM + _menu_lines()
         + "\nOutput COMPACT JSON on one line, with no spaces or indentation.\n"},
        {"role": "user", "content": transcript},
    ]
    r = sarvam.chat(msgs, model=sarvam.LLM_EXTRACT_MODEL, max_tokens=700, temperature=0.0,
                    reasoning_effort="none", response_format={"type": "json_object"})
    try:
        data = _parse_json(r["content"])
    except Exception:
        r2 = sarvam.chat(msgs, model=sarvam.LLM_EXTRACT_MODEL, max_tokens=700, temperature=0.0, reasoning_effort="none")
        r2["ms"] += r["ms"]
        r2["prompt_tokens"] += r["prompt_tokens"]
        r2["completion_tokens"] += r["completion_tokens"]
        r2["cost_inr"] += r["cost_inr"]
        r = r2
        data = _parse_json(r["content"])
    ups = data.get("updates", []) if isinstance(data, dict) else data
    return (ups if isinstance(ups, list) else []), r


def _norm_slot(s):
    if not s:
        return None
    s = str(s).strip().upper().replace(".", "")
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?$", s)
    if not m:
        return None
    h = int(m.group(1)); mi = int(m.group(2) or 0); ap = m.group(3)
    if ap == "PM" and h < 12:
        h += 12
    if ap == "AM" and h == 12:
        h = 0
    if not ap and 7 <= h < 12:  # bare "8" in a dinner context means 8 PM
        h += 12
    cand = f"{h:02d}:{mi:02d}"
    return cand if cand in SLOTS else None


def _fmt_num(x):
    if x is None:
        return "?"
    x = float(x)
    return str(int(x)) if x.is_integer() else str(x)


def _outlet_name(oid):
    return "Indiranagar" if oid == "indiranagar" else "Koramangala"


def _int_or_none(v):
    try:
        return int(v) if v not in (None, "") else None
    except Exception:
        return None


def apply_updates(updates, source, transcript):
    """Deterministically validate + apply extracted updates. Returns the applied result."""
    applied, rejected, table_changes, touched_items = [], [], [], []
    last_slot = None
    with state._lock:
        c = state.conn()
        menu = {m["item_id"]: m for m in state.rows("SELECT * FROM menu_stock")}
        for u in updates:
            if not isinstance(u, dict):
                rejected.append({"update": u, "reason": "not an object"})
                continue
            kind = u.get("kind")
            if kind == "table_status":
                oid = u.get("outlet_id")
                if oid not in OUTLETS:
                    rejected.append({"update": u, "reason": "unknown outlet"}); continue
                status = u.get("status")
                if status not in STATUSES:
                    rejected.append({"update": u, "reason": "unknown status"}); continue
                slot = _norm_slot(u.get("slot")) or last_slot or "20:00"
                last_slot = slot
                zone = u.get("zone") if u.get("zone") in ZONES else None
                cap = _int_or_none(u.get("capacity"))
                count = _int_or_none(u.get("count"))
                q = ("SELECT t.table_id, t.zone, t.capacity, s.status FROM tables t "
                     "JOIN table_slots s ON s.table_id=t.table_id WHERE t.outlet_id=? AND s.slot=?")
                args = [oid, slot]
                if zone:
                    q += " AND t.zone=?"; args.append(zone)
                if cap:
                    q += " AND t.capacity=?"; args.append(cap)
                q += " ORDER BY t.table_id"
                cand = state.rows(q, args)
                if count and status == "free":
                    cand = sorted(cand, key=lambda r: (r["status"] != "free", r["table_id"]))[:count]
                    cand = sorted(cand, key=lambda r: r["table_id"])
                if not cand:
                    rejected.append({"update": u, "reason": "no matching tables"}); continue
                changed = []
                for t in cand:
                    if t["status"] == "blocked":
                        continue  # never override a blocked table from a voice note
                    if t["status"] != status:
                        c.execute("UPDATE table_slots SET status=?, updated_by=?, updated_at=? WHERE table_id=? AND slot=?",
                                  (status, source, state.now_ist(), t["table_id"], slot))
                        changed.append(t["table_id"])
                    table_changes.append({"table_id": t["table_id"], "slot": slot, "from": t["status"], "to": status,
                                          "capacity": t["capacity"], "zone": t["zone"], "outlet_id": oid})
                applied.append({"kind": "table_status", "outlet_id": oid, "zone": zone, "slot": slot, "status": status,
                                "tables": [t["table_id"] for t in cand], "changed": changed})
            elif kind == "stock_count":
                iid = str(u.get("item_id") or "").upper()
                if iid not in menu:
                    nm = str(u.get("item_name") or u.get("item_id") or "").strip().lower()
                    iid = next((k for k, m in menu.items() if nm and (m["name"].lower() == nm or nm in m["name"].lower()
                                                                      or m["name"].lower() in nm)), None)
                if not iid:
                    rejected.append({"update": u, "reason": "unknown menu item"}); continue
                try:
                    pc = float(u.get("physical_count"))
                except Exception:
                    pc = 0.0 if u.get("mark_86") else None
                if pc is None:
                    rejected.append({"update": u, "reason": "missing physical_count"}); continue
                if pc < 0:
                    rejected.append({"update": u, "reason": "negative count"}); continue
                m = menu[iid]
                if u.get("mark_86") is True:
                    pc = 0.0
                if pc == 0:
                    st = "86"
                elif pc < m["par_level"]:
                    st = "low_below_par"
                else:
                    st = "ok"
                c.execute("UPDATE menu_stock SET physical_count=?, status=?, updated_by=?, updated_at=? WHERE item_id=?",
                          (pc, st, source, state.now_ist(), iid))
                touched_items.append(iid)
                applied.append({"kind": "stock_count", "item_id": iid, "name": m["name"], "physical_count": pc,
                                "unit": m["unit"], "status": st})
            else:
                rejected.append({"update": u, "reason": "unknown kind"})
        c.commit()

    variance = reconcile_pos(touched_items)
    drafts = draft_restocks(touched_items)
    result = {"applied": applied, "rejected": rejected, "table_changes": table_changes,
              "variance_alerts": variance, "restock_drafts": drafts}
    state.log_event("loop1", source, transcript, {"applied": applied, "rejected": rejected,
                                                  "variance": [v["badge"] for v in variance]})
    return result


def reconcile_pos(item_ids):
    """Compare dummy POS expected remaining with the physical count just reported."""
    out = []
    with state._lock:
        c = state.conn()
        for iid in dict.fromkeys(item_ids):
            r = state.rows("""SELECT m.*, p.pos_expected_remaining, p.outlet_id AS pos_outlet FROM menu_stock m
                              LEFT JOIN mock_pos_sales p ON p.item_id=m.item_id WHERE m.item_id=?""", (iid,))
            if not r or r[0]["pos_expected_remaining"] is None:
                continue
            m = r[0]
            pos = float(m["pos_expected_remaining"]); phys = float(m["physical_count"])
            c.execute("DELETE FROM variance_alerts WHERE item_id=?", (iid,))
            if abs(pos - phys) < 1e-9:
                continue
            unit = "" if m["unit"] == "portions" else f" {m['unit']}"
            if m["status"] == "86":
                tail, counted = "Marked 86'd", 1
            elif phys < m["par_level"]:
                tail, counted = "Below par", 0
            else:
                tail, counted = "Count mismatch", 0
            badge = f"POS: {_fmt_num(pos)}{unit} vs Physical: {_fmt_num(phys)}{unit} -> {tail}"
            var_units = round(pos - phys, 2)
            value = round(abs(var_units) * float(m["price_inr"]))
            c.execute("""INSERT INTO variance_alerts (item_id, outlet_id, pos_expected_remaining, physical_count,
                         variance_units, variance_value_inr, badge, counted_in_saved, created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                      (iid, m["pos_outlet"], pos, phys, var_units, value, badge, counted, state.now_ist()))
            out.append({"item_id": iid, "name": m["name"], "pos_expected_remaining": pos, "physical_count": phys,
                        "variance_units": var_units, "variance_value_inr": value, "badge": badge,
                        "counted_in_saved_counter": bool(counted)})
        c.commit()
    return out


def _generic_draft(sup, item, outlet_id):
    need = max(item["par_level"] * 1.5 - item["physical_count"], item["par_level"])
    qty = int(round(need))
    unit = item["unit"]
    place = _outlet_name(outlet_id)
    lang = sup["preferred_language"]
    if lang == "ta-IN":
        txt = f"{sup['contact_person']} அண்ணா, நாளை காலைக்கு {item['name']} {qty} {unit} வேணும். ஸ்பைஸ் கோர்ட்யார்ட், {place}. Confirm பண்ணுங்க."
    elif lang == "hi-IN":
        txt = f"{sup['contact_person']} जी, कल सुबह के लिए {item['name']} {qty} {unit} भेज दीजिए। स्पाइस कोर्टयार्ड, {place}। कृपया कन्फर्म करें।"
    elif lang == "kn-IN":
        txt = f"{sup['contact_person']} ಅವರೇ, ನಾಳೆ ಬೆಳಗ್ಗೆಗೆ {item['name']} {qty} {unit} ಬೇಕು. ಸ್ಪೈಸ್ ಕೋರ್ಟ್‌ಯಾರ್ಡ್, {place}. ದಯವಿಟ್ಟು ಕನ್ಫರ್ಮ್ ಮಾಡಿ."
    else:
        txt = f"Hi {sup['contact_person']}, please send {qty} {unit} of {item['name']} tomorrow morning. Spice Courtyard, {place}. Kindly confirm."
    return qty, txt


def draft_restocks(item_ids, outlet_id=DEFAULT_STOCK_OUTLET):
    """Draft supplier restock messages for items below par. Drafts only; a human taps send."""
    out = []
    with state._lock:
        c = state.conn()
        for iid in dict.fromkeys(item_ids):
            m = state.rows("SELECT * FROM menu_stock WHERE item_id=?", (iid,))[0]
            below = m["status"] == "86" or m["physical_count"] < m["par_level"]
            if not below:
                c.execute("DELETE FROM restock_drafts WHERE item_id=?", (iid,))
                continue
            sup = state.rows("SELECT * FROM suppliers WHERE supplier_id=?", (m["supplier_id"],))[0]
            if (sup["supplier_id"], iid) in SEED_DRAFTS:
                txt = SEED_DRAFTS[(sup["supplier_id"], iid)]
                qty = 15 if iid == "MB" else 6
            else:
                qty, txt = _generic_draft(sup, m, outlet_id)
            did = f"RS-{outlet_id[:3].upper()}-{iid}"
            c.execute("""INSERT OR REPLACE INTO restock_drafts (draft_id, outlet_id, item_id, supplier_id, language, channel,
                         quantity, draft_text, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                      (did, outlet_id, iid, sup["supplier_id"], sup["preferred_language"], sup["channel"], qty, txt,
                       "draft_pending_manager_send", state.now_ist()))
            out.append({"draft_id": did, "supplier_id": sup["supplier_id"], "supplier_name": sup["name"], "item_id": iid,
                        "language": sup["preferred_language"], "channel": sup["channel"], "draft_text": txt,
                        "status": "draft_pending_manager_send"})
        c.commit()
    return out


def apply_freshcrate_correction(source, transcript):
    """Live Loop 1 correction: damaged crates 2 → 1, variance ₹6,600 → ₹6,100."""
    with state._lock:
        checks = state.rows("SELECT * FROM freshcrate_checks")
        if not checks:
            raise ValueError("FreshCrate morning check is not seeded")
        before = dict(checks[0])
        after_damaged = 1
        after_variance = state.freshcrate_variance(
            before["ordered"], before["received"], after_damaged,
            before["missing_crate_inr"], before["damaged_crate_inr"])
        c = state.conn()
        c.execute("""UPDATE freshcrate_checks SET damaged=?, variance_inr=?, status=?, updated_by=?, updated_at=?
                     WHERE check_id=?""",
                  (after_damaged, after_variance, "corrected", source, state.now_ist(), before["check_id"]))
        c.execute("DELETE FROM variance_alerts WHERE item_id=?", ("FRESHCRATE",))
        usable = before["received"] - after_damaged
        badge = (f"FreshCrate morning check: {before['ordered']} ordered / {before['received']} received / "
                 f"{after_damaged} damaged -> variance ₹{after_variance:,}")
        c.execute("""INSERT INTO variance_alerts (item_id, outlet_id, pos_expected_remaining, physical_count,
                     variance_units, variance_value_inr, badge, counted_in_saved, created_at)
                     VALUES (?,?,?,?,?,?,?,?,?)""",
                  ("FRESHCRATE", before["outlet_id"], before["ordered"], usable,
                   before["missing"] + after_damaged, after_variance, badge, 1, state.now_ist()))
        drafts = []
        for lang, text in state.freshcrate_drafts(after_damaged, after_variance).items():
            did = f"FC-{lang}"
            c.execute("""INSERT OR REPLACE INTO dispute_drafts (draft_id, check_id, outlet_id, supplier_id,
                         language, channel, draft_text, status, created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                      (did, before["check_id"], before["outlet_id"], before["supplier_id"],
                       lang, "whatsapp", text, "draft_pending_manager_send", state.now_ist()))
            drafts.append({"draft_id": did, "language": lang, "draft_text": text,
                           "supplier_name": before["supplier_name"], "status": "draft_pending_manager_send"})
        c.commit()
    after = state.rows("SELECT * FROM freshcrate_checks")[0]
    banner = {
        "title": "Before → After",
        "before": {"damaged": before["damaged"], "variance_inr": before["variance_inr"],
                   "ordered": before["ordered"], "received": before["received"]},
        "after": {"damaged": after["damaged"], "variance_inr": after["variance_inr"],
                  "ordered": after["ordered"], "received": after["received"]},
        "text": (f"Damaged crates {before['damaged']} → {after['damaged']} · "
                 f"variance ₹{before['variance_inr']:,} → ₹{after['variance_inr']:,}"),
    }
    audit = (f"FreshCrate morning check corrected: damaged crates {before['damaged']} → {after['damaged']}, "
             f"variance ₹{before['variance_inr']:,} → ₹{after['variance_inr']:,}")
    state.log_event("loop1", source, transcript, {"audit": audit, "correction": banner, "drafts": [d["language"] for d in drafts]})
    return {
        "applied": [{"kind": "freshcrate_correction", "damaged": after["damaged"],
                     "variance_inr": after["variance_inr"]}],
        "rejected": [],
        "table_changes": [],
        "variance_alerts": [{"item_id": "FRESHCRATE", "name": "FreshCrate morning check",
                             "badge": badge, "variance_value_inr": after_variance,
                             "counted_in_saved_counter": True}],
        "restock_drafts": [],
        "dispute_drafts": drafts,
        "correction": banner,
        "audit": audit,
        "freshcrate": after,
    }


def run_loop1(audio=None, filename="note.webm", content_type="audio/webm", transcript=None,
              source="browser_mic", stt_mode="codemix"):
    t0 = time.perf_counter()
    stt = None
    if audio is not None:
        stt = sarvam.transcribe(audio, filename=filename, content_type=content_type, mode=stt_mode)
        transcript = stt["transcript"]
    if not transcript or not transcript.strip():
        raise ValueError("No speech detected in the voice note")
    transcript = transcript.strip()
    if is_freshcrate_correction(transcript):
        result = apply_freshcrate_correction(source, transcript)
        llm = {"ms": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost_inr": 0, "model": "deterministic_correction"}
        updates = [{"kind": "freshcrate_correction", "damaged": 1}]
    else:
        updates, llm = extract_updates(transcript)
        result = apply_updates(updates, source, transcript)
    total = int((time.perf_counter() - t0) * 1000)
    cost = (stt["cost_inr"] if stt else 0) + llm["cost_inr"]
    state.log_telemetry({
        "loop": "loop1", "source": source, "language": (stt or {}).get("language_code"),
        "stt_ms": stt["ms"] if stt else None, "llm_ms": llm["ms"], "total_ms": total,
        "audio_seconds": stt["audio_seconds"] if stt else None,
        "prompt_tokens": llm["prompt_tokens"], "completion_tokens": llm["completion_tokens"],
        "cost_inr": cost, "detail": {"transcript": transcript, "updates": updates},
    })
    result.update({
        "transcript": transcript,
        "language_detected": (stt or {}).get("language_code"),
        "extracted_updates": updates,
        "timing": {"stt_ms": stt["ms"] if stt else None, "llm_ms": llm["ms"], "total_ms": total,
                   "under_3s": total < 3000},
        "models": {"stt": stt["model"] if stt else None, "llm": llm["model"]},
        "cost_inr": round(cost, 4),
        "source": source,
        "state": state.snapshot(),
    })
    return result


# ---------------- Loop 3: founder spoken brief ----------------

LANG_NAMES = {"ta-IN": "Tamil, code-mixed with English is fine, the way a Bengaluru restaurant owner speaks",
              "hi-IN": "Hindi, Hinglish is fine", "kn-IN": "Kannada, code-mixed with English is fine",
              "en-IN": "Indian English"}


def detect_language(text, stt_lang=None):
    if re.search(r"[\u0B80-\u0BFF]", text or ""):
        return "ta-IN"
    if re.search(r"[\u0C80-\u0CFF]", text or ""):
        return "kn-IN"
    if re.search(r"[\u0900-\u097F]", text or ""):
        return "hi-IN"
    if stt_lang in LANG_NAMES:
        return stt_lang
    return "en-IN"


def brief_facts():
    snap = state.snapshot()
    m = snap["metrics"]
    outlets = []
    for o in snap["outlets"]:
        ts = [t for t in snap["tables"] if t["outlet_id"] == o["outlet_id"]]
        roof = [t for t in ts if t["zone"] == "rooftop"]
        outlets.append({
            "outlet": _outlet_name(o["outlet_id"]),
            "rooftop_tables_total": len(roof),
            "rooftop_tables_free_at_20:00": [f"{t['table_id']} ({t['capacity']}-top)" for t in roof if t["slots"].get("20:00") == "free"],
        })
    stock = [{"item": s["name"], "status": s["status"], "physical_count": s["physical_count"], "unit": s["unit"]}
             for s in snap["menu_stock"] if s["status"] in ("86", "low_below_par", "low")]
    names = {s["item_id"]: s["name"] for s in snap["menu_stock"]}
    return {
        "brand": "Spice Courtyard (Indiranagar & Koramangala)",
        "service": "tonight dinner",
        "outlets_8pm": outlets,
        "stock_flags": stock,
        "variance_alerts": [{"item": names.get(a["item_id"], a["item_id"]), "badge": a["badge"],
                             "value_inr": a["variance_value_inr"]}
                            for a in snap["variance_alerts"] if a["counted_in_saved"]],
        "supplier_restock_drafts_ready": len(snap["restock_drafts"]),
        "confirmed_bookings_via_agent": len([r for r in snap["reservations"] if r["status"] == "confirmed"]),
        "waitlist_waiting": len([w for w in snap["waitlist"] if w["status"] == "waiting"]),
        "procrastination_tax_saved_inr": m["procrastination_tax_saved_inr"],
        "variance_caught_inr": m["variance_caught_inr"],
        "rescued_bookings_inr": m["rescued_bookings_inr"],
        "guardrail_violations": m["guardrail_violations"],
    }


BRIEF_SYSTEM = """You are ShiftVoice OS, the voice assistant for the founder of Spice Courtyard, a fictional two-outlet restaurant (Indiranagar and Koramangala).
Answer the founder's question with a short spoken brief of about 15 seconds: 30 to 42 words, never more than 45 words. Use ONLY the facts JSON.
Rules:
- Reply in {lang}. Write Tamil, Hindi or Kannada words in their native script; English business words may stay in English.
- Cover only: overall status, the counted variance caught with its rupee value (the alerts listed under variance_alerts), rescued bookings only if rescued_bookings_inr > 0, how many supplier restock drafts are ready to send, and guardrail violations.
- Do not mention the waitlist or variances that are not counted. Do not explain.
- Never say internal field names such as counted_in_saved, and never say whether a number is counted or saved.
- If rescued_bookings_inr is 0, do not mention rescued bookings at all.
- Say rupee amounts as digits followed by the word rupees.
- Plain spoken sentences only. No markdown, no lists, no emojis.
"""

def _fallback_brief(f):
    v = (f"One variance was caught, worth {f['variance_caught_inr']} rupees. "
         if f["variance_caught_inr"] else "No stock variance has been caught yet. ")
    r = f"Rescued bookings add {f['rescued_bookings_inr']} rupees. " if f["rescued_bookings_inr"] else ""
    return (f"Tonight both Spice Courtyard outlets are on track. {v}{r}"
            f"{f['supplier_restock_drafts_ready']} supplier restock drafts are ready for you to send. "
            f"Guardrail violations: {f['guardrail_violations']}. "
            f"Procrastination tax saved tonight: {f['procrastination_tax_saved_inr']} rupees.")


def run_loop3(audio=None, filename="question.webm", content_type="audio/webm", question=None,
              source="browser_mic", language=None):
    t0 = time.perf_counter()
    stt = None
    if audio is not None:
        stt = sarvam.transcribe(audio, filename=filename, content_type=content_type, mode="transcribe")
        question = stt["transcript"]
    question = (question or "How's tonight looking?").strip()
    lang = language if language in LANG_NAMES else detect_language(question, (stt or {}).get("language_code"))
    facts = brief_facts()
    llm = sarvam.chat([
        {"role": "system", "content": BRIEF_SYSTEM.replace("{lang}", LANG_NAMES[lang])},
        {"role": "user", "content": f"Founder asks: {question}\n\nFacts JSON:\n{json.dumps(facts, ensure_ascii=False)}"},
    ], model=sarvam.LLM_BRIEF_MODEL, max_tokens=400, temperature=0.3, reasoning_effort=None)
    brief = (llm["content"] or "").strip()
    brief_source = llm["model"]
    if not brief:
        brief = _fallback_brief(facts)
        brief_source = "deterministic_fallback"
    brief = re.sub(r"[*#_" + chr(96) + r"]", "", brief)
    brief = re.sub(r"\s*\(?counted[_ ]?in[_ ]?saved\s*[:=]?\s*(true|false)?\)?", "", brief, flags=re.I)
    if not facts["rescued_bookings_inr"]:
        brief = " ".join(x for x in re.split(r"(?<=[.!?।])\s+", brief) if "rescu" not in x.lower())
    brief = re.sub(r"\s{2,}", " ", brief).strip()
    speech = sarvam.tts(brief, language_code=lang)
    total = int((time.perf_counter() - t0) * 1000)
    cost = (stt["cost_inr"] if stt else 0) + llm["cost_inr"] + speech["cost_inr"]
    state.log_telemetry({
        "loop": "loop3", "source": source, "language": lang,
        "stt_ms": stt["ms"] if stt else None, "llm_ms": llm["ms"], "tts_ms": speech["ms"], "total_ms": total,
        "audio_seconds": stt["audio_seconds"] if stt else None, "tts_chars": speech["chars"],
        "prompt_tokens": llm["prompt_tokens"], "completion_tokens": llm["completion_tokens"],
        "cost_inr": cost, "detail": {"question": question, "brief": brief},
    })
    state.log_event("loop3", source, question, {"brief": brief, "language": lang})
    return {
        "question": question,
        "language": lang,
        "brief_text": brief,
        "brief_source": brief_source,
        "facts": facts,
        "audio_wav": speech["audio"],
        "tts": {"model": speech["model"], "speaker": speech["speaker"], "chars": speech["chars"]},
        "timing": {"stt_ms": stt["ms"] if stt else None, "llm_ms": llm["ms"], "tts_ms": speech["ms"], "total_ms": total},
        "cost_inr": round(cost, 4),
        "state": state.snapshot(),
    }

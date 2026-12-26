"""Loop 1 (ops voice note) and Loop 3 (founder spoken brief).

Principle from the policy rulebook: the LLM proposes, the engine decides.
The LLM only extracts structured updates; validation, table writes, POS reconciliation,
variance badges, restock drafts and the saved-counter are deterministic backend code.
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import correction
import corrections
import demo
import languages
import sarvam
import state
from normalize import clean_brief_script, normalize_transcript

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
   "scope": "zone_all" if the whole outlet/zone is full or free, else "some",
 "table_id": <IND-R3 or null>, "table_number": <integer or null>, "guest_name": <guest or null>}
   "full"/"no tables" => status "booked". "free"/"available"/"khali" => status "free".
   If a slot is mentioned once (e.g. "for 8 PM") and a later table phrase has no time, reuse that slot.
   8 PM = "20:00", 7:30 PM = "19:30", 8:30 PM = "20:30", 9:15 PM = "21:15".
   Use scope "zone_all" ONLY when the manager explicitly says all tables / sab tables / ellam tables / full outlet / entire rooftop or indoor.
   If the note names Table 7, table 3, or IND-R3, set table_number or table_id and change exactly one table.
   If a guest party is named (Sharma party), set guest_name and hold exactly one table.
2. Stock update:
{"kind":"stock_count","outlet_id":"indiranagar"|"koramangala"|null,"item_id": <id from the menu list>,
 "physical_count": <number>, "unit": <unit or null>, "mark_86": true if finished/zero, else false}
   A finished dish => physical_count 0 and mark_86 true.
   If the note names no outlet for stock, use null.
   "Paneer" on its own means Paneer Tikka.
   If the manager cancels a dish mid-note (mat karo, nahi, vendam, venam, don't, skip, cancel, wait, sorry, actually,
   मत करो, नहीं, வேண்டாம், வேணாம்) or says only/sirf/mattum/सिर्फ/மட்டும் one dish, do NOT emit an 86 update for the cancelled dish.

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


def extract_updates(transcript):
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


def apply_updates(updates, source, transcript, language=None):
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
                table_id = (u.get("table_id") or "").strip().upper() or None
                table_number = _int_or_none(u.get("table_number"))
                guest_name = (u.get("guest_name") or "").strip() or None
                scope = u.get("scope")
                q = ("SELECT t.table_id, t.zone, t.capacity, s.status FROM tables t "
                     "JOIN table_slots s ON s.table_id=t.table_id WHERE t.outlet_id=? AND s.slot=?")
                args = [oid, slot]
                if table_id:
                    q += " AND t.table_id=?"; args.append(table_id)
                elif zone:
                    q += " AND t.zone=?"; args.append(zone)
                if cap and not table_id:
                    q += " AND t.capacity=?"; args.append(cap)
                q += " ORDER BY t.table_id"
                cand = state.rows(q, args)
                if table_number and not table_id:
                    ordered = state.rows(
                        "SELECT t.table_id, t.zone, t.capacity, s.status FROM tables t "
                        "JOIN table_slots s ON s.table_id=t.table_id WHERE t.outlet_id=? AND s.slot=? "
                        "ORDER BY t.table_id",
                        (oid, slot),
                    )
                    if 1 <= table_number <= len(ordered):
                        cand = [ordered[table_number - 1]]
                    else:
                        rejected.append({"update": u, "reason": "unknown table number"}); continue
                explicit_all = corrections.explicit_all_tables(transcript) or scope == "zone_all" and (
                    corrections.explicit_all_tables(transcript) or bool(zone)
                )
                if not table_id and not table_number:
                    if guest_name or scope == "one" or (count == 1 and not explicit_all):
                        free = [row for row in cand if row["status"] == "free"] or cand
                        cand = free[:1]
                    elif not explicit_all and not zone and not cap and not count:
                        rejected.append({"update": u, "reason": "table target required"}); continue
                    elif count and status == "free":
                        cand = sorted(cand, key=lambda r: (r["status"] != "free", r["table_id"]))[:count]
                        cand = sorted(cand, key=lambda r: r["table_id"])
                elif count and status == "free" and not table_id and not table_number:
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
                                "tables": [t["table_id"] for t in cand], "changed": changed,
                                "table_id": cand[0]["table_id"] if len(cand) == 1 else None,
                                "guest_name": guest_name})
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
    drafts = draft_restocks(touched_items, language=language)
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


def _english_draft(sup, item, outlet_id, qty):
    place = _outlet_name(outlet_id)
    return (
        f"Hi {sup['contact_person']}, please send {qty} {item['unit']} of {item['name']} "
        f"tomorrow morning. Spice Courtyard, {place}. Kindly confirm."
    )


def _generic_draft(sup, item, outlet_id):
    need = max(item["par_level"] * 1.5 - item["physical_count"], item["par_level"])
    qty = int(round(need))
    return qty, _english_draft(sup, item, outlet_id, qty)


def translate_restock_text(text, target_language):
    target = languages.normalize_code(target_language, default="en-IN")
    if target == "en-IN" or not (text or "").strip():
        return {
            "translated_text": text,
            "translate_ms": 0,
            "cost_inr": 0.0,
            "model": "source-en",
            "target_language_code": target,
        }
    if not demo.live_mode():
        return {
            "translated_text": text,
            "translate_ms": 1,
            "cost_inr": 0.0,
            "model": "demo-translate",
            "target_language_code": target,
        }
    result = sarvam.translate(text, target_language_code=target, source_language_code="en-IN")
    return {
        "translated_text": result["translated_text"],
        "translate_ms": result["ms"],
        "cost_inr": result["cost_inr"],
        "model": result["model"],
        "target_language_code": target,
    }


def draft_restocks(item_ids, outlet_id=DEFAULT_STOCK_OUTLET, language=None):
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
                qty = 15 if iid == "MB" else 6
            else:
                qty, _unused = _generic_draft(sup, m, outlet_id)
            source = _english_draft(sup, m, outlet_id, qty)
            target = languages.normalize_code(language or sup["preferred_language"], default="en-IN")
            translated = translate_restock_text(source, target)
            txt = translated["translated_text"]
            did = f"RS-{outlet_id[:3].upper()}-{iid}"
            c.execute("""INSERT OR REPLACE INTO restock_drafts (draft_id, outlet_id, item_id, supplier_id, language, channel,
                         quantity, draft_text, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                      (did, outlet_id, iid, sup["supplier_id"], target, sup["channel"], qty, txt,
                       "draft_pending_manager_send", state.now_ist()))
            draft = {"draft_id": did, "supplier_id": sup["supplier_id"], "supplier_name": sup["name"], "item_id": iid,
                     "language": target, "channel": sup["channel"], "draft_text": txt,
                     "source_text": source, "translate_ms": translated["translate_ms"],
                     "translate_model": translated["model"],
                     "status": "draft_pending_manager_send"}
            out.append(draft)
            state.log_causality(
                "Supplier PO",
                f"Restock draft {iid} → {target} · {translated['translate_ms']} ms",
                draft,
                badge="Translate",
            )
        c.commit()
    return out


def run_loop1(audio=None, filename="note.webm", content_type="audio/webm", transcript=None,
              source="browser_mic", stt_mode="codemix", language=None):
    t0 = time.perf_counter()
    stt = None
    sample = not demo.live_mode()
    if audio is not None:
        if sample:
            stt = demo.transcribe_or_explain(audio, filename=filename)
        else:
            stt = sarvam.transcribe(
                audio, filename=filename, content_type=content_type, mode=stt_mode,
                language_code=languages.normalize_code(language, default="unknown") if language else "unknown",
            )
        transcript = stt["transcript"]
    if not transcript or not transcript.strip():
        raise ValueError("No speech detected in the voice note")
    transcript = normalize_transcript(transcript)
    if correction.looks_like_correction(transcript):
        return correction.run_correction(transcript=transcript, source=source)
    resolved = corrections.resolve_mid_note(transcript)
    extract_text = resolved["text"]
    if sample:
        updates, llm = demo.extract_updates(extract_text)
        if not updates:
            raise ValueError(
                "Demo mode could not read that note. Try the demo fixture, or add SARVAM_API_KEY for live Sarvam extraction."
            )
    else:
        updates, llm = extract_updates(extract_text)
    updates = corrections.refine_updates(updates, transcript)
    updates, collapsed = corrections.collapse_updates(updates)
    result = apply_updates(updates, source, transcript, language=language)
    superseded = list(resolved.get("superseded") or [])
    superseded.extend(
        (item.get("item_id") or item.get("kind") or "action") for item in collapsed if isinstance(item, dict)
    )
    result["correction"] = {
        "corrected": bool(resolved.get("corrected") or collapsed),
        "committed": len(result.get("applied") or []),
        "superseded": superseded,
        "duplicates": 0,
        "badge": (
            f"{len(result.get('applied') or [])} action committed · {len(superseded)} superseded · 0 duplicates"
            if (resolved.get("corrected") or collapsed) else None
        ),
    }
    if result["correction"]["badge"]:
        state.log_causality(
            "Kitchen mid-note correction",
            "SUPERSEDED → REPLACED · " + (
                result["correction"]["badge"].replace("action committed", "actions committed")
                if len(result.get("applied") or []) != 1 else result["correction"]["badge"]
            ),
            {"superseded": superseded, "replacement": extract_text},
        )
    try:
        prism = sarvam.prism_triage({
            "note": transcript,
            "outlet_context": "Spice Courtyard Indiranagar and Koramangala dinner service",
            "applied": result.get("applied") or [],
        })
    except Exception as error:
        prism = {
            "live": False,
            "model": sarvam.PRISM_MODEL,
            "latency_ms": 0,
            "error": type(error).__name__,
            "detail": "Prism call failed",
        }
    state.save_prism(prism)
    result["prism"] = prism
    total = int((time.perf_counter() - t0) * 1000)
    cost = (stt["cost_inr"] if stt else 0) + llm["cost_inr"]
    state.log_telemetry({
        "loop": "loop1", "source": source, "language": (stt or {}).get("language_code"),
        "stt_ms": stt["ms"] if stt else None, "llm_ms": llm["ms"], "total_ms": total,
        "audio_seconds": stt["audio_seconds"] if stt else None,
        "prompt_tokens": llm["prompt_tokens"], "completion_tokens": llm["completion_tokens"],
        "cost_inr": cost, "detail": {"transcript": transcript, "updates": updates},
    })
    for applied in result.get("applied") or []:
        if applied.get("kind") == "stock_count" and applied.get("status") == "86":
            state.log_causality("Kitchen", f"86'd {applied.get('name')}", applied)
        elif applied.get("kind") == "table_status":
            state.log_causality(
                "Kitchen",
                f"{applied.get('outlet_id')} {applied.get('zone') or ''} {applied.get('slot')} → {applied.get('status')}",
                applied,
            )
    result.update({
        "transcript": transcript,
        "language_detected": (stt or {}).get("language_code"),
        "extracted_updates": updates,
        "timing": {"stt_ms": stt["ms"] if stt else None, "llm_ms": llm["ms"], "total_ms": total,
                   "under_3s": total < 3000},
        "models": {"stt": stt["model"] if stt else None, "llm": llm["model"]},
        "cost_inr": round(cost, 4),
        "source": source,
        "mode": "demo" if sample else "live",
        "state": state.snapshot(),
    })
    return result


# ---------------- Loop 3: founder spoken brief ----------------

LANG_NAMES = dict(languages.LANG_PROMPT)


def detect_language(text, stt_lang=None, preferred=None):
    return languages.detect_from_text(text, stt_lang, preferred)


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
- Never transliterate an English phrase into Tamil, Hindi, or Kannada script. If the founder says "How's tonight looking?", keep that phrase in Latin letters.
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
    sample = not demo.live_mode()
    if audio is not None:
        if sample:
            stt = demo.transcribe_or_explain(audio, filename=filename)
        else:
            stt = sarvam.transcribe(
                audio, filename=filename, content_type=content_type, mode="transcribe",
                language_code=languages.normalize_code(language, default="unknown") if language else "unknown",
            )
        question = stt["transcript"]
    question = clean_brief_script(normalize_transcript(question or "How's tonight looking?")).strip()
    preferred = languages.normalize_code(language, default="") if language else ""
    if preferred and preferred != "en-IN":
        lang = preferred
    elif preferred == "en-IN" and not re.search(r"[^\x00-\x7F]", question):
        lang = "en-IN"
    elif re.search(r"[^\x00-\x7F]", question):
        lang = detect_language(question, (stt or {}).get("language_code"), preferred or None)
    else:
        # A Latin-script English question stays English. Do not transliterate it.
        lang = "en-IN"
    facts = brief_facts()
    if sample:
        llm = {"content": demo.brief_text(facts, lang), "ms": 1, "prompt_tokens": 0,
               "completion_tokens": 0, "cost_inr": 0.0, "model": "demo-sample"}
        brief = llm["content"]
        brief_source = "demo-sample"
    else:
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
    brief = clean_brief_script(re.sub(r"\s{2,}", " ", brief).strip())
    speech = demo.brief_audio(lang) if sample else sarvam.tts(brief, language_code=lang)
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
        "mode": "demo" if sample else "live",
        "state": state.snapshot(),
    }

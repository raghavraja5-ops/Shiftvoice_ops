"""Kitchen delivery-slip stock-in via Sarvam Document AI.

Reads a supplier delivery slip, extracts item names and quantities, and
reconciles those counts against kitchen par levels.
"""
import os
import re
import time

import demo
import sarvam
import state

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE_SLIP = os.path.join(HERE, "fixtures", "freshcrate_delivery_slip.png")
SAMPLE_SUPPLIER = "FreshCrate Organics"
SAMPLE_OUTLET = "Spice Courtyard Indiranagar"
SAMPLE_ITEMS = (
    {"name": "Paneer", "quantity": 20.0, "unit": "kg", "item_id": "PAN"},
    {"name": "Mutton", "quantity": 12.0, "unit": "kg", "item_id": "MUT"},
    {"name": "Basmati Rice", "quantity": 25.0, "unit": "kg", "item_id": "RICE"},
)

ALIASES = {
    "PAN": ("paneer", "paneer tikka"),
    "MUT": ("mutton", "goat meat"),
    "RICE": ("basmati rice", "basmati", "rice"),
    "PT": ("paneer tikka",),
}


def sample_bytes():
    with open(SAMPLE_SLIP, "rb") as handle:
        return handle.read()


def _status_for(count, par):
    if count <= 0:
        return "86"
    if count < par:
        return "low_below_par"
    return "ok"


def _match_item(name):
    needle = re.sub(r"\s+", " ", (name or "").strip().lower())
    rows = state.rows("SELECT item_id, name FROM menu_stock")
    for row in rows:
        if row["name"].strip().lower() == needle:
            return row["item_id"]
    for item_id, aliases in ALIASES.items():
        if needle in aliases or any(alias in needle for alias in aliases):
            found = state.rows("SELECT item_id FROM menu_stock WHERE item_id=?", (item_id,))
            if found:
                return item_id
    return None


def parse_items_from_text(text):
    items = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        match = re.search(
            r"(paneer|mutton|basmati rice|basmati)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(kg|kgs)?",
            line,
            flags=re.I,
        )
        if match:
            items.append({
                "name": match.group(1).title() if match.group(1).lower() != "basmati" else "Basmati Rice",
                "quantity": float(match.group(2)),
                "unit": "kg",
            })
    return items


def _normalize_extracted(result):
    items = []
    for row in (result or {}).get("items") or []:
        if not isinstance(row, dict):
            continue
        name = (row.get("name") or "").strip()
        try:
            qty = float(row.get("quantity"))
        except (TypeError, ValueError):
            continue
        if name:
            items.append({"name": name, "quantity": qty, "unit": (row.get("unit") or "kg")})
    if items:
        return items
    blob = " ".join(str(v) for v in (result or {}).values())
    return parse_items_from_text(blob)


def reconcile(items, source="delivery_slip"):
    applied = []
    with state._lock:
        conn = state.conn()
        for item in items:
            item_id = item.get("item_id") or _match_item(item.get("name"))
            if not item_id:
                continue
            found = state.rows("SELECT * FROM menu_stock WHERE item_id=?", (item_id,))
            if not found:
                continue
            row = found[0]
            count = float(item.get("quantity") or 0)
            status = _status_for(count, float(row["par_level"]))
            conn.execute(
                "UPDATE menu_stock SET physical_count=?, status=?, updated_by=?, updated_at=? WHERE item_id=?",
                (count, status, source, state.now_ist(), item_id),
            )
            applied.append({
                "item_id": item_id,
                "name": row["name"],
                "physical_count": count,
                "unit": row["unit"],
                "par_level": row["par_level"],
                "status": status,
                "before": row["physical_count"],
            })
        conn.commit()
    return applied


def scan_delivery_slip(file_bytes=None, filename="delivery-slip.png", content_type="image/png",
                       sample=False, language="en-IN", source="document_ai"):
    t0 = time.perf_counter()
    live = demo.live_mode()
    extract_ms = 1
    cost = 0.0
    model = "demo-sample"
    extracted = {
        "supplier_name": SAMPLE_SUPPLIER,
        "outlet_name": SAMPLE_OUTLET,
        "items": [dict(item) for item in SAMPLE_ITEMS],
    }
    if sample or not file_bytes:
        file_bytes = sample_bytes()
        filename = "freshcrate_delivery_slip.png"
        content_type = "image/png"
        items = [dict(item) for item in SAMPLE_ITEMS]
        if live:
            # Sample button still calls Document AI on the bundled slip when a key is present.
            doc = sarvam.document_extract(file_bytes, filename=filename, content_type=content_type, language=language)
            extract_ms = doc["ms"]
            cost = doc["cost_inr"]
            model = doc["model"]
            parsed = _normalize_extracted(doc.get("result") or {})
            if parsed:
                items = parsed
                extracted = doc.get("result") or extracted
    elif live:
        doc = sarvam.document_extract(file_bytes, filename=filename, content_type=content_type, language=language)
        extract_ms = doc["ms"]
        cost = doc["cost_inr"]
        model = doc["model"]
        items = _normalize_extracted(doc.get("result") or {})
        extracted = doc.get("result") or extracted
        if not items:
            raise ValueError("Document AI did not find delivered item quantities on that slip")
    else:
        items = [dict(item) for item in SAMPLE_ITEMS]
    applied = reconcile(items, source=source)
    if not applied:
        raise ValueError("No kitchen stock items matched the delivery slip")
    summary = ", ".join(f"{row['name']} {row['physical_count']:g} {row['unit']}" for row in applied)
    state.log_causality(
        "Kitchen",
        "Delivery Slip Scanned -> Stock Updated · " + summary,
        {"items": applied, "supplier": extracted.get("supplier_name") or SAMPLE_SUPPLIER},
        badge="Stock-in",
    )
    total = int((time.perf_counter() - t0) * 1000)
    state.log_telemetry({
        "loop": "stockin",
        "source": source,
        "language": language,
        "llm_ms": extract_ms,
        "total_ms": total,
        "cost_inr": cost,
        "detail": {"extract_ms": extract_ms, "items": applied, "model": model},
    })
    state.log_event("stockin", source, "Delivery slip scan", {
        "event": "Delivery Slip Scanned -> Stock Updated",
        "items": applied,
        "extract_ms": extract_ms,
    })
    return {
        "ok": True,
        "event": "Delivery Slip Scanned -> Stock Updated",
        "supplier_name": extracted.get("supplier_name") or SAMPLE_SUPPLIER,
        "outlet_name": extracted.get("outlet_name") or SAMPLE_OUTLET,
        "items": applied,
        "extract_ms": extract_ms,
        "timing": {"extract_ms": extract_ms, "total_ms": total},
        "cost_inr": cost,
        "model": model,
        "mode": "live" if live else "demo",
        "state": state.snapshot(),
    }

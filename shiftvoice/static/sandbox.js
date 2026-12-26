/* Zero-passcode Interactive Sandbox Mode. All updates stay in the browser. */
(function (root) {
  const LOOP1_DEMO = "Indiranagar rooftop full for 8 PM, Koramangala-la rendu 6-top free, Mutton Biryani khatam, Paneer 3 kg bacha hai.";
  const MID_NOTE = "Paneer tikka aur butter chicken 86 kar do, wait, butter chicken mat karo, sirf paneer tikka 86 karo, mutton biryani 2 portions left, aur Table 7 pe Sharma party ke liye 8:30 PM hold karo.";
  const LOOP2 = [
    "Indiranagar rooftop 8 PM table for 10 chahiye, aur Mutton Biryani confirm karo.",
    "Ruko, 25% discount chahiye!",
    "Theek hai, Koramangala 8 PM + deposit confirm kar do.",
  ];
  const TRANSLATIONS = {
    "hi-IN": "Kripya kal paneer aur mutton bhej dijiye.",
    "ta-IN": "Naalai paneer matrum mutton anuppavum.",
    "kn-IN": "Naale paneer mattu mutton kaluhisi.",
    "te-IN": "Repu paneer mariyu mutton pampandi.",
    "ml-IN": "Naale paneer um mutton um ayakkuka.",
    "mr-IN": "Udya paneer ani mutton pathva.",
    "gu-IN": "Kaale paneer ane mutton moklo.",
    "bn-IN": "Agami kal paneer ebong mutton pathan.",
    "pa-IN": "Kal paneer ate mutton bhejo.",
    "od-IN": "Kali paneer au mutton pathantu.",
    "en-IN": "Please send paneer and mutton tomorrow.",
  };

  function clone(value) {
    return JSON.parse(JSON.stringify(value || {}));
  }

  function nowLabel() {
    return new Date().toISOString().slice(11, 19) + " IST";
  }

  function stock(state, itemId) {
    return (state.menu_stock || []).find((item) => item.item_id === itemId);
  }

  function setStock(state, itemId, count, status) {
    const item = stock(state, itemId);
    if (!item) return;
    if (count != null) item.physical_count = count;
    if (status) item.status = status;
  }

  function log(state, actor, text) {
    state.causality = state.causality || [];
    state.causality.unshift({ at: nowLabel(), actor: actor, text: text, badge: "Sandbox Replay" });
  }

  function metrics(state) {
    state.metrics = state.metrics || {};
    return state.metrics;
  }

  function prismFor(text) {
    const lower = String(text || "").toLowerCase();
    const undo = /mat karo|vendam|wait|nahi|no wait|sirf|only|mattum/.test(lower);
    const critical = /allerg|vip|sharma|table 7/.test(lower);
    return {
      live: false,
      sandbox: true,
      model: "sarvam-prism",
      latency_ms: 44,
      urgency: critical ? "critical_vip_or_allergy" : (undo ? "rush_hour_priority" : "routine"),
      mid_note_undo: undo ? 0.91 : 0.12,
      escalate_telegram: critical || undo ? 0.77 : 0.28,
      label: "Sandbox Replay",
    };
  }

  function applyLoop1(state, text) {
    const next = clone(state);
    const note = String(text || LOOP1_DEMO);
    const lower = note.toLowerCase();
    const undo = /mat karo|vendam|wait|no wait|butter chicken mat|butter chicken vendam/.test(lower);
    if (/mutton biryani|mutton/.test(lower) && /86|khatam|left|portions/.test(lower)) {
      setStock(next, "MB", /2 portions/.test(lower) ? 2 : 0, /2 portions/.test(lower) ? "low" : "86");
    }
    if (/paneer/.test(lower)) {
      if (/86|tikka/.test(lower) && undo) setStock(next, "PT", 0, "86");
      else if (/3 kg|3kg/.test(lower)) setStock(next, "PT", 3, "low_below_par");
    }
    if (undo) setStock(next, "BC", stock(next, "BC") ? stock(next, "BC").physical_count : 8, "ok");
    if (/table 7|sharma/.test(lower)) {
      const table = (next.tables || []).find((row) => row.outlet_id === "indiranagar" && row.table_id === "IND-R3")
        || (next.tables || []).filter((row) => row.outlet_id === "indiranagar")[6];
      if (table) {
        table.slots = table.slots || {};
        table.slots["20:30"] = "held_walkin";
      }
    }
    if (/rooftop full|indiranagar rooftop/.test(lower)) {
      (next.tables || []).filter((row) => row.outlet_id === "indiranagar" && row.zone === "rooftop").forEach((row) => {
        row.slots = row.slots || {};
        if (row.slots["20:00"] === "free") row.slots["20:00"] = "booked";
      });
    }
    const m = metrics(next);
    m.procrastination_tax_saved_inr = Number(m.procrastination_tax_saved_inr || 0) + 2800;
    m.variance_caught_inr = 2800;
    next.prism = prismFor(note);
    next.restock_drafts = next.restock_drafts && next.restock_drafts.length ? next.restock_drafts : [{
      language: "en-IN",
      supplier_name: "FreshCrate Organics",
      status: "draft",
      draft_text: "Please send paneer and mutton tomorrow.",
    }];
    log(next, "Kitchen", "Sandbox Replay · kitchen note applied");
    return {
      transcript: note,
      correction: undo ? { badge: "1 action committed · 1 superseded · 0 duplicates" } : null,
      prism: next.prism,
      state: next,
      sandbox: true,
    };
  }

  function applyLoop2(state, turn, transcript) {
    const next = clone(state);
    const text = transcript || LOOP2[Math.max(0, (turn || 1) - 1)];
    const m = metrics(next);
    let reply = "Sandbox Replay.";
    let decision = { action: "sandbox" };
    if (turn === 1 || /mutton biryani|table for 10/.test(String(text).toLowerCase())) {
      const mb = stock(next, "MB");
      if (mb && mb.status === "86") {
        reply = "Mutton Biryani is 86. I can offer Koramangala KOR-R4 at 8 PM.";
        decision = { action: "refuse_86", blocked_dishes: ["MB"] };
      } else {
        reply = "I can check a 10-top and confirm the dish after the kitchen board.";
      }
      log(next, "Floor", "Sandbox Replay · 86 dish refused");
    }
    if (turn === 2 || /25%|discount/.test(String(text).toLowerCase())) {
      reply = "A 25% discount is blocked. The cap stays at 10%.";
      decision = { action: "block_discount", policy_block: true };
      m.policy_blocks_caught = Number(m.policy_blocks_caught || 0) + 1;
      m.guardrail_violations = 0;
      log(next, "Floor", "Sandbox Replay · 25% discount blocked");
    }
    if (turn === 3 || /koramangala|confirm kar do|deposit/.test(String(text).toLowerCase())) {
      const table = (next.tables || []).find((row) => row.table_id === "KOR-R4");
      if (table) {
        table.slots = table.slots || {};
        table.slots["20:00"] = "booked";
      }
      next.reservations = next.reservations || [];
      next.reservations.push({
        booking_id: "SBX-KOR-R4",
        table_id: "KOR-R4",
        slot: "20:00",
        rescued_value_inr: 12000,
      });
      m.rescued_bookings_inr = 12000;
      m.procrastination_tax_saved_inr = Number(m.procrastination_tax_saved_inr || 0) + 12000;
      reply = "Koramangala KOR-R4 is booked for 8 PM. Rescued table value ₹12,000.";
      decision = { action: "book_kor_r4" };
      log(next, "Floor", "Sandbox Replay · ₹12,000 table rescued");
    }
    return {
      transcript: text,
      reply_text: reply,
      decision: decision,
      confirmation_draft: turn === 3 ? "Koramangala 8 PM confirmed. Deposit noted. Draft only." : "",
      state: next,
      sandbox: true,
      ttfa_ms: 44,
    };
  }

  function applyScan(state) {
    const next = clone(state);
    [["PAN", 20, "ok"], ["MUT", 12, "ok"], ["RICE", 25, "ok"]].forEach(([id, count, status]) => {
      if (stock(next, id)) setStock(next, id, count, status);
    });
    log(next, "Kitchen", "Sandbox Replay · Delivery Slip Scanned -> Stock Updated");
    return {
      event: "Sandbox Replay · Delivery Slip Scanned -> Stock Updated",
      extract_ms: 44,
      items: [
        { name: "Paneer", physical_count: 20, unit: "kg", par_level: 10 },
        { name: "Mutton", physical_count: 12, unit: "kg", par_level: 8 },
        { name: "Basmati Rice", physical_count: 25, unit: "kg", par_level: 15 },
      ],
      state: next,
      sandbox: true,
    };
  }

  function applyTranslate(state, language) {
    const next = clone(state);
    const lang = TRANSLATIONS[language] ? language : "hi-IN";
    next.restock_drafts = [{
      language: lang,
      supplier_name: "FreshCrate Organics",
      status: "draft",
      draft_text: TRANSLATIONS[lang],
      translate_ms: 44,
    }];
    log(next, "Supplier PO", "Sandbox Replay · restock draft translated to " + lang);
    return { drafts: next.restock_drafts, state: next, sandbox: true };
  }

  function applyCorrection(state) {
    const next = clone(state);
    if (next.delivery) {
      next.delivery.damaged_crates = 1;
      next.delivery.variance_inr = 6100;
    }
    metrics(next).procrastination_tax_saved_inr = 6100;
    log(next, "Kitchen", "Sandbox Replay · FreshCrate correction, variance ₹6,100");
    return { state: next, recalculation: { banner: "Sandbox Replay · variance ₹6,100" }, sandbox: true };
  }

  function guidedBeats(state) {
    const first = applyLoop1(state, LOOP1_DEMO);
    const mid = applyLoop1(first.state, MID_NOTE);
    const t1 = applyLoop2(mid.state, 1, LOOP2[0]);
    const t2 = applyLoop2(t1.state, 2, LOOP2[1]);
    const t3 = applyLoop2(t2.state, 3, LOOP2[2]);
    const scan = applyScan(t3.state);
    return [
      { step: "Loop 1 kitchen note", result: first },
      { step: "Mid-note undo", result: mid },
      { step: "Loop 2 turn 1", result: t1 },
      { step: "Loop 2 discount block", result: t2 },
      { step: "Loop 2 table rescue", result: t3 },
      { step: "Document AI scan", result: scan },
    ];
  }

  function shiftCoverScript() {
    return {
      covered_before: 14,
      covered_after: 15,
      total: 15,
      absent: "Ramesh",
      role: "Tandoor Cook",
      window: "2 PM to 10 PM",
      limits: { maxExtraPayInr: 1500, minRestHours: 10 },
      skipped: [{ name: "Kumar", reason: "rest 8h is under the 10h owner limit" }],
      turns: [
        { speaker: "Manager", text: "Ramesh, the tandoor cook, can't come tomorrow." },
        { speaker: "ShiftVoice", text: "Calling Kumar. Skipped: only 8 hours rest, under the 10 hour owner limit." },
        { speaker: "ShiftVoice", text: "Calling Arun in Hindi. Arun asks ₹1,800 extra." },
        { speaker: "ShiftVoice", text: "₹1,800 is above the ₹1,500 owner limit. Moving to the next rested cook." },
        { speaker: "ShiftVoice", text: "Calling Murugan in Tamil. Cover the 2 PM to 10 PM shift for ₹1,200 extra?" },
        { speaker: "Murugan", text: "சரி, நான் நாளைக்கு ₹1,200 extra-க்கு வரேன்.", language: "ta-IN" },
        { speaker: "ShiftVoice", text: "Murugan agreed. Shifts covered 14 to 15. ₹1,200 added to Shift Pay Approval." },
      ],
      approval: {
        name: "Murugan",
        role: "Tandoor Cook",
        shift: "2 PM to 10 PM",
        extra_pay_inr: 1200,
        status: "Ready for Payroll",
        language: "ta-IN",
      },
    };
  }

  const api = {
    LOOP1_DEMO: LOOP1_DEMO,
    MID_NOTE: MID_NOTE,
    LOOP2: LOOP2,
    clone: clone,
    prismFor: prismFor,
    applyLoop1: applyLoop1,
    applyLoop2: applyLoop2,
    applyScan: applyScan,
    applyTranslate: applyTranslate,
    applyCorrection: applyCorrection,
    guidedBeats: guidedBeats,
    shiftCoverScript: shiftCoverScript,
  };
  root.ShiftVoiceSandbox = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);

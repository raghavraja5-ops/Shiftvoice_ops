# Sarvam API Notes — ShiftVoice OS (pre-Dec 25 prep)

Fetched 23 Dec 2026 (IST) from the public docs. The hackathon docs link `https://luma.link/q6Gii5jSqU` resolves to `https://docs.sarvam.ai/`.
Raw copies of the source pages and OpenAPI specs are cached in `/workspace/sarvam-hackathon/docs-cache/` for reference (docs only, not application code).

> **Important change vs. the locked spec:** the spec names `Sarvam-M` as the LLM. **Sarvam-M is deprecated and no longer available** — the API rejects `model: "sarvam-m"` and tells you to use `sarvam-105b`. Replace it in the build with **`sarvam-105b-conversations`** (real-time dialogue / voice agents) or `sarvam-105b`. Likewise, STT is now **`saaras:v4`** (v3 is legacy) and the newest TTS is **`bulbul:v4-flash`**.

Base URL: `https://api.sarvam.ai`. Auth: `api-subscription-key: <key>` header on every endpoint. Official SDK: `sarvamai` (PyPI / npm). Always set `model` explicitly.

---

## 1. Saaras — Speech-to-Text

| Item | Value |
|---|---|
| Current model | `saaras:v4` (current, default). `saaras:v3` and `saaras:v3-realtime` are legacy |
| REST (short clips) | `POST /speech-to-text` — max **30 s** per request, 1 file. Ideal for Loop 1 Telegram/mic voice notes |
| Speech-to-Text-Translate (legacy endpoint) | `POST /speech-to-text-translate` — OpenAPI lists only `saaras:v3`. Prefer `/speech-to-text` with `mode=translate` |
| Realtime streaming (live calls) | `wss://api.sarvam.ai/speech-to-text-realtime/ws` — partial transcripts, VAD endpointing, `config.update` mid-call. `language_code` is **required** (use `auto` for detection) |
| Legacy WebSocket | `wss://api.sarvam.ai/speech-to-text/ws` (superseded by Realtime) |
| Batch | `POST /speech-to-text/job/v1` — up to 2 h per file, 20 files per job, diarization |
| Output modes | `transcribe` (default), `translate` (to English), `verbatim`, `translit` (Latin script), `codemix` |
| Keyterms | Up to 50 domain terms (≤64 chars each) to bias recognition — use for "Mutton Biryani", "Paneer Tikka", "Indiranagar", "Koramangala", "rooftop", "6-top" |
| REST languages | 23 codes incl. `ta-IN`, `hi-IN`, `kn-IN`, `en-IN`; `unknown` = auto-detect. Odia = `od-IN` on REST |
| Realtime languages | Same set incl. `ta-IN`, `hi-IN`, `kn-IN`, `en-IN`; `auto` = adaptive detection. **Odia = `or-IN` on Realtime** |
| Code-mixing | Automatic language detection and code-mixed speech supported (Hinglish / Tanglish) |
| REST audio formats | MP3, WAV, AAC, AIFF, OGG/Opus, FLAC, MP4/M4A, AMR, WMA, WebM, raw PCM (`pcm_s16le`, 16 kHz mono 16-bit). Telegram voice notes are OGG/Opus → accepted |
| Realtime audio | Raw PCM only: `linear16`, `linear32`, `mulaw`, `alaw`; 16000 Hz (default) or 8000 Hz; mono |
| Rate limits (PAYG) | REST 150 req/min; streaming 150 req/min; batch 20 req/min |

**Loop mapping:** Loop 1 → REST `/speech-to-text`, `model=saaras:v4`, `mode=codemix` or `transcribe`, `language_code=unknown`. Loop 2 (self-orchestrated) → Realtime WS with `language_code=auto`.

Sources: https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/overview · https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/which-api-to-use · https://docs.sarvam.ai/openapi/apis.json · https://docs.sarvam.ai/asyncapi.json

---

## 2. LLM — Sarvam-105B family (replaces deprecated Sarvam-M)

| Item | `sarvam-105b` | `sarvam-105b-conversations` |
|---|---|---|
| Purpose | Flagship reasoning / agentic | Post-trained for real-time dialogue & voice agents |
| Context window | 128K tokens | 32K tokens |
| Reasoning | On by default (`low`); disable with `reasoning_effort: "none"` | Always off (lower latency) |
| Tool calling | Yes (`supports_tools: true`; `tool_choice` auto/none/required/named) | Yes (same) |
| Price (per 1M tokens, excl. GST) | Input ₹10 · cached input ₹0.25 · output ₹25 (introductory through end of 2026) | Same |
| Languages | 11 (10 Indian + English) | 11 (10 Indian + English) |

- Endpoint: **`POST /v2/chat/completions`** (V2, for new integrations; OpenAI-compatible). `POST /v1/chat/completions` is legacy.
- Also accepts `Authorization: Bearer <key>` for OpenAI-compatible tooling.
- Streaming: `stream: true` (SSE) — needed so Bulbul can start speaking early.
- Structured output: `response_format` = `json_schema` (with `strict: true`), `json_object`, or `text`. Alternative: force a single tool with `tool_choice` and parse `arguments`.
- `function.arguments` is a JSON **string** — parse and validate before executing.
- Deprecated: Sarvam-M (8K context) and Sarvam-30B.
- **Recommendation for ShiftVoice OS:** `sarvam-105b-conversations` for Loop 2 turns (latency); `sarvam-105b` with reasoning off for Loop 1 extraction into `update_ops_state` via tool call / `json_schema`.

Sources: https://docs.sarvam.ai/api/api-guides-tutorials/chat-completion/overview · https://docs.sarvam.ai/api/getting-started/models · https://docs.sarvam.ai/api/getting-started/models/sarvam-m · https://api.sarvam.ai/v2/models

---

## 3. Bulbul — Text-to-Speech

| Item | Value |
|---|---|
| Models | `bulbul:v4-flash` (latest, recommended, 200+ persona voices) · `bulbul:v3` (API default if `model` omitted, 37 named speakers) |
| REST | `POST /text-to-speech` — up to 2,500 chars, base64 audio, `wav` default |
| HTTP stream | `POST /text-to-speech/stream` — up to 3,500 chars, `mp3` default |
| WebSocket | `wss://api.sarvam.ai/text-to-speech/ws` — up to 2,500 chars per message (<500 recommended for lowest latency) |
| Languages (11) | `hi-IN`, `en-IN`, `bn-IN`, `gu-IN`, `kn-IN`, `ml-IN`, `mr-IN`, `od-IN`, `pa-IN`, `ta-IN`, `te-IN` |
| v3 speakers | shubh (default), aditya, ritu, priya, neha, rahul, pooja, rohan, simran, kavya, amit, dev, ishita, shreya, ratan, varun, manan, sumit, roopa, kabir, aayan, ashutosh, advait, anand, tanya, tarun, sunny, mani, gokul, vijay, shruti, suhani, mohit, kavitha, rehan, soham, rupali |
| v4 persona naming | `<name>_<language>_<style>`; default `shubh_enhi_ads`. Tamil: `gokul_ta_narration`, `aravind_ta_ads`, `aravind_ta_suspense`, `vijay_ta_narration`. Kannada: `chaitra_kn_conversation`, `chaitra_kn_narration`, `chetan_kn_conversation`, `suchitra_kn_narration`. English-Hindi code-mixed: e.g. `simran_enhi_customer`, `shubh_enhi_companion`, `ishita_enhi_customer` |
| Sample rates | REST: 8000, 16000, 22050, 24000, 32000, 44100, 48000 · streaming: 8000, 16000, 22050, 24000 · default 22050 Hz |
| Output codecs | mp3, wav, aac, flac, opus, linear16, mulaw, alaw |
| Controls | `pace` 0.5–2.0, `pitch` −0.5–0.5, `loudness` 0.1–2.5, `temperature` 0.01–1.0, `dict_id` pronunciation dictionary |
| Code-mixed input | Supported (write Indic words in native script for best results) |

Sources: https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/overview · https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/voices · https://docs.sarvam.ai/openapi/apis.json

---

## 4. Samvaad — Sarvam Voice Agents (Indus) and connecting Loop 2 to our state engine

Raghav is signed into **Indus by Sarvam → Voice Agents (Free plan)**, which shows Agents, Workflows, Knowledge base, Integrations, Phone numbers, Inbound calls, Outbound campaigns, and **Deploy with code**.

What the public docs say:
- **Samvaad = Sarvam Voice Agents**: build, test, deploy AI calling agents. Stack: Saaras v4 (ASR) → routed LLM (incl. `sarvam-105b-conversations`) → Bulbul v3/v4 (TTS). The LLM is chosen/routed by the platform. Bring-your-own models not supported. 11 Indian languages.
- **Channels:** phone (inbound/outbound), web widget, WhatsApp (listed as a channel), API/SDK.
- **Barge-in:** the run-time stops and listens when the caller talks over the agent (VAD turn-taking) — useful for the "try to break it" moment.
- **Deploy with code:** dashboard page `https://indus.sarvam.ai/samvaad/deploy/with-code` has API recipes (create/update agent, start session, trigger outbound, fetch transcripts), WebSocket session details, and the embed snippet.
  - Web SDK: `npm install @sarvam/voice-agents-sdk` → `ConversationAgent` + `BrowserAudioInterface` (`@sarvam/voice-agents-sdk/browser`). Config needs `org_id`, `workspace_id`, `app_id`, `user_identifier`, `user_identifier_type`, `interaction_type`, sample rates. Optional `agent_variables` (seed variables at start), `initial_language_name`, `version`.
  - Callbacks: `transcriptCallback` (live transcript both sides), `eventCallback` (connect, **barge-in**, end), `stateCallback` (`LISTENING`/`SPEAKING`…), `startCallback`, `endCallback`; `agent.getInteractionId()`.
  - Python SDK: `pip install "sarvam-conv-ai-sdk[all]"` → `AsyncSamvaadAgent`, with headless mode (push raw 16-bit PCM yourself).
  - Embed widget: npm `@sarvam/voice-agents-embed`.
  - Warning in docs: never expose production keys in browser code; proxy via backend.
- **API key for Voice Agents:** Settings → API Key in the Voice Agents dashboard (separate from the Model API key — verify on Dec 25).
- **Tools (how Loop 2 reaches our shared state):**
  - **API tool** = an HTTPS webhook the agent calls mid-conversation (`call tool:<name>` in instructions). Methods GET/POST/PUT/PATCH/DELETE; auth none / bearer / api_key / basic (secrets stored in workspace Secrets). Can inject call-context variables: User Identifier, Call Transcript, Interaction ID, Call Length. Settings: max wait, failure message, save reply into variables.
  - Run timing: `run` (during conversation), `on_start` (load context before agent speaks — e.g. pull live outlet/stock state), `on_end` (push outcome after call).
  - **Mock tool** available for prototyping before the backend exists.
  - Code tools (custom Python) are available on request only.
  - If our endpoint is firewalled, allowlist Sarvam IPs `4.213.167.70`, `35.154.84.150`.
- **Webhooks (post-call results):** Settings → Webhooks, up to 5; callback URL must be HTTPS. Deliveries carry `Sarvam-Signature` and `Sarvam-Timestamp`; verify HMAC-SHA256 of `{timestamp}.{raw body}` with the full `whsec_` secret. Inbound payload includes `interaction_id`, `duration`, `final_agent_variables`, `output_agent_variables`, `interaction_transcript` (turns with `role`, `en_text`, optional `indic_text`).

### Two ways to build Loop 2 (decide on Day 1)
| Option | How | Pros | Cons |
|---|---|---|---|
| **A. Samvaad agent** (native) | Build the diner agent in Indus; our state engine exposes HTTPS endpoints; Samvaad API tools call `check_availability`, `quote_group_offer`, `confirm_booking`, `escalate_manager`; `on_start` loads live state; on-end hook / webhook writes the outcome. Browser demo via Web SDK / widget, or a real phone number | Built-in barge-in, turn-taking, language switching; fastest to a natural call | Policy lives partly in the agent's prompt; tool latency adds pauses; per-minute pricing; LLM not user-selectable |
| **B. Self-orchestrated** | Saaras Realtime WS → `sarvam-105b-conversations` tool calls → deterministic policy engine → Bulbul WS | Full control of guardrails, latency measurement per stage, cheapest per call | Must build VAD/barge-in and turn-taking ourselves |

Either way, **the deterministic policy engine must sit in our backend** (the tool endpoints), so the LLM can never confirm an off-policy offer.

Sources: https://docs.sarvam.ai/voice-agents/overview · https://docs.sarvam.ai/voice-agents/build/models · https://docs.sarvam.ai/voice-agents/build/run-time · https://docs.sarvam.ai/voice-agents/deploy/deploy-with-code · https://docs.sarvam.ai/voice-agents/deploy/sdks/web · https://docs.sarvam.ai/voice-agents/deploy/sdks/python · https://docs.sarvam.ai/voice-agents/build/tools/https-tool · https://docs.sarvam.ai/voice-agents/build/on-start-on-end-hooks · https://docs.sarvam.ai/voice-agents/settings/webhooks · https://docs.sarvam.ai/voice-agents/settings/api-key · https://docs.sarvam.ai/api-reference/deployments/webhooks/webhook-payload

---

## 5. Published pricing (₹, excl. GST) — for the live "Sarvam Voice Cost" counter

### Model APIs (pay-as-you-go rates)
| API | Rate (PAYG) | Billing basis |
|---|---|---|
| Speech to Text (REST, realtime, batch) | **₹0.49 / minute** | per minute, billed per second |
| STT with diarization (batch) | ₹0.59 / minute | per minute |
| Bulbul v4 Flash | **₹2.00 / 1,000 characters** | rounded to nearest character |
| Bulbul v3 | ₹3.00 / 1,000 characters | rounded to nearest character |
| Translate | ₹2.00 / 1,000 characters | |
| `sarvam-105b` / `sarvam-105b-conversations` | ₹10 input · ₹0.25 cached · ₹25 output per 1M tokens | reasoning tokens billed as output |
| Free credits | ₹100 on signup for verified users | |

### Voice Agents (Samvaad)
| Item | Rate |
|---|---|
| Agent minutes (PAYG) | **₹3.50 / minute**, billed in **60-second pulses rounded up** (45 s → 1 pulse = ₹3.50; 61 s → 2 pulses = ₹7.00). End-to-end, no separate model charge |
| Pro / Growth / Business | ₹3.25 / ₹3.15 / ₹3.00 per minute |
| Sarvam telephony (Vobiz) | ₹0.20 per 30-second pulse; number rental ₹59 / 30 days |
| Simulated test run | ₹2 per run |
| Concurrency (PAYG) | 4 concurrent calls |

### Cost estimate for the 90-second demo (illustrative, computed from published rates)
- **Loop 1 voice note** (~10 s, REST STT): 10/60 × ₹0.49 ≈ **₹0.08**, plus LLM extraction (a few thousand tokens → well under ₹0.10).
- **Loop 2 via Samvaad** (~90 s call): rounds up to 2 pulses × ₹3.50 = **₹7.00** (+ telephony if a phone number is used).
- **Loop 2 self-orchestrated** (~45 s caller audio, ~1,200 chars agent speech, ~6 turns × ~3K tokens): STT ≈ ₹0.37 + TTS (v4 Flash) ≈ ₹2.40 + LLM ≈ ₹0.30 → **≈ ₹3**.
- **Loop 3 founder brief** (~250 chars Bulbul): ≈ ₹0.50.

→ The scripted "~₹8" is realistic **only for the Samvaad path with a ~2-pulse call**; the self-orchestrated path lands around ₹3–4. **Show the measured number, not a hardcoded ₹8**, and label which path it covers.

Sources: https://docs.sarvam.ai/api/getting-started/pricing · https://docs.sarvam.ai/voice-agents/pricing · https://docs.sarvam.ai/api/getting-started/rate-limits

---

## 6. Gaps / unverified
- Whether the **Free plan** on Voice Agents includes minutes/credits, and whether hackathon credits are shared between Model APIs and Voice Agents — not stated on public pages; check the Indus dashboard on Dec 25.
- Whether Voice Agents sessions started via Web SDK (browser, no telephony) are billed per minute the same way — assumed yes, unverified.
- Exact per-plan hackathon rate limits / credit allocation — only in Discord brief.
- WebSocket message contract for Voice Agents sessions is only in the dashboard "Deploy with code" page (login required); public docs point there.

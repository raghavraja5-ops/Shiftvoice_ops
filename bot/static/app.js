'use strict';
{
const $ = (s, r = document) => r.querySelector(s);
const h = (tag, props, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'class') e.className = v;
    else if (k === 'value') e.value = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...kids.flat(9).filter(x => x != null && x !== false && x !== ''));
  return e;
};
const store = { get: k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } }, set: (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } } };
const Q = new URLSearchParams(location.search), root = $('#app');
const rupee = n => '₹' + n.toLocaleString('en-IN');
const clock = t => new Date(t * 1000).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata' });
const mmss = s => { s = Math.max(0, Math.floor(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
const took = s => s < 90 ? `${Math.round(s)} sec` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} sec`;
let toastT;
const toast = t => { const e = $('#toast'); e.textContent = t; e.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => e.classList.remove('on'), 4200); };

const ICON = {
  mic: '<path d="M12 15a3.500 3.500 0 0 0 3.500-3.500v-5a3.500 3.500 0 0 0-7 0v5A3.500 3.500 0 0 0 12 15zm6.500-3.500a6.500 6.500 0 0 1-13 0M12 18v3"/>', send: '<path d="M12 19V5M6 11l6-6 6 6"/>', back: '<path d="M15 5l-7 7 7 7"/>', more: '<path d="M5 12h.01M12 12h.01M19 12h.01"/>',
  check: '<path d="M5 12.500l4.500 4.500L19 7.500"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>', stop: '<rect x="7" y="7" width="10" height="10" rx="2" fill="currentColor"/>', right: '<path d="M9 5l7 7-7 7"/>', grid: '<path d="M4 7h16M4 12h16M4 17h10"/>',
};
const icon = n => { const s = h('span', { class: 'ic', 'aria-hidden': 'true' }); s.innerHTML = `<svg viewBox="0 0 24 24">${ICON[n]}</svg>`; return s; };

// ---------- talking to the server ----------
let token = null;
const api = async (path, body, opt = {}) => {
  const f = body instanceof FormData;
  let r;
  try {
    r = await fetch('/api/' + path, { method: body ? 'POST' : 'GET', headers: { ...(token ? { Authorization: 'Bearer ' + token } : {}), ...(body && !f ? { 'Content-Type': 'application/json' } : {}) }, body: body ? (f ? body : JSON.stringify(body)) : undefined, signal: AbortSignal.timeout(opt.wait || 45000) });
  } catch { const e = new Error('No connection. Nothing was sent.'); e.offline = true; throw e; }
  if (r.status === 204) return null;
  const d = await r.json().catch(() => ({ error: 'The server is not answering. Try again.' }));
  if (!r.ok) { const e = new Error(d.error || 'That did not work.'); e.status = r.status; throw e; }
  return d;
};

// ---------- sound ----------
const player = new Audio();
let primed = false;
const prime = () => { if (primed) return; primed = true; player.src = 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA='; player.play().catch(() => {}); };
addEventListener('pointerdown', prime, { capture: true });
const speak = v => { if (!v) return; player.src = '/api/voice/' + v; player.play().catch(() => {}); };

/* Hold to talk, or tap to start and tap to stop. Works from a keyboard too. */
const talker = (btn, { on, done, fail }) => {
  let rec, stream, chunks, t0, timer, want = false, tapMode = false;
  const stop = () => { want = false; clearTimeout(timer); if (rec && rec.state === 'recording') rec.stop(); };
  const start = async () => {
    if (want) return; want = true; tapMode = false; player.pause(); t0 = Date.now(); on('asking');
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }); }
    catch (e) { want = false; on('idle'); fail(e.name === 'NotAllowedError' ? 'The microphone is blocked. Allow it in your browser, or type instead.' : 'I can’t find a microphone. You can type instead.'); return; }
    if (!want && !tapMode) { stream.getTracks().forEach(t => t.stop()); on('idle'); fail('Microphone is on now. Hold and talk.'); return; }
    const type = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'].find(t => MediaRecorder.isTypeSupported(t));
    rec = new MediaRecorder(stream, type ? { mimeType: type, audioBitsPerSecond: 32000 } : {}); chunks = [];
    rec.ondataavailable = e => e.data.size && chunks.push(e.data);
    rec.onstop = () => { stream.getTracks().forEach(t => t.stop()); const len = Date.now() - t0; if (len < 450) { on('idle'); return fail('Hold the button while you talk.'); } on('thinking'); done(new Blob(chunks, { type: rec.mimeType })); };
    t0 = Date.now(); rec.start(); on('listening'); timer = setTimeout(stop, 24000);
  };
  btn.addEventListener('pointerdown', e => { if (e.button) return; e.preventDefault(); btn.focus({ preventScroll: true }); if (want && tapMode) { stop(); return; } btn.setPointerCapture?.(e.pointerId); btn._down = Date.now(); start(); });
  const up = () => { if (!btn._down) return; const quick = Date.now() - btn._down < 350; btn._down = 0; if (!want) return; if (quick) tapMode = true; else setTimeout(stop, 180); };
  btn.addEventListener('pointerup', up); btn.addEventListener('pointercancel', up);
  btn.addEventListener('click', e => { if (e.detail === 0) { if (want) stop(); else { tapMode = true; start().then(() => { tapMode = true; }); } } });
  btn.addEventListener('contextmenu', e => e.preventDefault());
  return stop;
};

// ---------- cook's words ----------
const COOK = {
  'en-IN': { hold: 'Hold and tell me', say: 'Say what finished, or what came back', listen: 'Listening', think: 'One moment', undo: 'Undo', now: 'Finished now', none: 'Everything is on', back: 'It’s back', tap: 'Tap instead', told: 'Told', wait: 'Waiting', retry: 'Send again', try: 'Try saying' },
  'hi-IN': { hold: 'दबाकर बोलिए', say: 'क्या खत्म हुआ, या क्या आ गया', listen: 'सुन रहा हूँ', think: 'एक मिनट', undo: 'वापस लो', now: 'अभी खत्म', none: 'सब कुछ चालू है', back: 'आ गया', tap: 'लिस्ट से चुनें', told: 'बता दिया', wait: 'बाकी है', retry: 'फिर भेजो', try: 'ऐसे बोलिए' },
  'ta-IN': { hold: 'அழுத்திப் பேசுங்க', say: 'எது தீந்துச்சு, எது வந்துச்சு', listen: 'கேக்குறேன்', think: 'ஒரு நிமிஷம்', undo: 'மாத்து', now: 'இப்போ இல்ல', none: 'எல்லாம் இருக்கு', back: 'வந்தாச்சு', tap: 'லிஸ்ட்ல எடுங்க', told: 'சொல்லியாச்சு', wait: 'காத்திருக்கு', retry: 'திரும்ப அனுப்பு', try: 'இப்படிச் சொல்லுங்க' },
  'kn-IN': { hold: 'ಒತ್ತಿ ಹಿಡಿದು ಹೇಳಿ', say: 'ಏನು ಖಾಲಿ, ಏನು ಬಂತು', listen: 'ಕೇಳ್ತಿದ್ದೇನೆ', think: 'ಒಂದು ನಿಮಿಷ', undo: 'ವಾಪಸ್', now: 'ಈಗ ಖಾಲಿ', none: 'ಎಲ್ಲಾ ಇದೆ', back: 'ಬಂತು', tap: 'ಪಟ್ಟಿಯಿಂದ ಆರಿಸಿ', told: 'ಹೇಳಾಯ್ತು', wait: 'ಕಾಯ್ತಿದೆ', retry: 'ಮತ್ತೆ ಕಳಿಸಿ', try: 'ಹೀಗೆ ಹೇಳಿ' },
};
const TRY = { 'en-IN': ['Mutton is finished', '2 paneer tikka left', 'Tandoor is down for half an hour'], 'hi-IN': ['Mutton khatam', 'Paneer do plate bacha hai', 'Tandoor band hai, aadha ghanta'], 'ta-IN': ['மட்டன் தீந்து போச்சு', 'பன்னீர் ரெண்டு பிளேட் இருக்கு', 'Biryani khatam'], 'kn-IN': ['ಮಟನ್ ಖಾಲಿ ಆಯ್ತು', 'ಪನೀರ್ ಎರಡು ಪ್ಲೇಟ್ ಇದೆ', 'Biryani khatam'] };

// ---------- app state ----------
const S = { d: null, outlet: null, bot: null, as: null, demo: store.get('sv.demo'), busy: null, failed: null, phase: 'idle', said: null };
let skew = 0, polling = null;
const now = () => Date.now() / 1000 + skew;

const load = async force => {
  try {
    const d = await api(`state?outlet=${S.outlet || ''}${force || !S.d ? '' : '&rev=' + S.d.rev}`, null, { wait: 12000 });
    document.body.classList.remove('offline');
    if (d) { S.d = d; S.outlet = d.outlet; skew = d.now - Date.now() / 1000; draw(); }
  } catch (e) {
    if (e.status === 401) { clearInterval(polling); token = null; if (!S.as) store.set('sv.me', null); start('You’ve been signed out. Ask your manager for a new invite, or open the demo.'); return; }
    if (e.offline) document.body.classList.add('offline');
  }
};
const poll = () => { clearInterval(polling); polling = setInterval(() => { if (!document.hidden) load(); }, 1400); };
document.addEventListener('visibilitychange', () => { if (!document.hidden && token && S.d) load(); });

const act = async (b, body, ok) => {
  if (b) { b.disabled = true; b.classList.add('wait'); }
  try { const r = await api('do', body); if (r.text) { S.said = { text: r.text, at: Date.now() }; if (S.d.me.role === 'cook') speak(r.voice); } if (ok) toast(ok); await load(true); }
  catch (e) { toast(e.message); if (b) { b.disabled = false; b.classList.remove('wait'); } if (e.status) load(true); }
};

const newId = () => Math.random().toString(36).slice(2) + Date.now().toString(36);
const send = async m => {
  const isBlob = m.blob; m.rid ||= newId(); S.busy = m; S.failed = null; S.phase = 'thinking'; draw(true);
  try {
    let body = { bot: m.bot, outlet: S.outlet, rid: m.rid, text: m.text };
    if (isBlob) { body = new FormData(); body.append('audio', m.blob, 'note'); body.append('bot', m.bot); body.append('outlet', S.outlet); body.append('rid', m.rid); }
    const r = await api('say', body);
    S.busy = null; S.phase = 'idle'; S.said = { text: r.text, heard: r.heard, at: Date.now() };
    if (isBlob || S.d.me.role === 'cook') speak(r.voice);
    await load(true);
  } catch (e) { S.busy = null; S.phase = 'idle'; if (e.offline || e.status >= 500) S.failed = m; toast(e.message); draw(true); if (e.status) load(true); }
};

// ---------- cards ----------
const btn = (label, cls, fn) => h('button', { class: 'b ' + (cls || ''), type: 'button', onclick: e => fn(e.currentTarget) }, label);
const live = (since, warn, alert, end) => { const e = h('time', { class: 'live' }); Object.assign(e.dataset, { since, warn: warn || '', alert: alert || '', end: end || '' }); beat(e); return e; };
const beat = e => { const d = e.dataset, s = (d.end ? +d.end : now()) - d.since; e.textContent = mmss(s); if (!d.end) e.classList.toggle('late', !!d.warn && s > d.warn), e.classList.toggle('red', !!d.alert && s > d.alert); };
const list = a => a.join(', ');

const cardView = (c, bot) => {
  const k = c.kind;
  if (k === 'ask') return h('div', { class: 'card opts' + (c.open ? '' : ' shut') }, c.options.map((o, i) => h('button', { class: 'opt', type: 'button', disabled: !c.open, onclick: e => choose(e.currentTarget, bot, o.id) }, h('b', {}, 'ABCDEF'[i]), h('span', {}, o.label))));
  if (k === 'back') return h('div', { class: 'card' }, h('p', { class: 'lead ok' }, `${c.item} is back`), c.dishes.length ? h('p', { class: 'dim' }, `On sale again: ${list(c.dishes)}`) : null);
  if (k === 'stop') return h('div', { class: 'card' + (c.open ? '' : ' shut') },
    h('p', { class: 'lead' }, h('span', {}, c.mode === 'low' ? `${c.item}: ${c.left} left` : c.equipment ? `${c.item} is down` : `${c.item} is finished`), h('small', {}, clock(c.at))),
    c.heard ? h('p', { class: 'quote' }, `“${c.heard}” ${c.by || ''}`) : h('p', { class: 'quote' }, `Tapped by ${c.by || 'staff'}`),
    c.dishes.length ? h('p', { class: 'dim' }, list(c.dishes)) : null,
    c.undone ? h('p', { class: 'note' }, 'Undone') : c.ended ? h('p', { class: 'note' }, 'Ended ' + clock(c.ended)) : [told(c, ['Told', 'Waiting']), c.can_undo && !c.undo_until ? h('div', { class: 'acts' }, btn('It’s back', 'soft', b => act(b, { kind: 'undo', id: c.id }))) : null]);
  if (k === 'isback') return c.open ? h('div', { class: 'acts' }, btn('Yes, it’s back', '', b => act(b, { kind: 'undo', id: c.id }))) : null;
  if (k === 'check') return h('div', { class: 'card' }, h('p', { class: 'lead' }, h('span', {}, `Is ${c.item} finished?`)), h('p', { class: 'dim' }, `${c.by} is asking`),
    c.open ? (c.can ? h('div', { class: 'acts' }, btn('Yes, finished', '', b => act(b, { kind: 'check', id: c.id, finished: true })), btn('No, we have it', 'soft', b => act(b, { kind: 'check', id: c.id, finished: false }))) : null) : h('p', { class: 'note' }, c.state === 'have' ? 'Kitchen: we have it' : 'Kitchen: finished'));
  if (k === 'task' || k === 'late') {
    const openNow = !c.done && !c.cancelled;
    if (k === 'late' && !openNow) return null;
    return h('div', { class: 'card task' + (openNow ? '' : ' shut') + (c.alerted && openNow ? ' hot' : '') },
      h('div', { class: 'row' }, h('div', {}, h('p', { class: 'lead' }, h('span', {}, c.want ? `Turn back on in ${c.app}` : `Take off ${c.app}`)), h('p', { class: 'dishes' }, list(c.dishes))), c.cancelled ? null : live(c.created, c.want ? 0 : c.remind, c.want ? 0 : c.alert, c.done)),
      c.cancelled ? h('p', { class: 'note' }, 'No longer needed') : c.done ? h('p', { class: 'note ok' }, `Done by ${c.done_by} in ${took(c.done - c.created)}`) : c.can ? h('div', { class: 'acts' }, btn(c.want ? 'Done, it’s on' : 'Done, it’s off', 'big', b => act(b, { kind: 'task', id: c.id }))) : null);
  }
  if (k === 'order') return h('div', { class: 'card' + (c.open ? '' : ' shut') },
    h('p', { class: 'lead' }, h('span', {}, c.code), h('small', {}, c.open ? live(c.at) : clock(c.at))), h('p', { class: 'dim' }, `For ${c.guest}`),
    h('ul', { class: 'lines' }, c.lines.map(l => h('li', { class: l.bad ? 'bad' : '' }, `${l.n} × ${l.name}`, l.bad ? h('em', {}, ', finished') : null))),
    c.open ? (c.can ? [h('p', { class: 'dim' }, `Ask ${c.guest}, then pick:`), h('div', { class: 'optlist' }, c.swaps.map((s, i) => h('button', { class: 'opt', type: 'button', onclick: e => act(e.currentTarget, { kind: 'order', id: c.id, how: 'swap', to: s.id }) }, h('b', {}, 'ABC'[i]), h('span', {}, s.name), s.diff != null ? h('i', {}, s.diff ? `${rupee(Math.abs(s.diff))} ${s.diff > 0 ? 'more' : 'less'}` : 'same price') : null)), h('button', { class: 'opt quiet', type: 'button', onclick: e => act(e.currentTarget, { kind: 'order', id: c.id, how: 'cancel' }) }, h('b', {}, icon('x')), h('span', {}, 'Cancel the order')))] : h('p', { class: 'note' }, `Waiting for ${c.needs}`))
      : h('p', { class: 'note' + (c.state === 'cancelled' ? '' : ' ok') }, c.resolved ? `${c.resolved}${c.by ? ', ' + c.by : ''}` : 'Fine again'));
  if (k === 'draft') return h('div', { class: 'card' + (c.state === 'dropped' ? ' shut' : '') },
    h('p', { class: 'lead' }, h('span', {}, c.supplier), h('small', {}, c.outlet)),
    h('ul', { class: 'lines money' }, c.lines.map(l => h('li', {}, h('span', {}, `${l.item}, ${l.qty}`), h('span', {}, rupee(l.cost)))), h('li', { class: 'sum' }, h('span', {}, 'About'), h('span', {}, rupee(c.total)))),
    c.state === 'open' ? (c.over ? h('p', { class: 'note' }, `Over your ${rupee(c.limit)} limit. Waiting for the owner.`) : h('div', { class: 'acts' }, btn('Approve', '', b => act(b, { kind: 'draft', id: c.id, how: 'approve' })), btn('Drop', 'soft', b => act(b, { kind: 'draft', id: c.id, how: 'drop' }))))
      : c.state === 'approved' ? [h('p', { class: 'note ok' }, `Approved by ${c.by}`), h('div', { class: 'acts' }, h('a', { class: 'b', target: '_blank', rel: 'noopener', href: 'https://wa.me/?text=' + encodeURIComponent(c.text) }, 'Send on WhatsApp'))] : h('p', { class: 'note' }, c.by ? `Dropped by ${c.by}` : 'No longer needed'));
  if (k === 'rule') return h('div', { class: 'card' }, h('p', { class: 'rule' }, c.text), c.state === 'open' ? h('div', { class: 'acts' }, btn('Switch it on', '', b => act(b, { kind: 'rule', id: c.id, on: true })), btn('Discard', 'soft', b => act(b, { kind: 'rule', id: c.id, on: false }))) : h('p', { class: 'note' + (c.state === 'on' ? ' ok' : '') }, c.state === 'on' ? 'Switched on' : 'Discarded'));
  if (k === 'booking') return h('div', { class: 'card' }, h('p', { class: 'lead' }, h('span', {}, `${c.name}, ${c.party} ${c.party === 1 ? 'person' : 'people'}`), h('small', {}, 'Table ' + c.table)), h('p', { class: 'dim' }, c.when), c.note ? h('p', { class: 'dim' }, 'Wants ' + c.note) : null, h('a', { class: 'tel', href: 'tel:+91' + c.phone }, '+91 ' + c.phone));
  return null;
};
const told = (c, w) => h('ul', { class: 'told' }, c.told.map(t => h('li', { class: t.at ? 'yes' : 'wait' }, icon(t.at ? 'check' : 'more'), h('span', {}, t.to), t.at ? h('small', {}, t.since ? took(t.at - t.since) : w[0]) : live(t.since))));
const choose = (b, bot, id) => { b.disabled = true; api('do', { kind: 'choice', bot, outlet: S.outlet, choice: id }).then(r => { S.said = { text: r.text, at: Date.now() }; if (S.d.me.role === 'cook') speak(r.voice); return load(true); }).catch(e => { toast(e.message); load(true); }); };

// ---------- the cook's screen ----------
const cookScreen = () => {
  const { d } = S, me = d.me, w = COOK[me.lang], msgs = d.bots[0].messages, cards = msgs.filter(m => m.card);
  const ask = [...msgs].reverse().find(m => m.card?.kind === 'ask' && m.card.open), checks = cards.filter(m => m.card.kind === 'check' && m.card.open), isback = cards.filter(m => m.card.kind === 'isback' && m.card.open);
  const last = [...cards].reverse().find(m => m.card.kind === 'stop' && m.card.open);
  const lastBot = [...msgs].reverse().find(m => m.who === 'bot' && m.text);
  const undoing = last && last.card.undo_until > now();
  const talk = h('button', { class: 'pot ' + S.phase, type: 'button', 'aria-label': w.hold }, face('kitchen', 230), h('i', { class: 'steam', 'aria-hidden': 'true' }));
  const state = { idle: w.hold, asking: w.listen, listening: w.listen, thinking: w.think }[S.phase];
  const el = h('main', { class: 'cook ph-' + S.phase },
    head(true), h('div', { class: 'tongues', role: 'group', 'aria-label': 'Language' }, [['hi-IN', 'हिन्दी'], ['ta-IN', 'தமிழ்'], ['kn-IN', 'ಕನ್ನಡ'], ['en-IN', 'English']].map(([k, v]) => h('button', { type: 'button', 'aria-pressed': String(k === me.lang), onclick: async () => { S.said = null; try { await api('lang', { lang: k }); load(true); } catch (x) { toast(x.message); } } }, v))),
    h('section', { class: 'say' }, h('p', { class: 'reply', 'aria-live': 'polite' }, S.said && Date.now() - S.said.at < 20000 && S.said.text ? S.said.text : S.phase === 'idle' ? '' : ''), talk, h('h1', {}, state), h('p', { class: 'hint' }, w.say),
      S.failed ? h('button', { class: 'b dark', type: 'button', onclick: () => send(S.failed) }, w.retry) : null),
    h('section', { class: 'under' },
      ask ? h('div', { class: 'choices' }, h('h2', {}, lastBot?.text || ask.text), h('div', {}, ask.card.options.map(o => h('button', { class: 'choice', type: 'button', onclick: e => choose(e.currentTarget, 'kitchen', o.id) }, o.label)))) : null,
      checks.map(m => cardView(m.card, 'kitchen')), isback.map(m => h('div', { class: 'card' }, h('p', { class: 'lead' }, h('span', {}, m.text)), cardView(m.card, 'kitchen'))),
      undoing ? h('div', { class: 'justnow' }, h('p', { class: 'lead' }, h('span', {}, last.card.mode === 'low' ? `${last.card.item}: ${last.card.left}` : last.card.item), h('button', { class: 'undo', type: 'button', 'data-undo': last.card.undo_until, onclick: e => act(e.currentTarget, { kind: 'undo', id: last.card.id }) }, w.undo, h('span', {}, ''))),
        last.card.dishes.length ? h('p', { class: 'dim' }, list(last.card.dishes)) : null, told(last.card, [w.told])) : null,
      h('h2', {}, d.off.length ? w.now : w.none),
      d.off.length ? h('ul', { class: 'offlist' }, d.off.map(o => h('li', {}, h('span', {}, o.name, h('small', {}, o.mode === 'low' ? `${o.left} left` : clock(o.at))), btn(w.back, 'soft', b => act(b, { kind: 'report', action: 'back', item: o.item }))))) : null,
      h('div', { class: 'try' }, h('h2', {}, w.try), TRY[me.lang].map(t => h('button', { type: 'button', onclick: () => send({ bot: 'kitchen', text: t }) }, `“${t}”`))),
      h('button', { class: 'b soft wide', type: 'button', onclick: tapSheet }, w.tap)));
  talker(talk, { on: p => { S.phase = p; S.said = p === 'idle' ? S.said : null; talk.className = 'pot ' + p; el.className = 'cook ph-' + p; $('h1', el).textContent = { idle: w.hold, asking: w.listen, listening: w.listen, thinking: w.think }[p]; if (p !== 'idle') $('.reply', el).textContent = ''; }, done: blob => send({ bot: 'kitchen', blob }), fail: toast });
  return el;
};
const tapSheet = () => {
  const o = S.outlet, items = S.d.menu[o] || [];
  sheet(S.d.me.role === 'cook' ? COOK[S.d.me.lang].tap : 'Mark a dish', close => [h('ul', { class: 'picks' }, [['mutton', 'Mutton'], ['chicken', 'Chicken'], ['paneer', 'Paneer'], ['fish', 'Fish'], ['milk', 'Milk'], ['tandoor', 'Tandoor']].map(([id, n]) => ({ id, name: n, off: S.d.off.some(x => x.item === id && x.mode === 'off') })).concat(items.map(m => ({ id: m.id, name: m.name, off: !m.sell })))
    .map(m => h('li', {}, h('span', {}, m.name), btn(m.off ? 'Back' : 'Finished', m.off ? 'soft' : 'dark', b => { close(); act(b, { kind: 'report', outlet: o, action: m.off ? 'back' : 'finished', item: m.id }); }))))]);
};

// ---------- everyone else ----------
const head = cook => {
  const { me, outlet, outlets } = S.d;
  const place = outlets.length > 1 ? h('select', { id: 'place', 'aria-label': 'Outlet', onchange: e => { S.outlet = e.target.value; load(true); } }, h('option', { value: 'all', selected: outlet === 'all' }, 'All outlets'), outlets.map(o => h('option', { value: o.id, selected: o.id === outlet }, o.name))) : h('b', {}, outlets[0].name);
  return h('header', { class: 'top' + (cook ? ' oncolor' : '') }, h('div', { class: 'where' }, place), h('button', { class: 'me', type: 'button', onclick: meSheet, 'aria-label': 'Your profile and settings' }, h('span', {}, h('b', {}, me.name), h('small', {}, me.role_name)), h('i', { class: 'av r-' + me.role }, me.name[0])));
};
const preview = b => {
  const m = b.messages[b.messages.length - 1]; if (!m) return b.job;
  if (m.text) return (m.me ? 'You: ' : '') + m.text;
  const c = m.card; if (!c) return b.job;
  return { task: `${c.want ? 'Turn on' : 'Take off'} ${c.app}: ${list(c.dishes || [])}`, order: `${c.code}: ${c.open ? 'needs a swap' : c.resolved || 'fine again'}`, draft: `${c.supplier}, ${c.total ? rupee(c.total) : ''}`, stop: `${c.item} ${c.mode === 'low' ? 'is low' : 'finished'}`, back: `${c.item} is back`, booking: `${c.name}, ${c.party} people`, check: `Is ${c.item} finished?`, rule: c.text }[c.kind] || b.job;
};
const home = () => {
  const { d } = S, needs = d.needs;
  return h('main', { class: 'home' }, head(),
    needs.length ? h('section', { class: 'needs' }, h('h1', {}, needs.length === 1 ? '1 thing needs you' : `${needs.length} things need you`),
      needs.map(n => h('div', { class: 'need' }, face(n.bot, 40), h('div', {}, d.outlets.length > 1 ? h('small', { class: 'tag' }, d.outlets.find(o => o.id === n.outlet)?.name) : null, cardView(n.card, n.bot)))))
      : h('section', { class: 'calm' }, face(d.bots.some(b => b.id === 'munshi') ? 'munshi' : d.bots[0].id, 120), h('h1', {}, 'Nothing needs you'), h('p', {}, d.off.length ? `Finished right now: ${list([...new Set(d.off.filter(o => o.mode === 'off').map(o => o.name))]) || 'nothing'}.` : 'Everything on the menu can be sold.')),
    h('section', { class: 'team' }, h('h2', {}, 'Your team'), h('ul', {}, d.bots.map(b => { const n = needs.filter(x => x.bot === b.id).length, m = b.messages[b.messages.length - 1];
      return h('li', {}, h('button', { type: 'button', onclick: () => open(b.id) }, face(b.id, 54), h('span', {}, h('b', {}, b.name), h('small', {}, preview(b))), h('span', { class: 'end' }, m ? h('small', {}, clock(m.at)) : null, n ? h('em', {}, n) : null))); }))));
};
const CHIPS = { munshi: ['How’s tonight?', 'When two plates are left, take it off delivery'], kitchen: ['Fish is finished', 'Is mutton biryani available?'], counter: ['Swiggy done'], orders: ['Is mutton biryani available?'], bookings: ['How many bookings tonight?'], stores: ['What’s waiting for approval?'] };
const slip = () => { const { d } = S; const t = d.tonight.filter(x => d.outlet === 'all' || x.outlet === d.outlet);
  return h('div', { class: 'slip' }, t.map(o => h('div', { class: 'out' }, h('h3', {}, o.name),
    o.off_seconds != null ? h('p', { class: 'fig' }, h('b', {}, took(o.off_seconds)), h('span', {}, 'average time to get a finished dish off Swiggy and Zomato')) : h('p', { class: 'fig' }, h('b', {}, o.stopped.length || 'None'), h('span', {}, o.stopped.length ? 'finished tonight, apps not done yet' : 'finished tonight')),
    h('ul', {}, o.still_on_sale.map(k => h('li', { class: 'hot' }, h('span', {}, `Still on ${k.app}: ${list(k.dishes)}`), live(k.since))), o.orders_saved || o.orders_cancelled ? h('li', {}, `${o.orders_saved} order${o.orders_saved === 1 ? '' : 's'} swapped, ${o.orders_cancelled} cancelled`) : null, o.bookings.n ? h('li', {}, `${o.bookings.n} new booking${o.bookings.n === 1 ? '' : 's'}, ${o.bookings.p} guests`) : null))),
    h('div', { class: 'acts' }, h('a', { class: 'b soft', target: '_blank', rel: 'noopener', href: 'https://wa.me/?text=' + encodeURIComponent('Tonight at Spice Courtyard\n\n' + d.slip) }, 'Share tonight’s slip'))); };
const chat = () => {
  const b = S.d.bots.find(x => x.id === S.bot); if (!b) { S.bot = null; return home(); }
  const feed = h('div', { class: 'feed', 'aria-live': 'polite' }, b.id === 'munshi' && S.d.tonight ? slip() : null);
  let lastT = 0;
  for (const m of b.messages) {
    if (m.at - lastT > 900) feed.append(h('p', { class: 'stamp' }, clock(m.at))); lastT = m.at;
    const c = m.card && cardView(m.card, b.id);
    if (m.outlet && (c || m.text) && b.id !== 'munshi') feed.append(h('p', { class: 'from' }, m.outlet));
    if (m.text) feed.append(h('div', { class: 'msg ' + (m.me ? 'mine' : m.who === 'person' ? 'other' : 'bot') }, m.who === 'person' && !m.me ? h('small', {}, m.name) : null, m.text));
    if (c) feed.append(c);
  }
  if (S.busy && S.busy.bot === b.id) feed.append(h('div', { class: 'msg mine' }, S.busy.text || 'Voice note'), h('div', { class: 'msg bot dots', 'aria-label': 'Thinking' }, h('i'), h('i'), h('i')));
  if (S.failed && S.failed.bot === b.id) feed.append(h('div', { class: 'msg mine failed' }, S.failed.text || 'Voice note', h('button', { type: 'button', onclick: () => send(S.failed) }, 'Not sent. Try again')));
  const quick = b.messages.some(m => m.me) || S.busy ? null : h('div', { class: 'chips' }, (CHIPS[b.id] || []).filter(t => b.id !== 'munshi' || S.d.me.role === 'owner' || !t.startsWith('When')).map(t => h('button', { type: 'button', onclick: () => send({ bot: b.id, text: t }) }, t)));
  return h('main', { class: 'chat' }, h('header', { class: 'bar' }, h('button', { class: 'round', type: 'button', 'aria-label': 'Back to your team', onclick: () => history.back() }, icon('back')), h('div', { class: 'title' }, face(b.id, 34), h('span', {}, h('b', {}, b.name), h('small', {}, S.d.outlet === 'all' ? 'All outlets' : S.d.outlets.find(o => o.id === S.d.outlet).name))), b.id === 'kitchen' && S.d.outlet !== 'all' ? h('button', { class: 'round', type: 'button', 'aria-label': 'Mark a dish by tapping', onclick: tapSheet }, icon('grid')) : h('span', { class: 'round none' })), feed, quick, composer(b));
};
let draft = '';
const composer = b => {
  const input = h('input', { id: 'say', type: 'text', autocomplete: 'off', placeholder: `Ask ${b.name}`, 'aria-label': `Message ${b.name}`, value: draft, maxlength: 500 });
  const go = h('button', { class: 'round go', type: 'submit', 'aria-label': 'Send' }, icon('send')), mic = h('button', { class: 'round mic', type: 'button', 'aria-label': 'Hold to talk' }, icon('mic'));
  const f = h('form', { class: 'composer', onsubmit: e => { e.preventDefault(); const t = input.value.trim(); if (!t || S.busy) return; draft = ''; send({ bot: b.id, text: t }); } }, input, go, mic);
  const sync = () => f.classList.toggle('typed', !!input.value.trim()); input.addEventListener('input', () => { draft = input.value; sync(); }); sync();
  talker(mic, { on: p => { f.dataset.phase = p; S.phase = p; input.placeholder = p === 'listening' ? 'Listening. Let go to send' : p === 'thinking' ? 'One moment' : `Ask ${b.name}`; mic.replaceChildren(icon(p === 'listening' ? 'stop' : 'mic')); }, done: blob => send({ bot: b.id, blob }), fail: toast });
  return f;
};

// ---------- sheets ----------
const sheet = (title, build) => {
  const dlg = h('dialog', { class: 'sheet', 'aria-label': title }), close = () => { dlg.close(); };
  dlg.append(h('header', {}, h('h2', {}, title), h('button', { class: 'round', type: 'button', 'aria-label': 'Close', onclick: close }, icon('x'))), h('div', { class: 'in' }, build(close)));
  dlg.addEventListener('click', e => { if (e.target === dlg) close(); }); dlg.addEventListener('close', () => dlg.remove());
  document.body.append(dlg); dlg.showModal(); return dlg;
};
const navRow = (t, sub, fn) => h('button', { class: 'nav', type: 'button', onclick: fn }, h('span', {}, h('b', {}, t), sub ? h('small', {}, sub) : null), icon('right'));
const switchTo = p => { if (S.as) { location.search = '?as=' + p.key; return; } store.set('sv.me', p.token); token = p.token; Object.assign(S, { d: null, outlet: null, bot: null, said: null, failed: null }); history.replaceState(null, '', '/'); load(true); };
const meSheet = () => sheet(S.d.me.name, close => {
  const { d } = S, isDemo = S.demo && S.demo.public === d.public;
  return [h('label', { class: 'field' }, 'I speak', h('select', { id: 'lang', onchange: async e => { try { await api('lang', { lang: e.target.value }); close(); load(true); } catch (x) { toast(x.message); } } }, Object.entries(d.langs).map(([k, v]) => h('option', { value: k, selected: k === d.me.lang }, v)))),
    d.team ? navRow('Staff and access', `${d.team.length} people. Who can do what`, () => { close(); teamSheet(); }) : null,
    d.rules ? navRow('Rules', d.can.includes('rules.change') ? 'Change them by telling Munshi' : 'Set by the owner', () => { close(); rulesSheet(); }) : null,
    d.log ? navRow('Who did what', 'Every action and every refusal', () => { close(); logSheet(); }) : null,
    isDemo ? [h('h3', {}, 'Demo: look through someone else’s phone'), h('ul', { class: 'people' }, S.demo.people.map(p => h('li', {}, h('button', { type: 'button', 'aria-current': d.me.id.endsWith('.' + p.key) || null, onclick: () => { close(); switchTo(p); } }, h('i', { class: 'av r-' + p.role }, p.name[0]), h('span', {}, h('b', {}, p.name), h('small', {}, `${p.role_name}, ${p.outlet}`)))))),
      h('div', { class: 'links' }, h('a', { class: 'b soft', href: `/book?r=${d.public}`, target: '_blank' }, 'Be a guest'), h('a', { class: 'b soft', href: `/shop?r=${d.public}`, target: '_blank' }, 'Test delivery app'), h('a', { class: 'b soft', href: '/stage', target: '_blank' }, 'All phones together')),
      h('button', { class: 'b soft wide', type: 'button', onclick: async e => { e.currentTarget.disabled = true; try { await newDemo(); close(); const k = d.me.id.split('.')[1]; switchTo(S.demo.people.find(p => p.key === k) || S.demo.people[0]); } catch (x) { toast(x.message); } } }, 'Start a fresh demo')] : null];
});
const rulesSheet = () => sheet('Rules', close => [h('ul', { class: 'plain' }, S.d.rules.map(r => h('li', {}, r.text))), S.d.can.includes('rules.change') ? h('p', { class: 'dim' }, 'To change one, tell Munshi. For example: “Managers can approve up to twenty thousand.” It reads the rule back before switching it on.') : null]);
const logSheet = () => sheet('Who did what', () => [h('ul', { class: 'log' }, S.d.log.map(l => h('li', { class: l.ok ? '' : 'no' }, h('small', {}, clock(l.at) + (l.outlet && S.d.outlets.length > 1 ? ', ' + l.outlet : '')), h('span', {}, h('b', {}, l.who), ' ' + l.what)))), S.d.log.length ? null : h('p', { class: 'dim' }, 'Nothing yet tonight.')]);
const teamSheet = () => sheet('Staff and access', close => {
  const { d } = S, out = h('div', { class: 'invite' });
  const name = h('input', { id: 'nm', type: 'text', maxlength: 40, autocomplete: 'off', required: true, placeholder: 'Name' });
  const role = h('select', { id: 'rl' }, d.may_add.map(r => h('option', { value: r }, d.roles[r]))), place = h('select', { id: 'pl' }, d.outlets.map(o => h('option', { value: o.id }, o.name))), lang = h('select', { id: 'lg' }, Object.entries(d.langs).map(([k, v]) => h('option', { value: k }, v)));
  const form = h('form', { class: 'add', onsubmit: async e => { e.preventDefault(); const b = $('button', form); b.disabled = true;
    try { const r = await api('team', { name: name.value, role: role.value, outlet: place.value, lang: lang.value }); out.replaceChildren(h('p', {}, `${r.name} scans this once. It works for a day.`), h('img', { src: r.qr, alt: 'Invite code', width: 190, height: 190 }), h('button', { class: 'b soft', type: 'button', onclick: async () => { try { await navigator.clipboard.writeText(r.link); toast('Link copied'); } catch { prompt('Copy this link', r.link); } } }, 'Copy the link')); name.value = ''; load(true); } catch (x) { toast(x.message); } b.disabled = false; } },
    h('h3', {}, 'Add someone'), h('label', { class: 'field' }, 'Name', name), h('label', { class: 'field' }, 'Job', role), d.outlets.length > 1 ? h('label', { class: 'field' }, 'Outlet', place) : null, h('label', { class: 'field' }, 'Speaks', lang), h('button', { class: 'b', type: 'submit' }, 'Make an invite'));
  return [h('ul', { class: 'people' }, d.team.map(p => h('li', {}, h('i', { class: 'av r-' + p.role }, p.name[0]), h('span', {}, h('b', {}, p.name), h('small', {}, `${p.role_name}, ${p.outlet}`)), p.can ? h('button', { class: 'b soft', type: 'button', onclick: async e => { const b = e.currentTarget; if (b.dataset.sure) { try { await api('team', { remove: p.id }); b.closest('li').remove(); toast(`${p.name} is signed out everywhere`); load(true); } catch (x) { toast(x.message); } } else { b.dataset.sure = 1; b.textContent = 'Sure?'; } } }, 'Remove') : null))), form, out,
    h('h3', {}, 'Who can do what'), h('div', { class: 'scroll' }, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, ''), Object.entries(d.roles).map(([k, v]) => h('th', {}, v)))), h('tbody', {}, d.matrix.map(m => h('tr', {}, h('th', { scope: 'row' }, m.what), Object.keys(d.roles).map(r => h('td', {}, m.roles.includes(r) ? Object.assign(icon('check'), { title: 'Yes' }) : h('span', { class: 'none', title: 'No' }, '')))))))),
    h('p', { class: 'dim' }, 'Cooks, counter staff, waiters and managers act only at their own outlet. The server checks this for every tap and every spoken word.')];
});

// ---------- drawing ----------
const open = id => { S.bot = id; draft = ''; history.pushState({ bot: id }, '', location.pathname + location.search + '#' + id); draw(); };
addEventListener('popstate', () => { if (!S.d) return; const b = location.hash.slice(1); S.bot = S.d.bots.some(x => x.id === b) ? b : null; draw(); });
const draw = force => {
  if (!S.d) return;
  if (!force && (S.phase === 'listening' || S.phase === 'asking')) return; // never redraw under a held button
  const feed = $('.feed'), wasAt = feed ? feed.scrollHeight - feed.scrollTop - feed.clientHeight : 0, botWas = root.dataset.bot, n = feed ? feed.childElementCount : 0, y = scrollY, typing = document.activeElement?.id === 'say';
  const cook = S.d.me.role === 'cook';
  document.body.className = document.body.className.replace(/\bv-\w+/g, '').trim() + (cook ? ' v-cook' : S.bot ? ' v-chat' : ' v-home');
  root.replaceChildren(cook ? cookScreen() : S.bot ? chat() : home()); root.dataset.bot = S.bot || '';
  const f2 = $('.feed');
  if (f2) { if (botWas !== S.bot || wasAt < 90 || S.busy) f2.scrollTop = f2.scrollHeight; else f2.scrollTop = f2.scrollHeight - f2.clientHeight - wasAt; if (typing) { const i = $('#say'); i.focus(); i.setSelectionRange(draft.length, draft.length); } } else scrollTo(0, y);
  undoTick();
};
const undoTick = () => document.querySelectorAll('[data-undo]').forEach(e => { const s = e.dataset.undo - now(); if (s <= 0) draw(); else $('span', e).textContent = Math.ceil(s); });
setInterval(() => { document.querySelectorAll('.live').forEach(beat); undoTick(); }, 1000);

// ---------- first screen ----------
const newDemo = async () => { const d = await api('demo', {}); S.demo = d; store.set('sv.demo', d); return d; };
const start = note => {
  document.body.className = 'v-start';
  const enter = async (b, key) => { b.disabled = true; b.classList.add('wait'); try { if (!S.demo) await newDemo(); if (key === 'stage') location.href = '/stage'; else { switchTo(S.demo.people.find(p => p.key === key)); poll(); } } catch (e) { toast(e.message); b.disabled = false; b.classList.remove('wait'); } };
  const R = [['cook', 'kitchen', 'The cook', 'Says it once, in any language'], ['counter', 'counter', 'The counter', 'Gets it off Swiggy and Zomato'], ['waiter', 'orders', 'The waiter', 'Offers the table a swap'], ['manager', 'stores', 'The manager', 'Approves what needs approving'], ['owner', 'munshi', 'The owner', 'Asks how tonight is going']];
  root.replaceChildren(h('main', { class: 'start' }, h('section', { class: 'hero' }, h('p', { class: 'brand' }, 'ShiftVoice'), h('div', { class: 'cast', 'aria-hidden': 'true' }, face('orders', 92), face('kitchen', 170), face('munshi', 104)), h('h1', {}, 'Say it’s finished once. Nobody sells it again tonight.'), h('p', {}, 'A team of bots for your restaurant. Talk to them in Hindi, Tamil, Kannada or English.'), note ? h('p', { class: 'warn' }, note) : null),
    h('section', { class: 'who' }, h('h2', {}, 'Try it as'), h('ul', {}, R.map(([k, f, t, s]) => h('li', {}, h('button', { type: 'button', onclick: e => enter(e.currentTarget, k) }, face(f, 48), h('span', {}, h('b', {}, t), h('small', {}, s)), icon('right'))))), h('button', { class: 'b dark wide stagebtn', type: 'button', onclick: e => enter(e.currentTarget, 'stage') }, 'See all the phones together'), h('p', { class: 'dim' }, 'You get your own sample restaurant. Its people, suppliers and orders are made up, and it’s deleted after 7 quiet days.'))));
};

// ---------- guest chat ----------
const guest = () => {
  document.body.className = 'v-chat v-guest';
  const r = Q.get('r') || S.demo?.public, outlet = Q.get('outlet') || 'indiranagar'; let chatId, log = [], busy = false, phase = 'idle', text = '';
  const say = async m => { if (busy) return; busy = true; if (m.text) log.push({ who: 'guest', text: m.text }); paint(); try { let b = { r, chat: chatId, text: m.text, choice: m.choice }; if (m.blob) { b = new FormData(); b.append('audio', m.blob, 'note'); b.append('r', r); b.append('chat', chatId); } const d = await api('guest/say', b); log = d.log; if (m.blob) speak(d.voice); } catch (e) { toast(e.message); if (m.text) { log.pop(); text = m.text; } } busy = false; paint(); };
  const gcard = (c, lastOne) => c.kind === 'pick' ? h('div', { class: 'card opts' + (lastOne ? '' : ' shut') }, c.options.map((o, i) => h('button', { class: 'opt', type: 'button', disabled: !lastOne, onclick: () => say({ choice: i }) }, h('b', {}, 'ABCDE'[i]), h('span', {}, o)))) :
    h('div', { class: 'card' + (c.kind === 'booked' ? ' good' : '') }, h('p', { class: 'lead' }, h('span', {}, `${c.party} ${c.party === 1 ? 'person' : 'people'}`), h('small', {}, c.outlet)), h('p', { class: 'dim' }, c.when), h('p', { class: 'dim' }, c.name + (c.phone ? ', ' + c.phone : '')), c.kind === 'confirm' && lastOne ? h('div', { class: 'acts' }, btn('Book it', '', () => say({ choice: 1 })), btn('Change something', 'soft', () => say({ choice: 0 }))) : null);
  const paint = () => {
    const feed = h('div', { class: 'feed', 'aria-live': 'polite' }, h('p', { class: 'stamp' }, 'Sample restaurant. No real table is booked.'), log.map((m, i) => [h('div', { class: 'msg ' + (m.who === 'guest' ? 'mine' : 'bot') }, m.text), m.card ? gcard(m.card, i === log.length - 1 && !busy) : null]), busy ? h('div', { class: 'msg bot dots' }, h('i'), h('i'), h('i')) : null);
    const input = h('input', { id: 'say', type: 'text', autocomplete: 'off', placeholder: 'Ask or book', 'aria-label': 'Message', value: text }), mic = h('button', { class: 'round mic', type: 'button', 'aria-label': 'Hold to talk' }, icon('mic'));
    const f = h('form', { class: 'composer', onsubmit: e => { e.preventDefault(); const t = input.value.trim(); if (t) { text = ''; say({ text: t }); } } }, input, h('button', { class: 'round go', type: 'submit', 'aria-label': 'Send' }, icon('send')), mic);
    const sync = () => { text = input.value; f.classList.toggle('typed', !!text.trim()); }; input.addEventListener('input', sync); sync();
    talker(mic, { on: p => { phase = p; f.dataset.phase = p; input.placeholder = p === 'listening' ? 'Listening. Let go to send' : 'Ask or book'; mic.replaceChildren(icon(p === 'listening' ? 'stop' : 'mic')); }, done: blob => say({ blob }), fail: toast });
    const typing = document.activeElement?.id === 'say';
    root.replaceChildren(h('main', { class: 'chat' }, h('header', { class: 'bar' }, h('span', { class: 'round none' }), h('div', { class: 'title' }, face('bookings', 34), h('span', {}, h('b', {}, 'Spice Courtyard'), h('small', {}, 'Tables and tonight’s menu'))), h('span', { class: 'round none' })), feed,
      log.length < 2 ? h('div', { class: 'chips' }, ['Is mutton biryani available?', 'Table for four tomorrow at 8', 'நாளைக்கு 8 மணிக்கு 4 பேருக்கு டேபிள் வேணும்'].map(t => h('button', { type: 'button', onclick: () => say({ text: t }) }, t))) : null, f));
    feed.scrollTop = feed.scrollHeight; if (typing || log.length > 1 && matchMedia('(hover:hover)').matches) $('#say').focus();
  };
  api('guest/start', { r, outlet }).then(d => { chatId = d.chat; log = d.log; paint(); }).catch(e => root.replaceChildren(h('main', { class: 'gone' }, face('bookings', 110), h('h1', {}, e.message), h('a', { class: 'b', href: '/' }, 'Open ShiftVoice'))));
};

// ---------- practice delivery app ----------
const shop = () => {
  document.body.className = 'v-shop'; const r = Q.get('r') || S.demo?.public; let outlet = Q.get('outlet') || 'indiranagar', sig = '', was = {};
  const pull = async () => { let d; try { d = await api(`shop?r=${r}&outlet=${outlet}`); } catch (e) { if (e.status === 404) { clearInterval(t); root.replaceChildren(h('main', { class: 'gone' }, face('orders', 110), h('h1', {}, e.message), h('a', { class: 'b', href: '/' }, 'Open ShiftVoice'))); } return; }
    const s = JSON.stringify(d); if (s === sig) return; sig = s;
    root.replaceChildren(h('main', { class: 'shop' }, h('header', {}, h('p', {}, 'Test delivery app'), h('h1', {}, 'Spice Courtyard'), h('select', { id: 'so', 'aria-label': 'Outlet', onchange: e => { outlet = e.target.value; sig = ''; was = {}; pull(); } }, d.outlets.map(o => h('option', { value: o.id, selected: o.id === outlet }, o.name))), h('p', { class: 'dim' }, 'A practice app connected to ShiftVoice. It isn’t Swiggy or Zomato.')),
      h('ul', {}, d.items.map(i => { const flip = was[i.id] !== undefined && was[i.id] !== i.on; was[i.id] = i.on; return h('li', { class: (i.on ? '' : 'off') + (flip ? ' flip' : '') }, h('i', { class: 'veg' + (i.veg ? '' : ' non'), title: i.veg ? 'Veg' : 'Non-veg' }), h('span', {}, h('b', {}, i.name), h('small', {}, i.on ? rupee(i.price) : i.took != null && i.took < 5 ? 'Sold out, the moment the cook said so' : 'Sold out')), i.on ? btn('Order', '', async b => { b.disabled = true; try { const x = await api('shop/order', { r, outlet, dish: i.id }); toast(x.text); } catch (e) { toast(e.message); } b.disabled = false; pull(); }) : null); })))); };
  pull(); const t = setInterval(() => { if (!document.hidden) pull(); }, 900);
};

// ---------- all phones together ----------
const stage = async () => {
  document.body.className = 'v-stage'; if (!S.demo) await newDemo();
  const views = { cook: 'Cook', counter: 'Counter', shop: 'Test delivery app', waiter: 'Waiter', manager: 'Manager', owner: 'Owner', book: 'Guest' }, src = k => k === 'shop' ? `/shop?r=${S.demo.public}` : k === 'book' ? `/book?r=${S.demo.public}` : `/?as=${k}`;
  const phone = k => { const fr = h('iframe', { src: src(k), allow: 'microphone; autoplay; clipboard-write', title: views[k] }); return h('figure', {}, h('figcaption', {}, h('select', { id: 'ph-' + k, 'aria-label': 'Whose phone', onchange: e => { fr.src = src(e.target.value); } }, Object.entries(views).map(([v, n]) => h('option', { value: v, selected: v === k }, n)))), h('div', { class: 'phone' }, fr)); };
  root.replaceChildren(h('main', { class: 'stage' }, h('header', {}, h('h1', {}, 'Say it’s finished once.'), h('p', {}, 'Hold the pot and say “Mutton khatam”, or tap a phrase under it. Watch the other phones.'), h('button', { class: 'b dark', type: 'button', onclick: async e => { e.currentTarget.disabled = true; try { await newDemo(); location.reload(); } catch (x) { toast(x.message); } } }, 'Start fresh')), h('div', { class: 'phones' }, phone('cook'), phone('counter'), phone('shop'))));
};

// ---------- go ----------
const boot = async () => {
  if (location.pathname === '/book') return guest();
  if (location.pathname === '/shop') return shop();
  if (location.pathname === '/stage') return stage().catch(e => { toast(e.message); });
  const j = location.hash.match(/^#join=([\w-]+)$/);
  if (j) { history.replaceState(null, '', '/'); try { const r = await api('join', { code: j[1] }); store.set('sv.me', r.token); store.set('sv.demo', null); S.demo = null; toast(`Welcome, ${r.name}`); } catch (e) { return start(e.message); } }
  S.as = Q.get('as'); token = S.as ? S.demo?.people.find(p => p.key === S.as)?.token : store.get('sv.me');
  if (!token) return start();
  await load(true); if (S.d) { const b = location.hash.slice(1); if (S.d.bots.some(x => x.id === b)) { S.bot = b; draw(); } } poll();
  if (!S.d && token) { root.replaceChildren(h('main', { class: 'gone' }, h('h1', {}, 'No connection'), h('p', {}, 'I’ll keep trying.'))); }
};
boot();
if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('/sw.js').catch(() => {});
}

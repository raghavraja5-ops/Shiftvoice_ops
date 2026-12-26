import { api } from '@/lib/api'
import { BASE } from '@/lib/base'
import type { Line } from '@/lib/types'

export type Phase = 'connecting' | 'listening' | 'thinking' | 'speaking' | 'ended'
export interface Card { title: string; detail: string; state: 'form' | 'ask' | 'saved'; fields?: [string, string][]; missing?: string[]; person?: string }
/** What a call was started for, when a button already said it. */
export type Topic = 'person' | 'limits' | 'kitchen' | 'delivery' | 'tell'
export interface CallView { phase: Phase; lines: Line[]; hearing: string; card: Card | null; muted: boolean; mic: boolean; error: string | null; readers: string[] }

/** One live call from this phone: the microphone goes out, the voice comes back, and either side can cut in. */
export class LiveCall {
  private snap: CallView = { phase: 'connecting', lines: [], hearing: '', card: null, muted: false, mic: true, error: null, readers: [] }
  private subs = new Set<() => void>()
  private ctx = new AudioContext()
  private out = this.ctx.createGain()
  private outMeter = this.ctx.createAnalyser()
  private inMeter: AnalyserNode | null = null
  private ws: WebSocket
  private stream: MediaStream | null = null
  private playing = new Set<AudioBufferSourceNode>()
  private turn = 0; private next = 0; private began = 0; private queued = 0; private rate = 24000
  private generating = false; private leaving = false; private timer = 0; private stopped = -1

  /** Must be made inside a tap: phones only allow sound and the microphone after a touch. */
  constructor(token: string, call?: string, topic?: Topic) {
    void this.ctx.resume()
    this.outMeter.fftSize = 256
    this.out.connect(this.outMeter).connect(this.ctx.destination)
    this.ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}${BASE}api/live`)
    this.ws.binaryType = 'arraybuffer'
    this.ws.onopen = () => this.ws.send(JSON.stringify({ token, call, topic }))
    this.ws.onmessage = e => typeof e.data === 'string' ? this.told(JSON.parse(e.data)) : this.play(e.data)
    this.ws.onclose = () => { if (this.leaving) return; if (this.snap.phase === 'connecting') void this.why().then(() => this.finish()); else this.finish() }
    void this.listen()
  }

  /** A call that never started says what went wrong. */
  private why = async () => { const r = await api<{ open: boolean }>('voice').catch(() => null); this.put({ error: r?.open === false ? 'Live voice is locked. Enter the passcode on the main board first.' : 'Can’t connect the call. Check the internet and try again.' }) }
  get = () => this.snap
  subscribe = (f: () => void) => { this.subs.add(f); return () => { this.subs.delete(f) } }
  private put(x: Partial<CallView>) { this.snap = { ...this.snap, ...x }; this.subs.forEach(f => f()) }

  private async listen() {
    try {
      const st = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } })
      if (this.snap.phase === 'ended') return st.getTracks().forEach(t => t.stop())
      this.stream = st
      await this.ctx.audioWorklet.addModule(BASE + 'mic.js')
      const src = this.ctx.createMediaStreamSource(st), node = new AudioWorkletNode(this.ctx, 'mic', { numberOfOutputs: 0 }), m = this.inMeter = this.ctx.createAnalyser()
      m.fftSize = 256
      node.port.onmessage = e => { if (this.ws.readyState === 1 && !this.snap.muted && this.snap.phase !== 'connecting') this.ws.send(e.data) }
      src.connect(m); src.connect(node)
    } catch { this.put({ mic: false }) }
  }

  private told(m: { t: string; text?: string; final?: boolean; turn?: number; on?: boolean; card?: Card; rate?: number; fatal?: boolean; readers?: string[] }) {
    const { lines } = this.snap
    switch (m.t) {
      case 'ready': this.rate = m.rate ?? 24000; this.put({ phase: 'thinking', readers: m.readers ?? [] }); break
      case 'you': this.put(m.final ? { hearing: '', lines: [...lines, { who: 'them', text: m.text! }] } : { hearing: m.text! }); break
      case 'think': this.turn = m.turn!; this.generating = true; this.began = this.queued = 0; this.volume(1); this.put({ phase: 'thinking', error: null }); break
      case 'ack': this.put({ phase: 'speaking', hearing: m.text || '' }); break
      case 'bot': {
        const last = lines.at(-1)
        this.put({ lines: last?.who === 'bot' && this.fresh === this.turn ? [...lines.slice(0, -1), { ...last, text: last.text + m.text }] : [...lines, { who: 'bot', text: m.text! }] })
        this.fresh = this.turn
        break
      }
      case 'duck': this.volume(m.on ? 0.25 : 1); break
      case 'stop': this.hush(m.turn!); break
      case 'card': this.put({ card: m.card! }); if (m.card!.state === 'saved') navigator.vibrate?.(30); break
      case 'done': this.generating = false; this.settle(); break
      case 'bye': this.leaving = true; this.settle(); break
      case 'err': this.generating = false; this.put({ error: m.text!, phase: m.fatal ? this.snap.phase : 'listening' }); if (m.fatal) { this.leaving = true; this.finish() } break
    }
  }
  private fresh = -1
  private volume(v: number) { this.out.gain.setTargetAtTime(v, this.ctx.currentTime, 0.03) }

  private play(buf: ArrayBuffer) {
    const turn = new DataView(buf).getUint16(0, true)
    if (turn !== (this.turn & 0xffff) || turn === (this.stopped & 0xffff)) return
    const pcm = new Int16Array(buf.slice(2)), b = this.ctx.createBuffer(1, pcm.length, this.rate), ch = b.getChannelData(0)
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768
    const s = this.ctx.createBufferSource(), now = this.ctx.currentTime
    s.buffer = b; s.connect(this.out)
    if (this.next < now) this.next = now + 0.06
    if (!this.began) this.began = this.next
    s.start(this.next); this.next += b.duration; this.queued += b.duration
    this.playing.add(s)
    s.onended = () => { this.playing.delete(s); this.settle() }
    if (this.snap.phase !== 'speaking') this.put({ phase: 'speaking' })
  }
  /** They talked over it: go quiet at once and say how much was heard. */
  private hush(turn: number) {
    const now = this.ctx.currentTime, heard = this.began ? Math.max(0, Math.min(this.queued, now - this.began)) : 0
    this.stopped = turn
    this.playing.forEach(s => { s.onended = null; s.stop() }); this.playing.clear(); this.next = 0
    this.ws.send(JSON.stringify({ t: 'cut', ms: heard * 1000 }))
    const last = this.snap.lines.at(-1)
    if (last?.who === 'bot' && this.fresh === turn) {
      const text = last.text.slice(0, Math.round(last.text.length * (this.queued ? heard / this.queued : 0))).replace(/\s\S*$/, '')
      this.put({ lines: text ? [...this.snap.lines.slice(0, -1), { ...last, text: text + ' …' }] : this.snap.lines.slice(0, -1) })
    }
    this.volume(1); this.put({ phase: 'listening' })
  }
  private settle() {
    if (this.playing.size) return
    if (this.leaving) { clearTimeout(this.timer); this.timer = window.setTimeout(() => this.finish(), 500); return }
    if (!this.generating && this.snap.phase !== 'ended') this.put({ phase: 'listening' })
  }

  type = (text: string) => { if (this.ws.readyState === 1) this.ws.send(JSON.stringify({ t: 'text', text })) }
  yes = () => { if (this.ws.readyState === 1) this.ws.send(JSON.stringify({ t: 'yes' })) }
  mute = () => this.put({ muted: !this.snap.muted, hearing: '' })
  hangUp = () => { this.leaving = true; try { this.ws.send(JSON.stringify({ t: 'bye' })) } catch { /* already closed */ } this.finish() }
  private finish() {
    if (this.snap.phase === 'ended') return
    this.put({ phase: 'ended', hearing: '' })
    this.playing.forEach(s => { s.onended = null; try { s.stop() } catch { /* not started */ } })
    this.stream?.getTracks().forEach(t => t.stop())
    this.ws.close(); void this.ctx.close().catch(() => {})
  }

  /** How loud it is right now, 0 to 1, from whoever is talking. */
  level() {
    const m = this.snap.phase === 'speaking' ? this.outMeter : this.snap.muted ? null : this.inMeter
    if (!m) return 0
    const x = new Uint8Array(256)
    m.getByteTimeDomainData(x)
    return Math.min(1, Math.sqrt(x.reduce((n, v) => n + (v - 128) ** 2, 0) / x.length) / 30)
  }
}

/** The ringing sound and buzz, until it's answered. Phones that haven't been touched yet stay silent. */
export function ringing() {
  let ctx: AudioContext | null = null
  const once = () => {
    navigator.vibrate?.([400, 200, 400])
    try {
      ctx ??= new AudioContext()
      if (ctx.state !== 'running') return
      const t = ctx.currentTime
      for (const [f, at] of [[523, 0], [659, 0.16], [784, 0.32], [659, 0.48]]) {
        const o = ctx.createOscillator(), g = ctx.createGain()
        o.type = 'sine'; o.frequency.value = f
        g.gain.setValueAtTime(0, t + at); g.gain.linearRampToValueAtTime(0.12, t + at + 0.02); g.gain.exponentialRampToValueAtTime(0.001, t + at + 0.5)
        o.connect(g).connect(ctx.destination); o.start(t + at); o.stop(t + at + 0.55)
      }
    } catch { /* silent is fine */ }
  }
  once()
  const i = setInterval(once, 2200)
  return () => { clearInterval(i); navigator.vibrate?.(0); void ctx?.close().catch(() => {}) }
}

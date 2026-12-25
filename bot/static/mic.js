// Turns the microphone into 16 kHz, 16-bit sound in 40 ms pieces.
registerProcessor('mic', class extends AudioWorkletProcessor {
  constructor() { super(); this.step = sampleRate / 16000; this.pos = 0; this.sum = 0; this.n = 0; this.out = new Int16Array(640); this.i = 0 }
  process([input]) {
    const x = input[0]
    if (!x) return true
    for (let k = 0; k < x.length; k++) {
      this.sum += x[k]; this.n++; this.pos++
      if (this.pos >= this.step) {
        const v = Math.max(-1, Math.min(1, this.sum / this.n))
        this.pos -= this.step; this.sum = 0; this.n = 0
        this.out[this.i++] = v * 32767
        if (this.i === 640) { this.port.postMessage(this.out.buffer, [this.out.buffer]); this.out = new Int16Array(640); this.i = 0 }
      }
    }
    return true
  }
})

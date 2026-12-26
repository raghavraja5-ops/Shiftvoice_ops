import { useEffect, useRef, useState } from 'react'

/** Records one spoken note, up to a set length, and hands it over when it stops. */
export function useRecorder(longest: number, onDone: (audio: Blob) => void) {
  const [left, setLeft] = useState<number | null>(null), [error, setError] = useState<string | null>(null), rec = useRef<MediaRecorder | null>(null), gone = useRef(false), on = left !== null
  useEffect(() => { gone.current = false; return () => { gone.current = true; if (rec.current?.state === 'recording') rec.current.stop() } }, [])
  useEffect(() => { if (!on) return; const t = setInterval(() => setLeft(x => x === null ? x : Math.max(0, x - 1)), 1000); return () => clearInterval(t) }, [on])
  useEffect(() => { if (left === 0 && rec.current?.state === 'recording') rec.current.stop() }, [left])
  const start = async () => {
    setError(null)
    let mic: MediaStream
    try { mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }) } catch { setError('The microphone is off. Allow it for this site and try again.'); return }
    if (gone.current) { mic.getTracks().forEach(t => t.stop()); return }
    const type = ['audio/webm', 'audio/mp4', 'audio/ogg'].find(t => MediaRecorder.isTypeSupported(t)), r = rec.current = new MediaRecorder(mic, type ? { mimeType: type } : undefined), parts: Blob[] = []
    r.ondataavailable = e => { if (e.data.size) parts.push(e.data) }
    r.onstop = () => { mic.getTracks().forEach(t => t.stop()); if (gone.current) return; setLeft(null); onDone(new Blob(parts, { type: (r.mimeType || type || 'audio/webm').split(';')[0] })) }
    r.start(); setLeft(longest)
  }
  return { left, on, error, start, stop: () => rec.current?.stop() }
}

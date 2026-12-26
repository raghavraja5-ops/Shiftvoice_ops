import { BASE } from '@/lib/base'
import { BatteryFullIcon, CellSignalFullIcon, WifiHighIcon } from '@phosphor-icons/react'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { cn } from '@/lib/format'
import type { Role } from '@/lib/types'

/** The real sizes of an iPhone and an iPad mini lying down, and the border drawn around each. */
const KIND = {
  phone: { w: 375, h: 812, edge: 10, round: 'rounded-[3.5rem] border-10', inner: 'inset-2 rounded-[2.75rem]' },
  tablet: { w: 1133, h: 744, edge: 20, round: 'rounded-[2.5rem] border-20', inner: 'inset-4.5 rounded-[1rem]' },
}
const time = () => new Date().toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit' }).replace(/\s?[ap]m/i, '')

/** One person's live screen, drawn as the device they'd hold. Without a frame it fills the space, as on a real phone. */
export function Device({ kind, frame, who, role, label }: { kind: keyof typeof KIND; frame: boolean; who: string; role: Role; label: string }) {
  const k = KIND[kind], W = k.w + k.edge * 2, H = k.h + k.edge * 2, box = useRef<HTMLDivElement>(null), view = useRef<HTMLIFrameElement>(null), [scale, setScale] = useState(0), [now, setNow] = useState(time)
  useLayoutEffect(() => {
    if (!frame) return
    const fit = () => { const b = box.current!; setScale(Math.min(1, b.clientWidth / W, b.clientHeight / H)) }, o = new ResizeObserver(fit)
    fit(); o.observe(box.current!)
    return () => o.disconnect()
  }, [frame, W, H])
  useEffect(() => { const i = setInterval(() => setNow(time()), 10000); return () => clearInterval(i) }, [])
  // The page inside keeps clear of the drawn edges. Set from here so a call isn't cut when the window changes size.
  const dress = () => { const r = view.current?.contentDocument?.documentElement; if (r) { if (frame) r.dataset.frame = kind; else delete r.dataset.frame } }
  useEffect(dress, [frame, kind])
  const [src] = useState(`${BASE}${role}?as=${who}${frame ? `&frame=${kind}` : ''}`)
  return (
    <div ref={box} className="relative grid size-full place-items-center overflow-hidden">
      <div style={frame ? { width: W, height: H, transform: `translate(-50%, -50%) scale(${scale})` } : undefined} className={cn(frame ? 'absolute top-1/2 left-1/2' : 'size-full', frame && !scale && 'invisible')}>
        <div className={cn('isolate overflow-hidden bg-canvas', frame ? cn('absolute', k.inner) : 'size-full')}>
          <iframe ref={view} onLoad={dress} src={src} title={label} allow="microphone; autoplay; clipboard-write" className="block size-full" />
          {frame && <div aria-hidden className={cn('pointer-events-none absolute inset-x-0 top-0 flex items-center justify-between font-medium text-white mix-blend-difference', kind === 'phone' ? 'h-13.5 px-8 pt-1' : 'h-7 px-5 text-xs')}><span>{now}</span><span className="flex items-center gap-1"><CellSignalFullIcon weight="fill" className="size-4" /><WifiHighIcon weight="bold" className="size-4" /><BatteryFullIcon weight="fill" className="size-6" /></span></div>}
          {frame && kind === 'phone' && <div aria-hidden className="pointer-events-none absolute top-3 left-1/2 h-8 w-28 -translate-x-1/2 rounded-full bg-black" />}
          {frame && kind === 'phone' && <div aria-hidden className="pointer-events-none absolute bottom-1.5 left-1/2 h-1 w-32 -translate-x-1/2 rounded-full bg-white mix-blend-difference" />}
        </div>
        {/* Drawn over the page, so no line shows where the two meet at odd sizes. */}
        {frame && <div aria-hidden className={cn('pointer-events-none absolute inset-0 border-ink', k.round)} />}
      </div>
    </div>
  )
}

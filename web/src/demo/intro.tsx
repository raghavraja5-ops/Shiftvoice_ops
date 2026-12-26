import { ALONE, BASE } from '@/lib/base'
import { ArrowLeftIcon, ArrowRightIcon, PhoneXIcon, SpeakerHighIcon, StopIcon } from '@phosphor-icons/react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { cn } from '@/lib/format'
import type { Lang, Place } from '@/lib/types'
import { Avatar, Button, Panel, Row, Tag, Voice } from '@/ui/base'

/** The parotta shift of the example, empty or taken. */
const Shift = ({ children, className }: { children: ReactNode; className?: string }) => (
  <div className={cn('grid gap-1 rounded-2xl p-5', className)}><p className="text-sm">Tomorrow, 3 pm to 11 pm</p><p className="text-xl font-medium">Parotta shift</p>{children}</div>
)

function Problem() {
  const tried: [string, string][] = [['Murugan', 'Didn’t pick up'], ['Senthil', 'Asked for more money'], ['Palani', 'Will call back']]
  return <div className="grid gap-4">
    <Shift className="bg-well"><p>Nobody is coming</p></Shift>
    <Panel>{tried.map(([n, t]) => <Row key={n} lead={<Avatar name={n} />} title={`Vijay calls ${n}`} sub={t}><PhoneXIcon weight="fill" aria-hidden className="size-5 text-ink-2" /></Row>)}</Panel>
  </div>
}

/** The one thing worth watching: a call that ends with the empty shift filled. */
function Works() {
  const said: [string, string][] = [['bot', 'Hello Murugan, I’m calling from Erode Mess for Karthik. Ramesh can’t come tomorrow. Can you take the parotta shift?'], ['them', 'What will I get?'], ['bot', '₹1,200 extra.'], ['them', 'Okay, I’ll come.']]
  return <div className="grid gap-4">
    <ol className="grid gap-2 rounded-2xl bg-ink p-5 text-canvas">{said.map(([who, text], i) => <li key={text} style={{ animationDelay: `${300 + i * 650}ms` }} className={cn('step max-w-[85%] rounded-xl px-4 py-2.5 text-sm', who === 'bot' ? 'justify-self-start bg-canvas/15' : 'justify-self-end bg-canvas text-ink')}><span className="sr-only">{who === 'bot' ? 'ShiftVoice: ' : 'Murugan: '}</span>{text}</li>)}</ol>
    <div className="relative grid *:[grid-area:1/1]"><Shift className="bg-well"><p>Nobody is coming</p></Shift>
      <Shift className="step-fill bg-kitchen"><div className="flex items-center justify-between gap-4"><p>Murugan is coming</p><Tag tone="good">₹1,200 extra pay</Tag></div></Shift></div>
  </div>
}

const HEAR: { lang: Lang; own: string; name: string; text: string }[] = [
  { lang: 'ta-IN', own: 'தமிழ்', name: 'Tamil', text: 'வணக்கம் முருகன், ஈரோடு மெஸ்-ல இருந்து கார்த்திக் சார்பா பேசறேன்.' },
  { lang: 'hi-IN', own: 'हिन्दी', name: 'Hindi', text: 'नमस्ते हरप्रीत जी, दिल्ली ढाबा से बोल रहा हूँ, रोहित जी की तरफ़ से।' },
  { lang: 'te-IN', own: 'తెలుగు', name: 'Telugu', text: 'నమస్తే శ్రీనివాస్ గారు, ఢిల్లీ ధాబా నుంచి రోహిత్ గారి తరఫున మాట్లాడుతున్నాను.' },
  { lang: 'kn-IN', own: 'ಕನ್ನಡ', name: 'Kannada', text: 'ನಮಸ್ಕಾರ ಮಂಜುನಾಥ್, ದೆಹಲಿ ಢಾಬಾ ಇಂದ ರೋಹಿತ್ ಅವರ ಪರವಾಗಿ ಮಾತಾಡ್ತಿದ್ದೀನಿ.' },
]
function Languages() {
  const [on, setOn] = useState<Lang | null>(null), audio = useRef<HTMLAudioElement | null>(null)
  const stop = () => { audio.current?.pause(); audio.current = null; setOn(null) }
  const play = (lang: Lang) => {
    stop()
    const a = audio.current = new Audio(`${BASE}voice/${lang.slice(0, 2)}.mp3`)
    setOn(lang); a.onended = a.onerror = () => { if (audio.current === a) stop() }
    a.play().catch(() => { if (audio.current === a) stop() })
  }
  useEffect(() => stop, []) // eslint-disable-line
  return <Panel>{HEAR.map(h => <Row key={h.lang} onClick={() => on === h.lang ? stop() : play(h.lang)} className="items-start py-4" title={<><span lang={h.lang}>{h.own}</span><span className="sr-only">, hear a call in {h.name}</span></>} sub={<span lang={h.lang} className="block">{h.text}</span>}
    lead={<span className={cn('grid size-10 shrink-0 place-items-center rounded-xl', on === h.lang ? 'bg-ink text-canvas' : 'bg-well')}>{on === h.lang ? <Voice className="voice-ring" /> : <SpeakerHighIcon weight="fill" className="size-5" />}</span>}>{on === h.lang && <StopIcon weight="fill" aria-hidden className="mt-3 size-4 text-ink-2" />}</Row>)}</Panel>
}

const SLIDES: { title: string; text: string; Show: () => ReactNode }[] = [
  { title: 'It’s 6 pm and Ramesh can’t come tomorrow', text: (ALONE ? '' : 'ShiftVoice OS covers sample outlets Erode Mess, Delhi Dhaba, and Spice Courtyard. ') + 'Vijay runs a small restaurant. Now he has to phone the whole team, agree the extra pay, and still remember it on payday.', Show: Problem },
  { title: 'ShiftVoice makes the calls', text: 'It phones the people who can do the job, one at a time, and agrees the pay within the limit Vijay sets. The roster and the pay record update by themselves.', Show: Works },
  { title: 'Everyone talks in their own language', text: 'Sarvam listens, answers and speaks live, so a cook can interrupt, bargain or ask about their pay. Tap a language to hear a call begin.', Show: Languages },
]

/** What this is, in three short slides. The app is one tap away on each of them. */
export function Intro({ done }: { done: (place?: Place) => void }) {
  const [i, setI] = useState(0), head = useRef<HTMLHeadingElement>(null), moved = useRef(false), last = i === SLIDES.length - 1, { title, text, Show } = SLIDES[i]
  const to = (n: number) => { if (n < 0 || n >= SLIDES.length || n === i) return; moved.current = true; setI(n) }
  useEffect(() => { if (moved.current) { head.current?.focus({ preventScroll: true }); scrollTo(0, 0) } }, [i])
  useEffect(() => { const f = (e: KeyboardEvent) => { if (e.key === 'ArrowRight') to(i + 1); if (e.key === 'ArrowLeft') to(i - 1) }; addEventListener('keydown', f); return () => removeEventListener('keydown', f) }) // eslint-disable-line
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="pt-safe"><div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-5 lg:h-20 lg:px-10"><p className="text-xl font-medium">ShiftVoice OS</p>{!last && <Button size="sm" onClick={() => done()}>Open the app</Button>}</div></header>
      <main className="mx-auto grid w-full max-w-6xl flex-1 content-start gap-8 px-5 pt-4 pb-8 sm:px-10 lg:grid-cols-2 lg:content-center lg:items-center lg:gap-20 lg:pt-0">
        <div key={`t${i}`} className="enter grid gap-4"><h1 ref={head} tabIndex={-1} className="text-2xl outline-none lg:text-3xl">{title}</h1><p className="max-w-[46ch] text-ink-2 lg:text-xl">{text}</p></div>
        <div key={`s${i}`} className="enter w-full max-w-lg justify-self-center lg:justify-self-end"><Show /></div>
      </main>
      <footer className="sticky bottom-0 border-t border-line bg-canvas pb-safe"><div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-3 px-5 pt-4 sm:px-10">
        <p className="text-sm text-ink-2 max-sm:sr-only" aria-live="polite">{i + 1} of {SLIDES.length}</p>
        <div className="flex gap-2 max-sm:w-full">
          {i > 0 && <Button aria-label="Back" className="px-3.5" onClick={() => to(i - 1)}><ArrowLeftIcon weight="bold" className="size-5" /></Button>}
          {last ? <><Button look="primary" className="max-sm:min-w-0 max-sm:flex-1 max-sm:px-2" onClick={() => done('erode')}><span className="max-sm:sr-only">Open</span>Erode Mess</Button><Button look="primary" className="max-sm:min-w-0 max-sm:flex-1 max-sm:px-2" onClick={() => done('dhaba')}><span className="max-sm:sr-only">Open</span>Delhi Dhaba</Button>{!ALONE && <Button look="plain" className="max-sm:min-w-0" nativeButton={false} render={<a href="/console" />}>Spice Courtyard</Button>}</>
            : <Button look="primary" className="max-sm:flex-1" onClick={() => to(i + 1)}>Next<ArrowRightIcon weight="bold" className="size-4" /></Button>}
        </div></div></footer>
    </div>
  )
}

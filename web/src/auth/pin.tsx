import { useContext, useState } from 'react'
import { useAction } from '@/lib/live'
import { SessionContext } from '@/lib/session'
import { WORDS } from '@/lib/words'
import { Button, Mark, notify, Problem, Sheet } from '@/ui/base'
import { Pin } from './sign-in'

/** The first thing after a sign-in link: a PIN of their own, so the next sign-in doesn't need a link. */
export function ChoosePin() {
  const { s, d } = useContext(SessionContext)!, w = WORDS[d.me.lang], a = useAction(), [pin, setPin] = useState('')
  return (
    <main lang={d.me.lang.slice(0, 2)} className="mx-auto flex min-h-dvh max-w-sm flex-col px-5 pt-[calc(1.5rem+var(--top))] pb-[calc(1.5rem+var(--bottom))]">
      <p className="flex min-h-12 items-center gap-3 font-medium"><Mark />{d.restaurant}</p>
      <form className="my-auto grid gap-5 py-10" onSubmit={e => { e.preventDefault(); void a.run('pin', () => s.post('pin', { pin })) }}>
        <div className="grid gap-2"><h1 className="text-2xl">{w.choosePin}</h1><p className="text-ink-2">{w.choosePinNote}</p></div>
        <div><p className="text-sm font-medium">{w.signName}</p><p className="mt-1 text-xl font-medium break-all">{d.me.sign_in}</p></div>
        <input hidden readOnly name="username" autoComplete="username" value={d.me.sign_in ?? ''} />
        <Pin fresh label={w.pin} value={pin} onChange={setPin} /><Problem>{a.error}</Problem>
        <Button type="submit" look="primary" busy={!!a.busy} disabled={pin.length < 6}>{w.save}</Button>
      </form>
    </main>
  )
}

export function ChangePin({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { s, d } = useContext(SessionContext)!, w = WORDS[d.me.lang], a = useAction(), [was, setWas] = useState(''), [pin, setPin] = useState('')
  const close = () => { setWas(''); setPin(''); a.clear(); onClose() }
  const save = async () => { if (await a.run('pin', () => s.post('pin', { was, pin }))) { close(); notify(w.saved) } }
  return <Sheet open={open} onClose={close} title={w.changePin} note={d.me.sign_in} footer={<><Problem>{a.error}</Problem><Button look="primary" busy={!!a.busy} disabled={was.length < 5 || pin.length < 6} onClick={() => void save()}>{w.save}</Button></>}>
    <div className="grid gap-5"><Pin label={w.oldPin} value={was} onChange={setWas} /><Pin fresh label={w.newPin} value={pin} onChange={setPin} /></div></Sheet>
}

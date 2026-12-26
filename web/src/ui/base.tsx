import { AlertDialog } from '@base-ui/react/alert-dialog'
import { Button as Base } from '@base-ui/react/button'
import { Drawer } from '@base-ui/react/drawer'
import { Toast } from '@base-ui/react/toast'
import { CaretDownIcon, CircleNotchIcon, WarningCircleIcon, XIcon } from '@phosphor-icons/react'
import { useRef, useSyncExternalStore, type ComponentProps, type ReactNode, type Ref } from 'react'
import { cn } from '@/lib/format'

export const Voice = ({ className, ref }: { className?: string; ref?: Ref<HTMLSpanElement> }) => <span ref={ref} aria-hidden className={cn('voice size-9 shrink-0', className)}><i /><i /><i /><i /></span>
export const Mark = ({ className }: { className?: string }) => <Voice className={cn('size-10 rounded-xl bg-ink text-canvas', className)} />

const LOOK = {
  primary: 'bg-ink text-canvas hover:bg-ink-hover',
  soft: 'bg-well text-ink hover:bg-well-2',
  white: 'bg-canvas text-ink hover:bg-canvas/75',
  plain: 'text-ink-2 hover:bg-well hover:text-ink',
  danger: 'bg-bad-soft text-bad hover:bg-bad hover:text-canvas',
}
const SIZE = { sm: 'h-10 px-4 text-sm', md: 'h-12 px-5', call: 'h-14 px-6' }

type ButtonProps = Omit<ComponentProps<typeof Base>, 'className'> & { look?: keyof typeof LOOK; size?: keyof typeof SIZE; icon?: ReactNode; busy?: boolean; className?: string }
export function Button({ look = 'soft', size = 'md', icon, busy, disabled, className, children, ...p }: ButtonProps) {
  return (
    <Base {...p} disabled={disabled || busy} focusableWhenDisabled={busy} aria-busy={busy || undefined}
      className={cn('press relative inline-flex shrink-0 items-center justify-center rounded-xl font-medium whitespace-nowrap data-disabled:opacity-40', busy && 'data-disabled:opacity-100', LOOK[look], SIZE[size], icon && (size === 'sm' ? 'pl-3.5' : 'pl-4.5'), className)}>
      <span className={cn('inline-flex items-center gap-2', busy && 'opacity-0')}>{icon}{children}</span>
      {busy && <CircleNotchIcon weight="bold" className="absolute size-5 animate-spin" aria-hidden />}
    </Base>
  )
}
export function IconButton({ label, className, children, ...p }: Omit<ComponentProps<typeof Base>, 'className'> & { label: string; className?: string }) {
  return <Base {...p} aria-label={label} className={cn('press grid size-10 shrink-0 place-items-center rounded-xl bg-well text-ink hover:bg-well-2 data-disabled:opacity-40', className)}>{children}</Base>
}

/** One bordered group. Rows inside it are split by the same hairline. */
export const Panel = ({ className, ...p }: ComponentProps<'div'>) => <div {...p} className={cn('overflow-hidden rounded-2xl border border-line bg-canvas', className)} />

type RowProps = { lead?: ReactNode; title: ReactNode; sub?: ReactNode; children?: ReactNode; onClick?: () => void; disabled?: boolean; className?: string }
/** Every line in every list. Opens something when it has onClick. */
export function Row({ lead, title, sub, children, onClick, disabled, className }: RowProps) {
  const look = cn('flex min-h-16 w-full items-center gap-4 border-t border-line px-5 py-3 text-left first:border-t-0', className)
  const body = <>{lead}<span className="min-w-0 flex-1"><span className="block font-medium">{title}</span>{sub && <span className="block text-sm text-ink-2">{sub}</span>}</span>{children}</>
  return onClick ? <button type="button" onClick={onClick} disabled={disabled} className={cn(look, 'press-row disabled:opacity-45')}>{body}</button> : <div className={look}>{body}</div>
}
export const Facts = ({ rows }: { rows: [string, ReactNode][] }) => <dl className="grid gap-2">{rows.map(([k, v]) => <div key={k} className="flex justify-between gap-6"><dt className="text-ink-2">{k}</dt><dd className="text-right">{v}</dd></div>)}</dl>

export function Section({ title, aside, children, className }: { title: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn('grid grid-cols-[minmax(0,1fr)] content-start gap-3', className)}>
      <div className="flex min-h-10 items-center justify-between gap-3"><h2 className="text-xl">{title}</h2>{aside}</div>
      {children}
    </section>
  )
}
export const PageTitle = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 lg:mb-8"><h1 className="text-2xl lg:text-3xl">{title}</h1>{children && <div className="flex max-w-full min-w-0 flex-wrap items-center gap-2">{children}</div>}</div>
)
export const Avatar = ({ name, className }: { name: string; className?: string }) => <span aria-hidden className={cn('grid size-10 shrink-0 place-items-center rounded-xl bg-well text-sm font-medium', className)}>{name[0]}</span>

const TONE = { ink: 'bg-ink text-canvas', good: 'bg-good text-good-ink', wait: 'bg-wait text-wait-ink', bad: 'bg-bad-soft text-bad', quiet: 'bg-well text-ink-2' }
export type Tone = keyof typeof TONE
export const Tag = ({ tone = 'quiet', children, className }: { tone?: Tone; children: ReactNode; className?: string }) =>
  <span className={cn('inline-flex min-h-7 shrink-0 items-center gap-1 rounded-lg px-2 text-xs font-medium whitespace-nowrap', TONE[tone], className)}>{children}</span>

/** The colour of a shift, wherever it's shown. */
const STATION: Record<string, string> = { counter: 'bg-counter', service: 'bg-service', cleaning: 'bg-cleaning' }
export const tint = (station: string) => STATION[station] ?? 'bg-kitchen'

export function Problem({ children, className }: { children: ReactNode; className?: string }) {
  if (!children) return null
  return <p role="alert" className={cn('enter flex items-start gap-2 text-sm font-medium text-bad', className)}><WarningCircleIcon weight="fill" className="mt-0 size-4 shrink-0" aria-hidden />{children}</p>
}
export const Empty = ({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) => (
  <div className="grid justify-items-start gap-1 px-5 py-6"><p className="font-medium">{title}</p>{children && <p className="max-w-[44ch] text-sm text-ink-2">{children}</p>}{action && <div className="mt-3">{action}</div>}</div>
)

const wideQuery = matchMedia('(min-width: 60rem)')
const onWide = (f: () => void) => { wideQuery.addEventListener('change', f); return () => wideQuery.removeEventListener('change', f) }
export const useWide = () => useSyncExternalStore(onWide, () => wideQuery.matches)

/** Details of one thing. Slides in from the right on a computer and up from the bottom on a phone. */
export function Sheet({ open, onClose, title, note, children, footer }: { open: boolean; onClose: () => void; title: string; note?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  const popup = useRef<HTMLDivElement>(null), wide = useWide()
  return (
    <Drawer.Root open={open} onOpenChange={o => { if (!o) onClose() }} swipeDirection={wide ? 'right' : 'down'}>
      <Drawer.Portal>
        <Drawer.Backdrop className="fixed inset-0 z-40 bg-ink opacity-[calc(0.4*(1-var(--drawer-swipe-progress)))] transition-opacity duration-300 ease-drawer data-ending-style:opacity-0 data-starting-style:opacity-0 data-swiping:duration-0" />
        <Drawer.Viewport className="fixed inset-0 z-50 flex items-end justify-center lg:items-stretch lg:justify-end">
          <Drawer.Popup ref={popup} initialFocus={popup}
            className="flex max-h-[calc(100dvh-2.5rem-var(--top))] w-full flex-col rounded-t-2xl bg-canvas outline-none [transform:translateY(var(--drawer-swipe-movement-y))] transition-transform duration-300 ease-drawer data-ending-style:duration-200 data-ending-style:[transform:translateY(100%)] data-starting-style:[transform:translateY(100%)] data-swiping:select-none data-swiping:duration-0 sm:max-w-lg lg:max-h-none lg:w-[28rem] lg:rounded-none lg:pt-[var(--top)] lg:[transform:translateX(var(--drawer-swipe-movement-x))] lg:data-ending-style:[transform:translateX(100%)] lg:data-starting-style:[transform:translateX(100%)]">
            <div aria-hidden className="mx-auto mt-2 h-1 w-10 shrink-0 rounded-full bg-well-2 lg:hidden" />
            <div className="flex shrink-0 items-start gap-4 p-5 lg:p-6">
              <div className="min-w-0 flex-1"><Drawer.Title className="text-2xl">{title}</Drawer.Title>{note && <Drawer.Description className="mt-1 text-ink-2">{note}</Drawer.Description>}</div>
              <Drawer.Close render={<IconButton label="Close"><XIcon weight="bold" className="size-4" /></IconButton>} />
            </div>
            <Drawer.Content className={cn('min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 pt-1 lg:px-6', footer ? 'pb-5' : 'pb-safe lg:pb-6')}>{children}</Drawer.Content>
            {footer && <div className="grid shrink-0 gap-2 border-t border-line px-5 pt-4 pb-safe lg:px-6 lg:pb-6">{footer}</div>}
          </Drawer.Popup>
        </Drawer.Viewport>
      </Drawer.Portal>
    </Drawer.Root>
  )
}

/** Asks before something that can't be taken back. */
export function Confirm({ open, onClose, title, note, yes, no = 'Go back', onYes, busy, error, look = 'danger' }: { open: boolean; onClose: () => void; title: string; note: string; yes: string; no?: string; onYes: () => void; busy?: boolean; error?: string | null; look?: 'danger' | 'primary' }) {
  return (
    <AlertDialog.Root open={open} onOpenChange={o => { if (!o) onClose() }}>
      <AlertDialog.Portal>
        <AlertDialog.Backdrop className="fixed inset-0 z-60 bg-ink/40 transition-opacity duration-200 ease-out data-ending-style:opacity-0 data-starting-style:opacity-0" />
        <AlertDialog.Viewport className="fixed inset-0 z-60 grid place-items-center p-4">
          <AlertDialog.Popup className="grid w-full max-w-sm gap-5 rounded-2xl bg-canvas p-5 outline-none transition-[opacity,scale] duration-200 ease-out data-ending-style:scale-98 data-ending-style:opacity-0 data-starting-style:scale-98 data-starting-style:opacity-0">
            <div className="grid gap-1"><AlertDialog.Title className="text-xl">{title}</AlertDialog.Title><AlertDialog.Description className="text-ink-2">{note}</AlertDialog.Description></div>
            <Problem>{error}</Problem>
            <div className="grid gap-2"><Button look={look} className={cn(look === 'danger' && 'bg-bad text-canvas hover:bg-bad/90')} onClick={onYes} busy={busy}>{yes}</Button><AlertDialog.Close render={<Button>{no}</Button>} /></div>
          </AlertDialog.Popup>
        </AlertDialog.Viewport>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}

export const toasts = Toast.createToastManager()
export const notify = (title: string) => { toasts.add({ title, timeout: 4000 }) }
export function Toasts() {
  return (
    <Toast.Provider toastManager={toasts} limit={1}>
      <Toast.Portal><Toast.Viewport className="fixed inset-x-4 bottom-[calc(6rem+var(--bottom))] z-90 mx-auto max-w-sm"><ToastList /></Toast.Viewport></Toast.Portal>
    </Toast.Provider>
  )
}
function ToastList() {
  return Toast.useToastManager().toasts.map(t => (
    <Toast.Root key={t.id} toast={t} swipeDirection={['down', 'left', 'right']}
      className="absolute inset-x-0 bottom-0 rounded-xl bg-ink text-canvas [transform:translate(var(--toast-swipe-movement-x),var(--toast-swipe-movement-y))] transition-[transform,opacity] duration-200 ease-out data-ending-style:opacity-0 data-limited:opacity-0 data-starting-style:opacity-0 data-starting-style:[transform:translateY(8px)]">
      <Toast.Content className="px-5 py-4"><Toast.Title className="text-sm font-medium" /></Toast.Content>
    </Toast.Root>
  ))
}

export const inputClass = 'h-12 w-full min-w-0 rounded-xl border border-ink/25 bg-canvas px-4 text-base text-ink placeholder:text-ink-2 focus-visible:border-focus focus-visible:outline-1 focus-visible:-outline-offset-2'
export const Select = ({ className, children, ...p }: ComponentProps<'select'>) => <span className={cn('relative block', className)}><select {...p} className={cn(inputClass, 'appearance-none truncate pr-10')}>{children}</select><CaretDownIcon weight="bold" aria-hidden className="pointer-events-none absolute top-1/2 right-4 -mt-2 size-4 text-ink-2" /></span>
export const Field = ({ label, children }: { label: string; children: ReactNode }) => <label className="grid gap-2"><span className="text-sm font-medium">{label}</span>{children}</label>
export function Rupees({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) {
  return <Field label={label}><span className="relative"><span aria-hidden className="absolute inset-y-0 left-4 grid place-items-center text-ink-2">₹</span><input className={cn(inputClass, 'pl-9')} inputMode="numeric" value={value} onChange={e => onChange(e.target.value.replace(/\D/g, '').slice(0, 6))} /></span></Field>
}
/** On or off, for picking several out of a few. */
export const Toggle = ({ on, className, ...p }: ComponentProps<'button'> & { on: boolean }) => <button type="button" {...p} aria-pressed={on} className={cn('press h-10 rounded-xl px-4 text-sm font-medium', on ? 'bg-ink text-canvas' : 'bg-well hover:bg-well-2', className)} />
export const Toggled = ({ label, ...p }: Omit<ComponentProps<'input'>, 'type'> & { label?: string }) => <input {...p} aria-label={label} type="checkbox" role="switch" className="relative h-7 w-12 shrink-0 cursor-pointer appearance-none rounded-full bg-ink/30 transition-colors before:absolute before:top-1 before:left-1 before:size-5 before:rounded-full before:bg-canvas before:transition-transform checked:bg-ink checked:before:translate-x-5 disabled:opacity-60" />
export const Switch = ({ label, ...p }: Omit<ComponentProps<'input'>, 'type'> & { label: string }) => <label className="flex min-h-16 items-center gap-4 border-t border-line px-5 py-3"><span className="flex-1 font-medium">{label}</span><Toggled {...p} /></label>

/** One choice out of a few. */
export function Choice({ options, value, onChange, label, className }: { options: { id: string; name: string }[]; value: string; onChange: (v: string) => void; label: string; className?: string }) {
  return (
    <div role="group" aria-label={label} className={cn('no-bar flex max-w-full gap-1 overflow-x-auto rounded-xl bg-well p-1', className)}>
      {options.map(o => <button key={o.id} type="button" aria-pressed={o.id === value} onClick={() => onChange(o.id)} className={cn('press h-10 flex-1 rounded-lg px-4 text-sm font-medium whitespace-nowrap text-ink-2 hover:text-ink', o.id === value && 'bg-canvas text-ink')}>{o.name}</button>)}
    </div>
  )
}
const BLANKS = [0, 1, 2, 3, 4, 5]
export const Loading = ({ rows = 4 }: { rows?: number }) => (
  <div role="status" aria-label="Loading" className="grid gap-6"><span className="placeholder-bar h-9 w-44" />
    <Panel>{BLANKS.slice(0, rows).map(i => <Row key={i} title={<span className="placeholder-bar mb-2 block h-4 w-2/5" />} sub={<span className="placeholder-bar block h-3 w-3/5" />} />)}</Panel></div>
)

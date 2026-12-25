import { AlertDialog } from '@base-ui/react/alert-dialog'
import { Button as Base } from '@base-ui/react/button'
import { Drawer } from '@base-ui/react/drawer'
import { Toast } from '@base-ui/react/toast'
import { CircleNotchIcon, WarningCircleIcon, XIcon } from '@phosphor-icons/react'
import { useRef, useSyncExternalStore, type ComponentProps, type ReactNode } from 'react'
import { cn } from '@/lib/format'

export const Mark = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 64 64" aria-hidden className={cn('size-8', className)}><rect width="64" height="64" rx="20" className="fill-ink" /><g className="stroke-canvas" strokeWidth="5" strokeLinecap="round"><path d="M16 28v8" /><path d="M26.700 20v24" /><path d="M37.300 25v14" /><path d="M48 29v6" /></g></svg>
)

const LOOK = {
  primary: 'bg-ink text-canvas hover:bg-ink-hover active:bg-ink-press',
  outline: 'border-[1.5px] border-ink text-ink hover:bg-ink hover:text-canvas',
  soft: 'bg-well text-ink hover:bg-well-2',
  plain: 'text-ink-2 hover:bg-well hover:text-ink',
  danger: 'text-bad hover:bg-bad-soft',
  dangerSolid: 'bg-bad text-canvas',
}
const SIZE = { sm: 'h-10 rounded-xl px-3.5 text-sm', md: 'h-12 rounded-2xl px-4.5 text-base', lg: 'h-[3.375rem] rounded-[1.25rem] px-5 text-base' }

type ButtonProps = Omit<ComponentProps<typeof Base>, 'className'> & { look?: keyof typeof LOOK; size?: keyof typeof SIZE; busy?: boolean; className?: string }
export function Button({ look = 'soft', size = 'md', busy, disabled, className, children, ...p }: ButtonProps) {
  return (
    <Base {...p} disabled={disabled || busy} focusableWhenDisabled={busy} aria-busy={busy || undefined}
      className={cn('press relative inline-flex shrink-0 items-center justify-center gap-2 font-medium whitespace-nowrap data-disabled:opacity-40', busy && 'data-disabled:opacity-100', LOOK[look], SIZE[size], className)}>
      <span className={cn('inline-flex items-center gap-2', busy && 'opacity-0')}>{children}</span>
      {busy && <CircleNotchIcon weight="bold" className="absolute size-5 animate-spin" aria-hidden />}
    </Base>
  )
}
export function IconButton({ label, className, children, ...p }: Omit<ComponentProps<typeof Base>, 'className'> & { label: string; className?: string }) {
  return <Base {...p} aria-label={label} className={cn('press grid size-11 shrink-0 place-items-center rounded-xl text-ink hover:bg-well data-disabled:opacity-35', className)}>{children}</Base>
}

export const Panel = ({ className, ...p }: ComponentProps<'div'>) => <div {...p} className={cn('overflow-hidden rounded-[1.75rem] bg-surface shadow-card lg:rounded-[2rem]', className)} />
export function Section({ title, aside, children, className }: { title: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn('grid grid-cols-[minmax(0,1fr)] gap-3', className)}>
      <div className="flex min-h-10 items-center justify-between gap-3 px-1"><h2 className="text-xl">{title}</h2>{aside}</div>
      {children}
    </section>
  )
}
export const PageTitle = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="mb-6 flex min-h-12 flex-wrap items-center justify-between gap-3 px-1"><h1 className="text-2xl lg:text-3xl">{title}</h1>{children && <div className="flex flex-wrap items-center gap-2">{children}</div>}</div>
)
export const Avatar = ({ name, className }: { name: string; className?: string }) => <span aria-hidden className={cn('grid size-10 shrink-0 place-items-center rounded-xl bg-well text-sm font-medium', className)}>{name[0]}</span>

const TONE = { bad: 'bg-bad-soft text-bad', ink: 'bg-ink text-canvas', good: 'bg-mint', wait: 'bg-sky', give: 'bg-lilac', quiet: 'bg-well text-ink-2' }
export type Tone = keyof typeof TONE
export const Badge = ({ tone = 'quiet', children, className }: { tone?: Tone; children: ReactNode; className?: string }) =>
  <span className={cn('inline-flex h-7 shrink-0 items-center gap-1.5 rounded-full px-3 text-xs font-medium whitespace-nowrap tabular-nums', TONE[tone], className)}>{children}</span>

export function Problem({ children, className }: { children: ReactNode; className?: string }) {
  if (!children) return null
  return <p role="alert" className={cn('enter flex items-start gap-2 text-sm font-medium text-bad', className)}><WarningCircleIcon weight="fill" className="mt-0.5 size-4 shrink-0" aria-hidden />{children}</p>
}
export const Empty = ({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) => (
  <div className="grid justify-items-center gap-1 px-6 py-10 text-center"><p className="font-medium">{title}</p>{children && <p className="max-w-[36ch] text-sm text-ink-2">{children}</p>}{action && <div className="mt-3">{action}</div>}</div>
)

const wideQuery = matchMedia('(min-width: 1024px)')
export const useWide = () => useSyncExternalStore(f => { wideQuery.addEventListener('change', f); return () => wideQuery.removeEventListener('change', f) }, () => wideQuery.matches)

/** Details of one thing. Slides in from the right on a computer and up from the bottom on a phone. */
export function Sheet({ open, onClose, title, note, children, footer }: { open: boolean; onClose: () => void; title: string; note?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  const popup = useRef<HTMLDivElement>(null), wide = useWide()
  return (
    <Drawer.Root open={open} onOpenChange={o => { if (!o) onClose() }} swipeDirection={wide ? 'right' : 'down'}>
      <Drawer.Portal>
        <Drawer.Backdrop className="fixed inset-0 z-40 bg-ink opacity-[calc(0.35*(1-var(--drawer-swipe-progress)))] transition-opacity duration-350 ease-drawer data-ending-style:opacity-0 data-starting-style:opacity-0 data-swiping:duration-0" />
        <Drawer.Viewport className="fixed inset-0 z-50 flex items-end justify-center lg:items-stretch lg:justify-end lg:p-3">
          <Drawer.Popup ref={popup} initialFocus={popup}
            className="flex max-h-[calc(100dvh-2.5rem)] w-full flex-col rounded-t-[2rem] bg-canvas shadow-float outline-none [transform:translateY(var(--drawer-swipe-movement-y))] transition-transform duration-350 ease-drawer data-ending-style:duration-200 data-ending-style:[transform:translateY(100%)] data-starting-style:[transform:translateY(100%)] data-swiping:select-none data-swiping:duration-0 sm:max-w-lg lg:max-h-none lg:w-[27rem] lg:rounded-[2rem] lg:[transform:translateX(var(--drawer-swipe-movement-x))] lg:data-ending-style:[transform:translateX(105%)] lg:data-starting-style:[transform:translateX(105%)]">
            <div aria-hidden className="mx-auto mt-2.5 h-1 w-9 shrink-0 rounded-full bg-well-2 lg:hidden" />
            <div className="flex shrink-0 items-start gap-3 px-6 pt-4 pb-4 lg:pt-6">
              <div className="min-w-0 flex-1 pt-1"><Drawer.Title className="text-2xl">{title}</Drawer.Title>{note && <Drawer.Description className="mt-1 text-ink-2">{note}</Drawer.Description>}</div>
              <Drawer.Close aria-label="Close" className="press -mr-2 grid size-11 shrink-0 place-items-center rounded-xl bg-well hover:bg-well-2"><XIcon weight="bold" className="size-4.5" /></Drawer.Close>
            </div>
            <Drawer.Content className={cn('min-h-0 flex-1 overflow-y-auto overscroll-contain px-6', footer ? 'pb-4' : 'pb-safe lg:pb-6')}>{children}</Drawer.Content>
            {footer && <div className="grid shrink-0 gap-2 border-t border-line px-6 pt-4 pb-safe lg:pb-6">{footer}</div>}
          </Drawer.Popup>
        </Drawer.Viewport>
      </Drawer.Portal>
    </Drawer.Root>
  )
}

/** Asks before something that can't be taken back. */
export function Confirm({ open, onClose, title, note, yes, no = 'Go back', onYes, busy, error }: { open: boolean; onClose: () => void; title: string; note: string; yes: string; no?: string; onYes: () => void; busy?: boolean; error?: string | null }) {
  return (
    <AlertDialog.Root open={open} onOpenChange={o => { if (!o) onClose() }}>
      <AlertDialog.Portal>
        <AlertDialog.Backdrop className="fixed inset-0 z-60 bg-ink/35 transition-opacity duration-200 ease-out data-ending-style:opacity-0 data-starting-style:opacity-0" />
        <AlertDialog.Popup className="fixed top-1/2 left-1/2 z-60 grid w-[min(23rem,calc(100vw-2rem))] -translate-1/2 gap-5 rounded-[2rem] bg-canvas p-6 shadow-float outline-none transition-[opacity,scale] duration-200 ease-out data-ending-style:scale-97 data-ending-style:opacity-0 data-starting-style:scale-97 data-starting-style:opacity-0">
          <div className="grid gap-1.5"><AlertDialog.Title className="text-xl">{title}</AlertDialog.Title><AlertDialog.Description className="text-ink-2">{note}</AlertDialog.Description></div>
          <Problem>{error}</Problem>
          <div className="grid gap-2"><Button look="dangerSolid" onClick={onYes} busy={busy}>{yes}</Button><AlertDialog.Close render={<Button look="soft">{no}</Button>} /></div>
        </AlertDialog.Popup>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}

export const toasts = Toast.createToastManager()
export const notify = (title: string) => { toasts.add({ title, timeout: 4000 }) }
export function Toasts() {
  return (
    <Toast.Provider toastManager={toasts} limit={1}>
      <Toast.Portal><Toast.Viewport className="fixed inset-x-4 bottom-[calc(6.5rem+env(safe-area-inset-bottom))] z-90 mx-auto max-w-sm lg:bottom-8"><ToastList /></Toast.Viewport></Toast.Portal>
    </Toast.Provider>
  )
}
function ToastList() {
  return Toast.useToastManager().toasts.map(t => (
    <Toast.Root key={t.id} toast={t} swipeDirection={['down', 'left', 'right']}
      className="absolute inset-x-0 bottom-0 rounded-2xl bg-ink text-canvas shadow-float [transform:translate(var(--toast-swipe-movement-x),var(--toast-swipe-movement-y))] transition-[transform,opacity] duration-250 ease-out data-ending-style:opacity-0 data-limited:opacity-0 data-starting-style:opacity-0 data-starting-style:[transform:translateY(12px)]">
      <Toast.Content className="px-5 py-4"><Toast.Title className="text-sm font-medium" /></Toast.Content>
    </Toast.Root>
  ))
}

export const inputClass = 'h-12 w-full rounded-2xl border border-line bg-surface px-4 text-base text-ink placeholder:text-ink-2 focus-visible:border-blue focus-visible:outline-0 focus-visible:ring-3 focus-visible:ring-sky'
export const Field = ({ label, children }: { label: string; children: ReactNode }) => <label className="grid gap-1.5"><span className="text-sm font-medium">{label}</span>{children}</label>
export function Rupees({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) {
  return <Field label={label}><span className="relative"><span aria-hidden className="absolute inset-y-0 left-4 grid place-items-center text-ink-2">₹</span><input className={cn(inputClass, 'pl-9 tabular-nums')} inputMode="numeric" value={value} onChange={e => onChange(e.target.value.replace(/\D/g, '').slice(0, 6))} /></span></Field>
}

/** One choice out of a few, as chips. */
export function Choice({ options, value, onChange, label, className }: { options: { id: string; name: string }[]; value: string; onChange: (v: string) => void; label: string; className?: string }) {
  return (
    <div role="group" aria-label={label} className={cn('no-bar flex gap-1 overflow-x-auto rounded-2xl bg-well p-1', className)}>
      {options.map(o => <button key={o.id} type="button" aria-pressed={o.id === value} onClick={() => onChange(o.id)} className={cn('press h-10 flex-1 rounded-xl px-4 text-sm font-medium whitespace-nowrap text-ink-2 hover:text-ink', o.id === value && 'bg-surface text-ink shadow-card')}>{o.name}</button>)}
    </div>
  )
}
export const Loading = ({ rows = 4 }: { rows?: number }) => (
  <div role="status" aria-label="Loading" className="grid gap-6"><div className="grid gap-3 py-2"><span className="placeholder-bar h-10 w-44" /></div>
    <Panel>{Array.from({ length: rows }, (_, i) => <div key={i} className="flex h-17 items-center gap-3 border-t border-line px-5 first:border-0"><div className="grid flex-1 gap-2"><span className="placeholder-bar h-3.5 w-2/5" /><span className="placeholder-bar h-3 w-3/5" /></div></div>)}</Panel></div>
)

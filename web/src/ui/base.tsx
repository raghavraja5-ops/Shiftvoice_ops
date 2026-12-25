import { AlertDialog } from '@base-ui/react/alert-dialog'
import { Button as Base } from '@base-ui/react/button'
import { Drawer } from '@base-ui/react/drawer'
import { Toast } from '@base-ui/react/toast'
import { CircleNotchIcon, MinusIcon, PlusIcon, WarningCircleIcon, XIcon } from '@phosphor-icons/react'
import { useRef, type ComponentProps, type ReactNode } from 'react'
import { cn } from '@/lib/format'

const LOOK = {
  primary: 'bg-brand text-on-brand hover:bg-brand-press',
  soft: 'bg-fill text-ink hover:bg-fill-strong',
  plain: 'text-ink-2 hover:bg-fill hover:text-ink',
  danger: 'text-bad hover:bg-bad-soft',
  dangerSolid: 'bg-bad-solid text-surface',
}
const SIZE = { sm: 'h-9 rounded-lg px-3 text-sm', md: 'h-11 rounded-xl px-4 text-sm', lg: 'h-13 rounded-2xl px-5 text-base' }

type ButtonProps = Omit<ComponentProps<typeof Base>, 'className'> & { look?: keyof typeof LOOK; size?: keyof typeof SIZE; busy?: boolean; className?: string }
export function Button({ look = 'soft', size = 'md', busy, disabled, className, children, ...p }: ButtonProps) {
  return (
    <Base {...p} disabled={disabled || busy} focusableWhenDisabled={busy} aria-busy={busy || undefined}
      className={cn('press relative inline-flex shrink-0 items-center justify-center gap-2 font-semibold whitespace-nowrap data-disabled:opacity-45', busy && 'data-disabled:opacity-100', LOOK[look], SIZE[size], size === 'sm' && 'after:absolute after:-inset-1', className)}>
      <span className={cn('inline-flex items-center gap-2', busy && 'opacity-0')}>{children}</span>
      {busy && <CircleNotchIcon weight="bold" className="absolute size-5 animate-spin" aria-hidden />}
    </Base>
  )
}

export function IconButton({ label, className, children, ...p }: Omit<ComponentProps<typeof Base>, 'className'> & { label: string; className?: string }) {
  return <Base {...p} aria-label={label} className={cn('press grid size-11 shrink-0 place-items-center rounded-full text-ink-2 hover:bg-fill hover:text-ink data-disabled:opacity-40', className)}>{children}</Base>
}

/** A group of rows on one surface. */
export const Panel = ({ className, ...p }: ComponentProps<'div'>) => <div {...p} className={cn('overflow-hidden rounded-2xl bg-surface shadow-card', className)} />

export function Section({ title, aside, children, className }: { title: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn('grid grid-cols-[minmax(0,1fr)] gap-2.5', className)}>
      <div className="flex min-h-6 items-center justify-between gap-3 px-1"><h2 className="text-sm font-semibold text-ink-2">{title}</h2>{aside}</div>
      {children}
    </section>
  )
}

const TONE = { bad: 'bg-bad-soft text-bad', warn: 'bg-warn-soft text-warn', good: 'bg-brand-soft text-brand-ink', quiet: 'bg-fill text-ink-2' }
export const Badge = ({ tone = 'quiet', children, className }: { tone?: keyof typeof TONE; children: ReactNode; className?: string }) =>
  <span className={cn('inline-flex h-6 shrink-0 items-center gap-1 rounded-full px-2.5 text-xs font-semibold whitespace-nowrap tabular-nums', TONE[tone], className)}>{children}</span>

/** The square mark that Indian menus use for vegetarian and non-vegetarian food. */
export const Veg = ({ veg, className }: { veg: boolean; className?: string }) => (
  <span role="img" aria-label={veg ? 'Vegetarian' : 'Non-vegetarian'} className={cn('grid size-4 shrink-0 place-items-center rounded-[0.25rem] border-[1.5px]', veg ? 'border-[#1a7f3c] dark:border-[#58c47f]' : 'border-[#a8332a] dark:border-[#f0857b]', className)}>
    {veg ? <span className="size-1.5 rounded-full bg-[#1a7f3c] dark:bg-[#58c47f]" />
      : <svg viewBox="0 0 8 8" className="size-2 fill-[#a8332a] dark:fill-[#f0857b]"><path d="M4 1l3.500 6h-7z" /></svg>}
  </span>
)

export function Problem({ children, className }: { children: ReactNode; className?: string }) {
  if (!children) return null
  return <p role="alert" className={cn('enter flex items-start gap-2 text-sm font-medium text-bad', className)}><WarningCircleIcon weight="fill" className="mt-0.5 size-4 shrink-0" aria-hidden />{children}</p>
}

export const Empty = ({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) => (
  <div className="grid justify-items-center gap-1 px-6 py-10 text-center"><p className="font-semibold">{title}</p>{children && <p className="max-w-[34ch] text-sm text-ink-2">{children}</p>}{action && <div className="mt-3">{action}</div>}</div>
)

export function Stepper({ value, min = 0, max = 20, onChange, label, suffix, small }: { value: number; min?: number; max?: number; onChange: (n: number) => void; label: string; suffix?: string; small?: boolean }) {
  const b = cn('press relative grid shrink-0 place-items-center rounded-lg text-ink hover:bg-fill-strong disabled:opacity-35', small ? 'size-9 after:absolute after:-inset-y-1 after:inset-x-0' : 'size-11')
  return (
    <div role="group" aria-label={label} className="inline-flex items-center rounded-xl bg-fill">
      <button type="button" className={b} disabled={value <= min} onClick={() => onChange(value - 1)} aria-label={`Fewer: ${label}`}><MinusIcon weight="bold" className="size-4" /></button>
      <output className={cn('text-center text-sm font-semibold tabular-nums', suffix ? 'min-w-16 px-1' : 'min-w-6')}>{value}{suffix && ` ${suffix}`}</output>
      <button type="button" className={b} disabled={value >= max} onClick={() => onChange(value + 1)} aria-label={`More: ${label}`}><PlusIcon weight="bold" className="size-4" /></button>
    </div>
  )
}

/** Slides up on a phone and can be swiped away. On a wide screen the same panel sits in the middle. */
export function Sheet({ open, onClose, title, note, children, footer }: { open: boolean; onClose: () => void; title: string; note?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  const popup = useRef<HTMLDivElement>(null)
  return (
    <Drawer.Root open={open} onOpenChange={o => { if (!o) onClose() }} swipeDirection="down">
      <Drawer.Portal>
        <Drawer.Backdrop className="fixed inset-0 z-40 bg-black opacity-[calc(0.4*(1-var(--drawer-swipe-progress)))] transition-opacity duration-350 ease-drawer data-ending-style:opacity-0 data-starting-style:opacity-0 data-swiping:duration-0" />
        <Drawer.Viewport className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-6">
          <Drawer.Popup ref={popup} initialFocus={popup}
            className="flex max-h-[calc(100dvh-2.5rem)] w-full flex-col rounded-t-3xl bg-raised shadow-float outline-none [transform:translateY(var(--drawer-swipe-movement-y))] transition-transform duration-350 ease-drawer data-ending-style:duration-200 data-ending-style:[transform:translateY(100%)] data-starting-style:[transform:translateY(100%)] data-swiping:select-none data-swiping:duration-0 sm:max-h-[min(44rem,calc(100dvh-3rem))] sm:w-[28rem] sm:rounded-3xl sm:transition-[transform,opacity] sm:duration-200 sm:data-ending-style:opacity-0 sm:data-ending-style:[transform:translateY(12px)] sm:data-starting-style:opacity-0 sm:data-starting-style:[transform:translateY(12px)]">
            <div aria-hidden className="mx-auto mt-2.5 h-1 w-9 shrink-0 rounded-full bg-fill-strong sm:hidden" />
            <div className="flex shrink-0 items-start gap-3 px-5 pt-3 pb-3 sm:pt-5">
              <div className="min-w-0 flex-1 pt-1.5"><Drawer.Title className="text-xl font-semibold text-balance">{title}</Drawer.Title>{note && <Drawer.Description className="mt-0.5 text-sm text-ink-2">{note}</Drawer.Description>}</div>
              <Drawer.Close aria-label="Close" className="press -mr-1.5 grid size-11 shrink-0 place-items-center rounded-full text-ink-2 hover:bg-fill"><XIcon weight="bold" className="size-5" /></Drawer.Close>
            </div>
            <Drawer.Content className={cn('min-h-0 flex-1 overflow-y-auto overscroll-contain px-5', footer ? 'pb-4' : 'pb-safe sm:pb-5')}>{children}</Drawer.Content>
            {footer && <div className="grid shrink-0 gap-2 border-t border-line px-5 pt-3 pb-safe sm:pb-5">{footer}</div>}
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
        <AlertDialog.Backdrop className="fixed inset-0 z-60 bg-black/40 transition-opacity duration-200 ease-out data-ending-style:opacity-0 data-starting-style:opacity-0" />
        <AlertDialog.Popup className="fixed top-1/2 left-1/2 z-60 grid w-[min(22rem,calc(100vw-2rem))] -translate-1/2 gap-4 rounded-3xl bg-raised p-5 shadow-float outline-none transition-[opacity,scale] duration-200 ease-out data-ending-style:scale-97 data-ending-style:opacity-0 data-starting-style:scale-97 data-starting-style:opacity-0">
          <div className="grid gap-1"><AlertDialog.Title className="text-lg font-semibold">{title}</AlertDialog.Title><AlertDialog.Description className="text-sm text-ink-2">{note}</AlertDialog.Description></div>
          <Problem>{error}</Problem>
          <div className="grid gap-2"><Button look="dangerSolid" onClick={onYes} busy={busy}>{yes}</Button><AlertDialog.Close render={<Button look="soft">{no}</Button>} /></div>
        </AlertDialog.Popup>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}

export const toasts = Toast.createToastManager()
export const notify = (title: string, action?: { label: string; run: () => void }) => {
  const id: string = toasts.add({ title, timeout: action ? 8000 : 4000, actionProps: action && { children: action.label, onClick: () => { toasts.close(id); action.run() } } })
}
export function Toasts() {
  return (
    <Toast.Provider toastManager={toasts} limit={1}>
      <Toast.Portal><Toast.Viewport className="fixed inset-x-4 bottom-[calc(5.5rem+env(safe-area-inset-bottom))] z-70 mx-auto max-w-sm lg:bottom-8"><ToastList /></Toast.Viewport></Toast.Portal>
    </Toast.Provider>
  )
}
function ToastList() {
  return Toast.useToastManager().toasts.map(t => (
    <Toast.Root key={t.id} toast={t} swipeDirection={['down', 'left', 'right']}
      className="absolute inset-x-0 bottom-0 rounded-2xl bg-ink text-canvas shadow-float [transform:translate(var(--toast-swipe-movement-x),var(--toast-swipe-movement-y))] transition-[transform,opacity] duration-250 ease-out data-ending-style:opacity-0 data-limited:opacity-0 data-starting-style:opacity-0 data-starting-style:[transform:translateY(12px)]">
      <Toast.Content className="flex min-h-13 items-center gap-3 py-1.5 pr-1.5 pl-4"><Toast.Title className="flex-1 text-sm font-medium" /><Toast.Action className="press h-10 rounded-xl px-3 text-sm font-semibold text-canvas underline underline-offset-4 empty:hidden" /></Toast.Content>
    </Toast.Root>
  ))
}

export const inputClass = 'h-12 w-full rounded-xl bg-fill px-3.5 text-base text-ink placeholder:text-ink-3 focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-brand-ink'
export function Choice({ options, value, onChange, label, columns }: { options: { id: string; name: string }[]; value: string; onChange: (v: string) => void; label: string; columns?: boolean }) {
  return (
    <div role="group" aria-label={label} className={cn('no-bar gap-1 rounded-xl bg-fill p-1', columns ? 'grid grid-cols-2' : 'flex overflow-x-auto')}>
      {options.map(o => <button key={o.id} type="button" aria-pressed={o.id === value} onClick={() => onChange(o.id)}
        className={cn('press h-10 flex-1 rounded-lg px-2 text-sm font-semibold whitespace-nowrap text-ink-2', o.id === value && 'bg-raised text-ink shadow-card')}>{o.name}</button>)}
    </div>
  )
}
export const Loading = ({ rows = 4 }: { rows?: number }) => (
  <div role="status" aria-label="Loading" className="grid gap-6"><div className="grid gap-3 py-2"><span className="placeholder-bar h-4 w-28" /><span className="placeholder-bar h-10 w-44" /></div>
    <Panel>{Array.from({ length: rows }, (_, i) => <div key={i} className="flex h-17 items-center gap-3 border-t border-line px-4 first:border-0"><div className="grid flex-1 gap-2"><span className="placeholder-bar h-3.5 w-2/5" /><span className="placeholder-bar h-3 w-3/5" /></div><span className="placeholder-bar h-8 w-16" /></div>)}</Panel></div>
)

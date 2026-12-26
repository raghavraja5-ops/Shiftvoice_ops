export type Role = 'staff' | 'manager' | 'owner'
export type Lang = 'en-IN' | 'hi-IN' | 'ta-IN' | 'te-IN' | 'kn-IN'
export type ShiftState = 'planned' | 'confirmed' | 'in' | 'done' | 'absent' | 'off' | 'open' | 'short'

export interface Shift { id: string; day: string; label: string; start: number; end: number; time: string; station: string; name: string; person: string | null; state: ShiftState; outlet: string; was?: string; back?: boolean }
export interface Line { who: 'bot' | 'them'; text: string; lang?: string; en?: string }
export interface Call { id: string; kind: 'cover' | 'check' | 'late' | 'talk' | 'tell' | 'count' | 'brief'; state: 'ringing' | 'live' | 'done' | 'missed' | 'declined'; at: number; person: string; outcome: 'yes' | 'no' | 'later' | 'stopped' | null; said: string | null; title: string | null; time: string | null; cover: string | null; by?: string; about?: string | null; seconds: number | null; log?: Line[]; shift?: Shift }
export interface Deal { kind: 'extra' | 'day_off'; rupees: number; day: string | null; label?: string }
export interface Asked { id: string; name: string; state: 'waiting' | 'ringing' | 'talking' | 'yes' | 'no' | 'no_answer' | 'later' | 'skipped'; tries?: number; firm?: boolean; why?: string; said?: string; extra?: number; cost?: number }
export interface Cover { id: string; state: 'calling' | 'manager' | 'covered'; cap: number; at: number; done_at: number | null; by?: string; deal: Deal | null; shift: Shift; people: Asked[]; asleep: boolean; call: Call | null }
export interface Entry { id: string; kind: 'extra' | 'day_off' | 'advance'; amount: number; day: string; note: string; state: 'agreed' | 'pending' | 'refused'; call: string | null }
export interface Hisaab { month: string; monthly: number; worked: number; absent: number; unpaid: number; base: number; extra: number; advance: number; total: number; entries: Entry[] }
export interface Person { id: string; name: string; role: Role; role_name: string; title: string; outlet: string | null; outlet_name: string; lang: string; skills: string[]; can: boolean; joined: boolean; sign_in: string | null }
export interface Pay extends Hisaab { id: string; name: string; outlet_name: string; role: Role }
export interface Stats { outlet: string; covered: number; empty: number; extra: number; days: number; calls: number; minutes: number | null }
export interface Limits { max_extra: number; min_rest: number; no_off: number[]; max_covers: number; paid_leaves: number; check_at: number; auto: boolean; quiet: boolean }
export interface Hours { start: number; end: number; need: number; time: string }
export interface Day { total: number; covered: number; confirmed: number }

/** One person a workflow called, and how that call ended. */
export interface Reached { id: string; name: string; call: string; state: 'yes' | Call['state'] | 'queued'; said: string | null; text: string }
export interface Flow { id: string; name: string; to: string; about: string; at: number; time: string; on: boolean; run: boolean; last: { outlet: string | null; at: number; people: Reached[] }[] }

interface Base { rev: number; now: number; today: string; tomorrow: string; restaurant: string; owner: string | null; me: { id: string; name: string; role: Role; role_name: string; lang: Lang; outlet: string | null; sign_in?: string; pin: boolean; sample: boolean }; can: string[]; langs: Record<Lang, string>; ring: Call | null }
export interface CrewState extends Base { briefs: { id: string; kind: 'job' | 'first'; title: string; lines: string[]; by: string | null; at: number; seen: boolean; ends: number[] | null; secs: number }[]; shifts: Shift[]; missed: { id: string; shift: Shift }[]; hisaab: Hisaab; news: { id: string; text: string; by: string | null; at: number; seen: boolean }[]; notes: { id: string; text: string; at: number; reply: string | null; replied_by: string | null }[] }
export interface LeadState extends Base {
  outlet: string; outlets: { id: string; name: string }[]; week: string[]; stations: Record<string, { name: string; title: string }>; hours: Record<string, Record<string, Hours>>; shifts: Shift[]; days: Record<string, Day>; people: Person[]; covers: Cover[]
  asks: { id: string; person: string; text: string; means: string; at: number }[]
  unreached: (Shift & { name_of: string })[]
  advances: { id: string; person: string; amount: number; at: number }[]; notes: { id: string; person: string; text: string; at: number }[]; calls: Call[]; pay: Pay[]
  month: { id: string; name: string; approved: Record<string, { by: string; at: number; total: number }> }; stats: Stats[]; kitchen: { outlet: string; out: string[]; low: string[]; claim: number; supplier: string }[]; limits: Limits; matrix: { id: string; what: string; roles: Role[] }[]; roles: Record<Role, string>; may_add: Role[]
  flows: { regular: Flow[]; tells: { id: string; text: string; en: string | null; by: string | null; at: number; outlet: string | null; people: Reached[] }[]; check: { at: number; time: string }; auto: boolean; size: Record<string, number> }
  log: { id: number; at: number; who: string; what: string; ok: boolean }[]
}
export interface Dish { id: string; name: string; unit: string; left: number; low_at: number; status: 'out' | 'low' | 'ok'; by: string | null; at: number | null; expected: number | null; gap: number; order: { to: string; supplier: string; lang: string; text: string } | null }
export interface Delivery { supplier: string; what: string; ordered: number; received: number; damaged: number; missing: number; claim: number; open: boolean; messages: { lang: string; text: string }[] }
export interface Board { outlet: string; name: string; items: Dish[]; delivery: Delivery }
export interface Handover { id: string; by: string; at: number; said: string; sample: boolean; lines: string[] }
export interface BriefText { title: string; lines: string[]; check?: string[] | true }
export interface Brief { id: string; kind: 'job' | 'first'; name: string; outlet: string; outlet_name: string; station: string | null; who: string; by: string | null; at: number; sent: number | null; text: Record<Lang, BriefText>; clips: Partial<Record<Lang, number[]>>; secs: number; old: string | null; people: { id: string; name: string; lang: string; how: 'heard' | 'read' | null }[]; sizes: { team: number; new: number } }
export interface Slip { supplier: string; added: { name: string; unit: string; came: number; now: number }[]; skipped: string[] }
export type State = CrewState | LeadState
export interface DemoPerson { key: string; name: string; role: Role; role_name: string; title: string; outlet: string; lang: string; token: string }
export type Place = 'erode' | 'dhaba'
export interface Demo { place: Place; name: string; star: string; people: DemoPerson[] }

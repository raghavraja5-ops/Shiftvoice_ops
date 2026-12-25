export type Role = 'cook' | 'counter' | 'waiter' | 'manager' | 'owner'
export type Lang = 'en-IN' | 'hi-IN' | 'ta-IN' | 'kn-IN'

export interface Dish { id: string; name: string; course: string; veg: boolean; sell: boolean; deliver: boolean; left: number | null; since: number | null; why: string | null; price?: number }
export interface Stop {
  id: string; item: string; name: string; mode: 'off' | 'low'; left: number | null; at: number; until: number | null; nudged: boolean; by?: string; outlet: string; counted: boolean; equipment: boolean
  dishes: string[]; undo_until: number | null; told: { to: string; done: number | null; since?: number }[]
}
export interface Swap { id: string; name: string; diff?: number }
export interface OrderCard {
  kind: 'order'; id: string; outlet: string; code: string; guest: string; channel: string; at: number; state: 'new' | 'cancelled' | 'cooking' | 'served'; level: number
  lines: { name: string; n: number; bad: boolean }[]; open: boolean; since: number | null; resolved: string | null; by?: string; self: boolean; can: boolean
  total?: number; bad?: string; swaps?: Swap[]; keep?: boolean
}
export interface TaskCard { kind: 'task'; id: string; outlet: string; app: string; want: boolean; dishes: string[]; at: number; late: boolean; remind: number }
export interface DraftCard { kind: 'draft'; id: string; outlet: string; supplier: string; total: number; state: 'open' | 'approved' | 'dropped'; by?: string; at: number; lines: { name: string; qty: string; cost: number }[]; text: string; over: boolean; limit: number }
export interface CheckCard { kind: 'check'; id: string; outlet: string; name: string; by?: string; at: number }
export type Todo = OrderCard | TaskCard | DraftCard | CheckCard

export interface Money { kept: number; kept_n: number; lost: number; lost_n: number; risk: number; risk_n: number }
export interface RanOut extends Money { item: string; at: number; back: number | null; dishes: string[]; asked: number; asked_for: { name: string; n: number }[] }
export interface Tonight extends Money { outlet: string; name: string; asked: number; ran_out: RanOut[]; finished_now: string[]; off_seconds: number | null; bookings: { n: number; p: number } }

export type ChatCard =
  | { kind: 'ask'; options: { id: string | number; label: string }[]; open: boolean }
  | { kind: 'rule'; id: string; text: string; state: 'open' | 'on' | 'off' | string }
export interface Message { id: number; me: boolean; text: string; at: number; card: ChatCard | null }
export interface Member { id: string; name: string; role: Role; role_name: string; outlet: string; can: boolean }
export interface Booking { id: string; name: string; phone: string; party: number; table: string | null; when: string | null; call: boolean; note: string | null }

export interface State {
  rev: number; now: number; restaurant: string; me: { id: string; name: string; role: Role; role_name: string; lang: Lang; outlet: string | null }
  outlet: string; outlets: { id: string; name: string }[]; can: string[]; langs: Record<Lang, string>; courses: string[]
  todo: Todo[]; stops: Stop[]; menu: Record<string, Dish[]>; chat: Message[]
  orders?: OrderCard[]; public?: string; bookings?: Booking[]; tonight?: Tonight[]; slip?: string; sent?: DraftCard[]
  team?: Member[]; matrix?: { what: string; roles: Role[] }[]; roles?: Record<Role, string>; may_add?: Role[]
  log?: { id: number; at: number; who: string; what: string; ok: boolean; outlet: string | null }[]
  rules?: { low_off: number; remind_min: number; alert_min: number; spend_limit: number }; swaps?: { dish: string; to: string }[]
}

export interface DemoPerson { key: string; name: string; role: Role; role_name: string; outlet: string; token: string }
export interface Demo { people: DemoPerson[]; public: string; order: string }

export interface PublicMenu { restaurant: string; outlet: string; outlets: { id: string; name: string }[]; courses: string[]; items: (Dish & { price: number })[] }
export interface Tracked {
  restaurant: string; outlet: string; outlet_name: string; r: string; code: string; guest: string; table: boolean; at: number; state: 'new' | 'cancelled'
  lines: { id: string; name: string; veg: boolean; n: number; price: number; bad: boolean }[]; total: number; was: number | null; open: boolean; resolved: string | null; mine: boolean; resolved_at: number | null
  bad?: { id: string; name: string; n: number; price: number; veg: boolean }; swaps?: { id: string; name: string; veg: boolean; price: number; diff: number }[]; keep?: boolean
}

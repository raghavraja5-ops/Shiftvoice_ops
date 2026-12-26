import { BASE } from './base'
export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message) }
  get offline() { return this.status === 0 }
}

/** One request to the server. Returns null when nothing changed since the last look. */
export async function api<T>(path: string, body?: object | FormData, opts: { token?: string | null; wait?: number } = {}): Promise<T | null> {
  const form = body instanceof FormData
  let r: Response
  try {
    r = await fetch(BASE + 'api/' + path, {
      method: body ? 'POST' : 'GET',
      headers: { ...(opts.token ? { Authorization: `Bearer ${opts.token}` } : {}), ...(body && !form ? { 'Content-Type': 'application/json' } : {}) },
      body: body ? (form ? body : JSON.stringify(body)) : undefined,
      signal: AbortSignal.timeout(opts.wait ?? 45000),
    })
  } catch { throw new ApiError('No connection. Nothing was sent.', 0) }
  if (r.status === 204) return null
  const d = await r.json().catch(() => null)
  if (!r.ok || !d) throw new ApiError(d?.error || 'The server is not answering. Try again.', r.status)
  return d as T
}

/** A recording. The server makes it if it isn't there yet, so this can take a few seconds. */
export async function recording(path: string, body: object, token: string): Promise<Blob> {
  let r: Response
  try {
    r = await fetch(BASE + 'api/' + path, { method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: AbortSignal.timeout(60000) })
  } catch { throw new ApiError('No connection. Nothing was sent.', 0) }
  if (!r.ok) throw new ApiError((await r.json().catch(() => null))?.error || 'The server is not answering. Try again.', r.status)
  return r.blob()
}

export const message = (e: unknown) => e instanceof Error ? e.message : 'That did not work. Try again.'

export const saved = {
  get<T>(k: string): T | null { try { return JSON.parse(localStorage.getItem(k) ?? 'null') } catch { return null } },
  set(k: string, v: unknown) { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)) } catch { /* private mode */ } },
}

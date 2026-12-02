/**
 * The only way the app talks to the backend.
 * - Auth lives in httpOnly cookies: this code never sees or stores a token.
 * - Every state-changing request carries the CSRF token header.
 * - An expired access token is refreshed once, transparently.
 */
export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

const CSRF_COOKIE = 'mc_csrf'
const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

function readCookie(name: string): string | null {
  const entry = document.cookie.split('; ').find((c) => c.startsWith(`${name}=`))
  return entry ? decodeURIComponent(entry.slice(name.length + 1)) : null
}

function csrfHeader(): Record<string, string> {
  const token = readCookie(CSRF_COOKIE)
  return token ? { 'X-CSRF-Token': token } : {}
}

// Several requests can expire at once; share a single refresh between them
// (the backend treats a reused refresh token as theft and ends the session).
let refreshing: Promise<boolean> | null = null

export function refreshSession(): Promise<boolean> {
  // No CSRF cookie means there was never a session here: nothing to refresh
  if (!readCookie(CSRF_COOKIE)) return Promise.resolve(false)
  refreshing ??= fetch('/api/auth/refresh', {
    method: 'POST',
    credentials: 'same-origin',
    headers: csrfHeader(),
  })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

async function errorMessage(res: Response): Promise<string> {
  if (res.status === 429) return 'Too many attempts. Please wait a minute and try again.'
  try {
    const body = await res.json()
    if (typeof body.detail === 'string') return body.detail
    if (Array.isArray(body.detail)) {
      return body.detail
        .map((d: { msg?: string }) => d.msg?.replace(/^Value error, /, ''))
        .filter(Boolean)
        .join('. ')
    }
  } catch {
    /* not JSON */
  }
  return `Request failed (${res.status})`
}

type Options = { method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'; body?: unknown }

export async function api<T>(path: string, opts: Options = {}, allowRefresh = true): Promise<T> {
  if (!path.startsWith('/api/')) throw new Error('api() only calls the MotionCam API')

  const method = opts.method ?? 'GET'
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  if (UNSAFE_METHODS.has(method)) Object.assign(headers, csrfHeader())

  const res = await fetch(path, {
    method,
    headers,
    credentials: 'same-origin',
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  })

  const isAuthCall = path.startsWith('/api/auth/login') || path.startsWith('/api/auth/refresh')
  if (res.status === 401 && allowRefresh && !isAuthCall && (await refreshSession())) {
    return api<T>(path, opts, false)
  }

  if (!res.ok) throw new ApiError(res.status, await errorMessage(res))
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

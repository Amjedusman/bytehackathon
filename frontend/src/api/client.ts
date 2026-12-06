import type { AuthResponse } from '../types/auth'

const REFRESH_KEY = 'meditrace_refresh_token'

let accessToken: string | null = null
let refreshToken: string | null = localStorage.getItem(REFRESH_KEY)
let refreshPromise: Promise<string | null> | null = null

export function getAccessToken() {
  return accessToken
}

export function getRefreshToken() {
  return refreshToken
}

export function setTokens(access: string, refresh: string) {
  accessToken = access
  refreshToken = refresh
  localStorage.setItem(REFRESH_KEY, refresh)
}

export function clearTokens() {
  accessToken = null
  refreshToken = null
  localStorage.removeItem(REFRESH_KEY)
}

type ApiErrorBody = { detail?: string | { msg?: string }[] | string }

export class ApiError extends Error {
  status: number
  body: unknown

  constructor(status: number, message: string, body: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

function extractMessage(body: unknown, fallback: string): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as ApiErrorBody).detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      const msgs = detail.map((d) => (typeof d === 'string' ? d : d?.msg || '')).filter(Boolean)
      if (msgs.length) return msgs.join(', ')
    }
  }
  return fallback
}

async function parseResponse(res: Response) {
  const text = await res.text()
  if (!text) return null
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}

async function doRefresh(): Promise<string | null> {
  if (!refreshToken) return null
  // Avoid parallel refresh storms.
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const res = await fetch('/api/auth/refresh', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refreshToken }),
        })
        const body = (await parseResponse(res)) as AuthResponse | ApiErrorBody | null
        if (!res.ok || !body || !('access_token' in body)) {
          clearTokens()
          return null
        }
        setTokens(body.access_token, body.refresh_token)
        return body.access_token
      } catch {
        clearTokens()
        return null
      } finally {
        refreshPromise = null
      }
    })()
  }
  return refreshPromise
}

export type RequestOptions = {
  method?: string
  body?: unknown
  auth?: boolean
  retry?: boolean
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, auth = true, retry = true } = options
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (auth && accessToken) headers['Authorization'] = `Bearer ${accessToken}`

  const res = await fetch(path, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  if (res.status === 401 && auth && retry && refreshToken) {
    const newAccess = await doRefresh()
    if (newAccess) {
      return apiRequest<T>(path, { ...options, retry: false })
    }
  }

  const data = await parseResponse(res)
  if (!res.ok) {
    throw new ApiError(res.status, extractMessage(data, `Request failed (${res.status})`), data)
  }
  return data as T
}

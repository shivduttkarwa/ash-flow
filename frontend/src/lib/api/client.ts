/**
 * The single place the browser talks to the API.
 *
 * Session tokens live in HttpOnly cookies, so every request is sent with credentials and
 * every unsafe request carries the CSRF token from the readable `csrftoken` cookie. A 401
 * on a staff endpoint triggers one silent refresh before the caller is told the session
 * has ended.
 */

import type { ApiErrorBody } from '@/types/api'

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'
).replace(/\/$/, '')

const API_ROOT = `${API_BASE_URL}/api/v1`

const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly fields: ApiErrorBody['fields']
  readonly requestId?: string

  constructor(status: number, body: ApiErrorBody) {
    super(body.message || 'Something went wrong.')
    this.name = 'ApiError'
    this.status = status
    this.code = body.code
    this.fields = body.fields ?? {}
    this.requestId = body.request_id
  }

  /** Flat `field -> first message` map, ready to feed into react-hook-form. */
  fieldErrors(): Record<string, string> {
    const flat: Record<string, string> = {}
    for (const [key, value] of Object.entries(this.fields)) {
      if (Array.isArray(value)) {
        if (value.length > 0) flat[key] = String(value[0])
      } else if (value && typeof value === 'object') {
        const nested = Object.values(value)[0]
        if (Array.isArray(nested) && nested.length > 0) flat[key] = String(nested[0])
      }
    }
    return flat
  }

  get isAuthError(): boolean {
    return this.status === 401
  }

  get isPermissionError(): boolean {
    return this.status === 403
  }

  get isConflict(): boolean {
    return this.status === 409
  }

  get isNotFound(): boolean {
    return this.status === 404
  }
}

export class NetworkError extends Error {
  constructor(message = 'Unable to reach the server. Check your connection and try again.') {
    super(message)
    this.name = 'NetworkError'
  }
}

function readCookie(name: string): string | null {
  if (typeof document === 'undefined') return null
  const match = document.cookie.match(new RegExp(`(^|;\\s*)${name}=([^;]*)`))
  return match ? decodeURIComponent(match[2]) : null
}

let csrfPrimed = false

/** Ensures a CSRF cookie exists before the first unsafe request of a session. */
async function primeCsrf(): Promise<void> {
  if (csrfPrimed || readCookie('csrftoken')) {
    csrfPrimed = true
    return
  }
  try {
    await fetch(`${API_ROOT}/auth/csrf/`, { credentials: 'include' })
  } catch {
    // A missing CSRF cookie surfaces as a clear 403 on the actual request instead.
  }
  csrfPrimed = true
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  query?: Record<string, string | number | boolean | undefined | null | string[]>
  signal?: AbortSignal
  /** Set for the patient portal so a 401 does not attempt a staff token refresh. */
  scope?: 'staff' | 'portal' | 'public'
  organizationId?: string | null
}

function buildUrl(path: string, query?: RequestOptions['query']): string {
  const url = new URL(`${API_ROOT}${path}`)
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null || value === '') continue
      if (Array.isArray(value)) {
        value.filter(Boolean).forEach((entry) => url.searchParams.append(key, String(entry)))
      } else {
        url.searchParams.set(key, String(value))
      }
    }
  }
  return url.toString()
}

let refreshInFlight: Promise<boolean> | null = null

async function refreshSession(): Promise<boolean> {
  if (!refreshInFlight) {
    refreshInFlight = fetch(`${API_ROOT}/auth/refresh/`, {
      method: 'POST',
      credentials: 'include',
      headers: csrfHeaders(),
    })
      .then((response) => response.ok)
      .catch(() => false)
      .finally(() => {
        refreshInFlight = null
      })
  }
  return refreshInFlight
}

function csrfHeaders(): Record<string, string> {
  const token = readCookie('csrftoken')
  return token ? { 'X-CSRFToken': token } : {}
}

async function parseError(response: Response): Promise<ApiError> {
  let body: ApiErrorBody = {
    code: 'ERROR',
    message: 'Something went wrong. Please try again.',
    fields: {},
  }
  try {
    const payload = await response.json()
    if (payload?.error) body = payload.error
    else if (payload?.detail) body = { code: 'ERROR', message: payload.detail, fields: {} }
  } catch {
    // Non-JSON error (proxy timeout, gateway page) keeps the generic message.
  }
  return new ApiError(response.status, body)
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, query, signal, scope = 'staff', organizationId } = options

  if (UNSAFE_METHODS.has(method)) await primeCsrf()

  const headers: Record<string, string> = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (UNSAFE_METHODS.has(method)) Object.assign(headers, csrfHeaders())
  if (organizationId) headers['X-Organization'] = organizationId

  const send = async (): Promise<Response> => {
    try {
      return await fetch(buildUrl(path, query), {
        method,
        headers,
        credentials: 'include',
        signal,
        body: body === undefined ? undefined : JSON.stringify(body),
      })
    } catch (error) {
      if ((error as Error)?.name === 'AbortError') throw error
      throw new NetworkError()
    }
  }

  let response = await send()

  if (response.status === 401 && scope === 'staff' && !path.startsWith('/auth/')) {
    const refreshed = await refreshSession()
    if (refreshed) {
      Object.assign(headers, csrfHeaders())
      response = await send()
    }
  }

  if (response.status === 204) return undefined as T
  if (!response.ok) throw await parseError(response)

  const contentType = response.headers.get('content-type') ?? ''
  if (!contentType.includes('application/json')) return (await response.text()) as unknown as T
  return (await response.json()) as T
}

/** Uploads bytes straight to object storage using a backend-issued signed URL. */
export async function uploadToStorage(
  url: string,
  method: string,
  headers: Record<string, string>,
  file: File,
): Promise<void> {
  let response: Response
  try {
    response = await fetch(url, { method, headers, body: file })
  } catch {
    throw new NetworkError('Unable to upload the file. Check your connection and try again.')
  }
  if (!response.ok) {
    throw new Error('The file could not be uploaded. Please try again.')
  }
}

export function downloadUrl(path: string): string {
  return `${API_ROOT}${path}`
}

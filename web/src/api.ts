const TOKEN_KEY = 'kt-token'

export class ApiError extends Error {
  status: number
  constructor(message: string, status = 0) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function getToken(): string {
  try {
    return localStorage.getItem(TOKEN_KEY) || ''
  } catch {
    return ''
  }
}

export function setToken(token: string) {
  try {
    localStorage.setItem(TOKEN_KEY, token)
  } catch {
    /* ignore */
  }
}

export function clearToken() {
  try {
    localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* ignore */
  }
}

interface ApiOptions {
  method?: string
  body?: unknown
  timeout?: number
  token?: string
}

export async function api<T>(path: string, opt: ApiOptions = {}): Promise<T> {
  const headers: Record<string, string> = {}
  const token = opt.token ?? getToken()
  if (token) headers['X-Token'] = token
  if (opt.body !== undefined) headers['Content-Type'] = 'application/json'

  const ctl = new AbortController()
  const timer = window.setTimeout(() => ctl.abort(), opt.timeout ?? 20000)
  let res: Response
  try {
    res = await fetch(path, {
      method: opt.method || 'GET',
      headers,
      body: opt.body === undefined ? undefined : JSON.stringify(opt.body),
      signal: ctl.signal,
    })
  } catch (err) {
    window.clearTimeout(timer)
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError('请求超时，请重试', 0)
    }
    throw new ApiError('无法连接服务，请确认后端已启动', 0)
  }
  window.clearTimeout(timer)

  const text = await res.text()
  let data: Record<string, unknown> = {}
  try {
    data = text ? (JSON.parse(text) as Record<string, unknown>) : {}
  } catch {
    data = {}
  }
  if (!res.ok) {
    if (res.status === 401) {
      clearToken()
      window.dispatchEvent(new Event('kt:logout'))
    }
    const detail = typeof data.detail === 'string' ? data.detail : ''
    throw new ApiError(detail || `请求失败 HTTP ${res.status}`, res.status)
  }
  return data as T
}

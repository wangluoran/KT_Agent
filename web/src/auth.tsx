import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { api, clearToken, getToken, setToken } from './api'
import type { Me } from './types'

interface AuthValue {
  token: string
  me: Me | null
  booting: boolean
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

interface LoginResponse {
  ok: boolean
  token?: string
  username?: string
  role?: string
  name?: string
  msg?: string
}

interface MeResponse {
  ok: boolean
  user?: { username: string; role: string; name?: string }
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setTokenState] = useState<string>(() => getToken())
  const [me, setMe] = useState<Me | null>(() => {
    try {
      const raw = localStorage.getItem('kt-me')
      return raw ? (JSON.parse(raw) as Me) : null
    } catch {
      return null
    }
  })
  const [booting, setBooting] = useState(true)

  const logout = useCallback(() => {
    if (getToken()) {
      void api('/api/auth/logout', { method: 'POST' }).catch(() => undefined)
    }
    clearToken()
    setTokenState('')
    setMe(null)
    try {
      localStorage.removeItem('kt-me')
    } catch {
      /* ignore */
    }
  }, [])

  useEffect(() => {
    const handler = () => {
      setTokenState('')
      setMe(null)
    }
    window.addEventListener('kt:logout', handler)
    return () => window.removeEventListener('kt:logout', handler)
  }, [])

  useEffect(() => {
    const current = getToken()
    if (!current) {
      setBooting(false)
      return
    }
    let alive = true
    api<MeResponse>('/api/auth/me')
      .then((r) => {
        if (!alive) return
        if (!r.ok || !r.user) {
          logout()
          return
        }
        const next = {
          username: r.user.username,
          role: r.user.role,
          name: r.user.name || r.user.username,
        }
        setMe(next)
        try {
          localStorage.setItem('kt-me', JSON.stringify(next))
        } catch {
          /* ignore */
        }
      })
      .catch(() => {
        if (alive) {
          clearToken()
          setTokenState('')
          setMe(null)
        }
      })
      .finally(() => {
        if (alive) setBooting(false)
      })
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const login = useCallback(async (username: string, password: string) => {
    const r = await api<LoginResponse>('/api/auth/login', {
      method: 'POST',
      body: { username, password },
    })
    if (!r.ok) {
      throw new Error(r.msg || '登录失败。新用户请返回首页，使用手机号、姓名和密码注册。')
    }
    if (!r.token) throw new Error('登录返回缺少 token')
    setToken(r.token)
    setTokenState(r.token)
    const next = {
      username: r.username || username,
      role: r.role || 'student',
      name: r.name || r.username || username,
    }
    setMe(next)
    try {
      localStorage.setItem('kt-me', JSON.stringify(next))
    } catch {
      /* ignore */
    }
  }, [])

  const value = useMemo(
    () => ({ token, me, booting, login, logout }),
    [token, me, booting, login, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const v = useContext(AuthContext)
  if (!v) throw new Error('useAuth must be used inside AuthProvider')
  return v
}

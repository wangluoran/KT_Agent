import { useState, type FormEvent } from 'react'
import { useAuth } from '../auth'

export default function Login() {
  const { login } = useAuth()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!username.trim() || !password) {
      setMsg('请输入用户名和密码')
      return
    }
    setBusy(true)
    setMsg('正在登录…')
    try {
      await login(username.trim(), password)
    } catch (err) {
      setMsg(err instanceof Error ? err.message : '登录失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login">
      <form className="login-card" onSubmit={submit}>
        <div className="brand" style={{ padding: 0, marginBottom: 22 }}>
          <div className="mark">物</div>
          <div>
            <div className="name">我的学习</div>
            <div className="sub">KT · Physics</div>
          </div>
        </div>
        <h1>继续你的物理课</h1>
        <p className="muted small" style={{ marginBottom: 18 }}>
          新账号请使用手机号短信验证码完成注册和登录。
        </p>
        <label className="field">
          <span>用户名</span>
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            placeholder="例如 student_demo"
          />
        </label>
        <label className="field">
          <span>密码</span>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            placeholder="至少 6 位"
          />
        </label>
        <button className="btn primary" style={{ width: '100%', marginTop: 6 }} disabled={busy}>
          {busy ? '登录中…' : '登录'}
        </button>
        <div className="faint tiny" style={{ marginTop: 12, minHeight: 18 }} aria-live="polite">
          {msg}
        </div>
        <div className="divider" />
        <p className="faint tiny" style={{ margin: 0 }}>
          新用户请先从
          <a href="/" style={{ marginLeft: 4 }}>首页注册</a>
          ，再用手机号和密码登录。
        </p>
      </form>
    </div>
  )
}

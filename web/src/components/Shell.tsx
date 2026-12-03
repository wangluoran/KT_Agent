import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import type { RecentLesson } from '../types'

export default function Shell({ children }: { children: ReactNode }) {
  const { me, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [recent, setRecent] = useState<RecentLesson[]>([])
  const [loaded, setLoaded] = useState(false)

  const lessonId = location.pathname.startsWith('/lesson/')
    ? decodeURIComponent(location.pathname.split('/')[2] || '')
    : ''

  const loadRecent = useCallback(async () => {
    try {
      const r = await api<{ lessons: RecentLesson[] }>('/api/learning/lessons')
      setRecent(r.lessons || [])
    } catch {
      setRecent((prev) => prev)
    } finally {
      setLoaded(true)
    }
  }, [])

  useEffect(() => {
    void loadRecent()
  }, [loadRecent, location.pathname])

  useEffect(() => {
    const handler = () => void loadRecent()
    window.addEventListener('kt:lesson-updated', handler)
    return () => window.removeEventListener('kt:lesson-updated', handler)
  }, [loadRecent])

  const crumb = location.pathname.startsWith('/lesson/')
    ? '我的学习 / 课程讲解'
    : '我的学习'

  return (
    <div className="app">
      <aside className="rail">
        <div className="brand">
          <div className="mark">物</div>
          <div>
            <div className="name">物理学习空间</div>
            <div className="sub">KT · PHYSICS</div>
          </div>
        </div>
        <nav>
          <a className="rlink" href="/lab.html"><IconBook /><span className="lbl">物理实验台</span></a>
          <NavLink to="/mine" className={({ isActive }) => 'rlink' + (isActive ? ' active' : '')}>
            <IconBook />
            <span className="lbl">我的学习</span>
          </NavLink>
          <a className="rlink classroom-link" href="/classroom.html">
            <IconClassroom />
            <span className="lbl">{me?.role === 'teacher' ? '教师工作台' : '班级任务'}</span>
          </a>
          <div className="grp">最近学习</div>
          {recent.length === 0 && loaded ? (
            <div className="rail-empty">还没有学过课。进入任意一节后，这里会记下学习记录。</div>
          ) : (
            recent.map((l) => (
              <Link
                key={l.id}
                to={'/lesson/' + encodeURIComponent(l.id)}
                className={'rlink' + (l.id === lessonId ? ' active' : '')}
                title={l.title}
              >
                <IconPage />
                <span className="lbl">{l.title}</span>
                {l.level ? <span className="badge">L{l.level}</span> : null}
              </Link>
            ))
          )}
        </nav>
        <div className="foot">
          <div className="me">
            <div className="avatar">{(me?.name || me?.username || '学').slice(0, 1)}</div>
            <div>
              <div className="nm">{me?.name || me?.username || '学生'}</div>
              <div className="rl">{me?.role === 'teacher' ? '教师' : '学生'}</div>
            </div>
          </div>
          <div className="foot-actions">
            <a className="btn ghost sm" href="/">
              经典版
            </a>
            <button className="btn ghost sm" onClick={logout}>
              退出
            </button>
          </div>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="crumb">{crumb}</div>
          <div className="sp" />
          <select
            className="mobile-picker"
            aria-label="最近学习"
            value={lessonId}
            onChange={(e) => {
              if (e.target.value) navigate('/lesson/' + encodeURIComponent(e.target.value))
              else navigate('/mine')
            }}
          >
            <option value="">我的学习</option>
            {recent.map((l) => (
              <option key={l.id} value={l.id}>
                {l.title}
              </option>
            ))}
          </select>
          <Link className="btn sm mobile-only" to="/mine">
            我的学习
          </Link>
          <a className="btn sm mobile-only classroom-mobile-link" href="/classroom.html">
            {me?.role === 'teacher' ? '教师工作台' : '班级任务'}
          </a>
        </header>
        <div className="content">{children}</div>
      </div>
    </div>
  )
}

function IconBook() {
  return (
    <svg className="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M4 5h7v14H4zM13 5h7v14h-7z" />
    </svg>
  )
}

function IconPage() {
  return (
    <svg className="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M4 5h16v14H4z" />
      <path d="M4 9h16" />
    </svg>
  )
}

function IconClassroom() {
  return (
    <svg className="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M3 5h18v12H3zM7 21h10M12 17v4" />
      <path d="M7 9h4v4H7zM14 9h3M14 12h3" />
    </svg>
  )
}

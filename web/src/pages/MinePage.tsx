import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import type { KtSummary, MistakeItem, RecentLesson, ReviewItem } from '../types'

interface RecentResponse { lessons: RecentLesson[] }
interface ReviewResponse { due: ReviewItem[] }
interface MistakeResponse { items: MistakeItem[] }
interface ClassEntry { id: string; name: string }
interface TaskEntry {
  id: string; title: string; instructions: string; kind: string; due_at?: number | null
  submissions: Array<{ status: string; answer?: string; feedback?: string; score?: number | null }>
}
interface DocumentEntry { id: string; name: string; kind: string; chunks: number }
interface ClassDashboard {
  class: { id: string; name: string }
  learning: { answered: number; accuracy: number | null } | null
  tasks: TaskEntry[]
  documents: DocumentEntry[]
}

function when(ts: number): string {
  if (!ts) return ''
  const diff = Date.now() / 1000 - ts
  if (diff < 3600) return '刚刚'
  if (diff < 86400) return Math.max(1, Math.floor(diff / 3600)) + ' 小时前'
  if (diff < 86400 * 2) return '昨天'
  return Math.floor(diff / 86400) + ' 天前'
}

function dateLabel() {
  return new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' }).format(new Date())
}

export default function MinePage() {
  const { me } = useAuth()
  const [kt, setKt] = useState<KtSummary | null>(null)
  const [recent, setRecent] = useState<RecentLesson[]>([])
  const [due, setDue] = useState<ReviewItem[]>([])
  const [mistakes, setMistakes] = useState<MistakeItem[]>([])
  const [classes, setClasses] = useState<ClassDashboard[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [joinCode, setJoinCode] = useState('')
  const [joining, setJoining] = useState(false)
  const [joinMessage, setJoinMessage] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [summary, lessons, reviews, wrong, classResult] = await Promise.all([
        api<KtSummary>('/api/kt/summary'),
        api<RecentResponse>('/api/learning/lessons').catch(() => ({ lessons: [] })),
        api<ReviewResponse>('/api/learning/reviews').catch(() => ({ due: [] })),
        api<MistakeResponse>('/api/learning/mistakes').catch(() => ({ items: [] })),
        api<{ classes: ClassEntry[] }>('/api/classroom/classes').catch(() => ({ classes: [] })),
      ])
      setKt(summary)
      setRecent(lessons.lessons || [])
      setDue(reviews.due || [])
      setMistakes(wrong.items || [])
      const dashboards = await Promise.all((classResult.classes || []).map((c) =>
        api<ClassDashboard>('/api/classroom/classes/' + encodeURIComponent(c.id)).catch(() => null),
      ))
      setClasses(dashboards.filter((c): c is ClassDashboard => c !== null))
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load() }, [load])

  const tried = (kt?.concepts || []).filter((c) => c.attempts > 0)
  const sorted = [...tried].sort((a, b) => (b.predicted_mastery || 0) - (a.predicted_mastery || 0))
  const allTasks = useMemo(() => classes.flatMap((c) => c.tasks.map((task) => ({ ...task, className: c.class.name })))
    .sort((a, b) => (a.due_at || Number.MAX_SAFE_INTEGER) - (b.due_at || Number.MAX_SAFE_INTEGER)), [classes])
  const pendingTasks = allTasks.filter((t) => !['submitted', 'reviewed'].includes(t.submissions[0]?.status || ''))
  const nextLesson = recent[0]
  const nextLessonProgress = nextLesson ? Math.min(100, Math.round(((nextLesson.page_index + 1) / Math.max(1, nextLesson.pages || 1)) * 100)) : 0

  async function joinClass(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!joinCode.trim()) return
    setJoining(true); setJoinMessage('')
    try {
      const result = await api<{ ok?: boolean; msg?: string }>('/api/classes/join', {
        method: 'POST', body: { cid: joinCode.trim() },
      })
      if (result.ok === false) throw new Error(result.msg || '加入班级失败')
      setJoinCode(''); setJoinMessage('已加入班级，任务和资料已载入'); await load()
    } catch (err) {
      setJoinMessage(err instanceof Error ? err.message : '加入班级失败')
    } finally { setJoining(false) }
  }

  return (
    <div className="student-home">
      <div className="student-welcome">
        <div><div className="student-date">{dateLabel()}</div><h1>你好，{me?.name || '同学'} <span>✦</span></h1>
          <p>一点点弄懂，就是很大的进步。</p></div>
        <button className="student-refresh" onClick={() => void load()} aria-label="刷新学习数据">↻</button>
      </div>

      {error ? <div className="fb bad student-error">加载失败：{error}</div> : null}

      <section className="student-hero-card">
        <div className="student-hero-content">
          <span className="student-kicker">YOUR NEXT STEP · 下一步</span>
          <h2>{nextLesson ? '接着上次的进度学' : '今天，想弄懂哪道物理题？'}</h2>
          <p>{nextLesson ? `${nextLesson.title} · ${nextLesson.module || nextLesson.concept || '物理学习'}` : '从一节课开始，系统会帮你记下进度和需要回顾的内容。'}</p>
          {nextLesson ? <div className="student-progress"><span style={{ width: `${nextLessonProgress}%` }} /></div> : null}
          {nextLesson ? <Link className="student-primary" to={'/lesson/' + encodeURIComponent(nextLesson.id)}>继续学习 <span>→</span></Link>
            : <a className="student-primary" href="/">去学习首页 <span>→</span></a>}
        </div>
        <div className="student-hero-illustration" aria-hidden="true"><div className="atom atom-a"/><div className="atom atom-b"/><div className="atom atom-core">物</div><i className="orbit orbit-a"/><i className="orbit orbit-b"/></div>
        <div className="student-hero-glow" />
      </section>

      <section className="student-stats" aria-label="个人学习概况">
        <StatCard icon="✦" label="累计 XP" value={loading ? '—' : String(kt?.xp ?? 0)} note={`连续学习 ${kt?.streak ?? 0} 天`} tint="peach" />
        <StatCard icon="◷" label="待回顾" value={loading ? '—' : String(due.length)} note={due.length ? '花几分钟巩固一下' : '目前没有到期复习'} tint="mint" />
        <StatCard icon="⌁" label="学习知识点" value={loading ? '—' : String(tried.length)} note={`共 ${kt?.total ?? 70} 个知识点`} tint="lilac" />
        <StatCard icon="▤" label="班级任务" value={loading ? '—' : String(pendingTasks.length)} note={pendingTasks.length ? '有新任务等你完成' : '任务都跟上了'} tint="blue" />
      </section>

      <div className="student-main-grid">
        <section className="student-panel student-tasks">
          <div className="student-section-head"><div><span className="student-kicker">FROM YOUR CLASS</span><h2>班级任务</h2><p>老师布置的学习内容都在这里</p></div><a href="/classroom.html" className="student-text-link">进入班级空间 →</a></div>
          {loading ? <StudentSkeleton /> : allTasks.length ? <div className="student-task-list">
            {allTasks.slice(0, 5).map((task) => {
              const submission = task.submissions[0]
              const state = submission?.status === 'reviewed' ? '已批阅' : submission?.status === 'submitted' ? '待老师批阅' : submission?.status === 'draft' ? '继续完成' : '待完成'
              const complete = ['reviewed', 'submitted'].includes(submission?.status || '')
              return <a href="/classroom.html" className={`student-task-row ${complete ? 'is-done' : ''}`} key={task.id}>
                <span className={`student-task-icon ${complete ? 'done' : ''}`}>{complete ? '✓' : task.kind === 'exam' ? '▤' : '✎'}</span>
                <span className="student-task-copy"><strong>{task.title}</strong><small>{task.className} · {task.due_at ? `截止 ${new Date(task.due_at * 1000).toLocaleDateString('zh-CN')}` : '自主安排时间'}</small></span>
                <span className={`student-task-state ${complete ? 'complete' : ''}`}>{state}</span>
              </a>
            })}
          </div> : <div className="student-empty"><div className="student-empty-icon">✧</div><strong>{classes.length ? '暂时没有新任务' : '加入班级，接收老师的学习任务'}</strong><p>{classes.length ? '老师发布的练习和课程会出现在这里。' : '输入老师分享的班级编号，加入你的班级空间。'}</p>
            {!classes.length ? <form className="join-class-form" onSubmit={joinClass}><input value={joinCode} onChange={(e) => setJoinCode(e.target.value)} placeholder="输入班级编号" aria-label="班级编号"/><button disabled={joining}>{joining ? '加入中…' : '加入班级'}</button></form> : null}
            {joinMessage ? <small className="join-feedback">{joinMessage}</small> : null}
          </div>}
          {allTasks.length > 5 ? <a href="/classroom.html" className="student-list-more">查看全部 {allTasks.length} 项任务 →</a> : null}
        </section>

        <section className="student-panel student-recent">
          <div className="student-section-head"><div><span className="student-kicker">PICK UP WHERE YOU LEFT</span><h2>继续学习</h2><p>回到最近打开的课程</p></div><a href="/" className="student-round-link" aria-label="浏览课程">↗</a></div>
          {loading ? <StudentSkeleton /> : recent.length ? <div className="student-lesson-list">{recent.slice(0, 4).map((l, i) => {
            const pct = Math.min(100, Math.round(((l.page_index + 1) / Math.max(1, l.pages || 1)) * 100))
            return <Link className="student-lesson-row" to={'/lesson/' + encodeURIComponent(l.id)} key={l.id}>
              <span className={`lesson-number lesson-number-${i+1}`}>{String(i + 1).padStart(2, '0')}</span><span className="student-lesson-copy"><strong>{l.title}</strong><small>{l.module || l.concept || '物理课程'} · {when(l.updated)}</small><span className="student-progress mini"><span style={{ width: `${pct}%` }} /></span></span><span className="student-lesson-arrow">→</span>
            </Link>
          })}</div> : <div className="student-empty compact"><strong>你的课程进度会记在这里</strong><p>打开一节课开始学习，下次可以接着上次继续。</p><a className="student-outline" href="/">浏览物理课程 →</a></div>}
        </section>
      </div>

      <div className="student-lower-grid">
        <section className="student-panel">
          <div className="student-section-head"><div><span className="student-kicker">CLASS LIBRARY</span><h2>班级共享资料</h2><p>老师分享的教材、试卷和参考资料</p></div><a href="/classroom.html" className="student-text-link">打开资料库 →</a></div>
          {classes.some((c) => c.documents.length) ? <div className="student-doc-list">{classes.flatMap((c) => c.documents.map((d) => ({ ...d, className: c.class.name }))).slice(0, 4).map((doc) => <a href="/classroom.html" className="student-doc-row" key={doc.id}><span className="student-doc-icon">{doc.kind === 'exam' ? '▤' : '▧'}</span><span><strong>{doc.name}</strong><small>{doc.className} · {doc.chunks} 个知识片段</small></span><span>→</span></a>)}</div> : <div className="student-empty compact"><strong>加入班级后查看共享资料</strong><p>教材解析和试卷会由老师整理后发布。</p><a href="/classroom.html" className="student-outline">前往班级空间 →</a></div>}
        </section>
        <section className="student-panel student-review-panel">
          <div className="student-section-head"><div><span className="student-kicker">A LITTLE REVIEW</span><h2>轻松回顾</h2><p>把学过的内容再想起来一次</p></div><span className="review-count">{due.length} 项</span></div>
          {loading ? <StudentSkeleton /> : due.length ? due.slice(0, 4).map((d, i) => <div className="student-review-row" key={d.problem_id || i}><span className="review-spark">✦</span><span><strong>{d.title || d.text || '到期复习'}</strong><small>{d.overdue_days ? `已到期 ${d.overdue_days} 天` : '今天安排一次回顾'}</small></span></div>) : <div className="review-clear"><span>✓</span><strong>今天没有待复习内容</strong><small>完成新课程后，系统会帮你安排合适的回顾时间。</small></div>}
        </section>
      </div>

      <div className="student-lower-grid student-progress-grid">
        <section className="student-panel"><div className="student-section-head"><div><span className="student-kicker">YOUR KNOWLEDGE</span><h2>知识掌握地图</h2><p>只显示有练习证据的知识点 · 模型估计，不是考试结论</p></div><a href="/" className="student-text-link">继续闯关 →</a></div>
          {loading ? <StudentSkeleton /> : sorted.length ? sorted.slice(0, 6).map((c) => { const pct = Math.round((c.predicted_mastery || 0) * 100); return <div className="student-mastery-row" key={c.concept}><span><strong>{c.concept}</strong><small>{c.module || '物理'} · 练习 {c.attempts} 题</small></span><span className="mastery-track"><i style={{ width: `${pct}%` }}/></span><b>{pct}%</b></div> }) : <div className="student-empty compact"><strong>知识地图正等你点亮</strong><p>完成几道练习后，这里会逐渐显示有证据的知识点。</p></div>}
        </section>
        <section className="student-panel"><div className="student-section-head"><div><span className="student-kicker">LEARN FROM MISTAKES</span><h2>错题回看</h2><p>错误是下一次理解的起点</p></div><span className="review-count">{mistakes.length} 题</span></div>
          {loading ? <StudentSkeleton /> : mistakes.length ? mistakes.slice(0, 4).map((m) => <details className="student-mistake" key={m.problem_id}><summary><span>{m.text}</span><small>错 {m.wrong} 次　⌄</small></summary><div className="student-mistake-body">{m.concepts?.length ? <small>{m.concepts.join(' · ')}</small> : null}{m.options?.length ? <ol>{m.options.map((o, i) => <li key={i}>{o}</li>)}</ol> : null}<p>参考答案：{m.answer || '—'}</p></div></details>) : <div className="review-clear"><span>✧</span><strong>目前没有收集到错题</strong><small>练习时遇到不确定的题目，可以先试着写下思路。</small></div>}
        </section>
      </div>
      <p className="student-disclaimer">学习数据只描述已记录的练习。知识掌握度是模型估计，不能替代老师的判断或考试成绩。</p>
    </div>
  )
}

function StatCard({ icon, label, value, note, tint }: { icon: string; label: string; value: string; note: string; tint: string }) {
  return <article className="student-stat-card"><span className={`student-stat-icon ${tint}`}>{icon}</span><div className="student-stat-copy"><small>{label}</small><strong>{value}</strong><span>{note}</span></div></article>
}

function StudentSkeleton() {
  return <div className="student-skeleton"><i/><i/><i/></div>
}

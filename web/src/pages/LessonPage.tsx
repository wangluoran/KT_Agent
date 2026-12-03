import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import BlockView, { type BlockCtx } from '../components/Block'
import HelpPanel from '../components/HelpPanel'
import type { AnswerRecord, Lesson, Progress, QuestionBlock as QBlock } from '../types'
import type { AnswerResult } from '../components/QuestionBlock'

interface LessonResponse {
  ok: boolean
  lesson: Lesson
}

interface ProgressResponse {
  ok: boolean
  progress: Progress
}

interface AnswerResponse {
  ok: boolean
  correct?: boolean
  explain?: string
  answer?: string
  msg?: string
  progress?: { answers: Record<string, AnswerRecord> }
}

const EMPTY: Progress = { answers: {}, notes: {} }

function clampPage(i: number, total: number) {
  return Math.max(0, Math.min(total - 1, i))
}

export default function LessonPage() {
  const { id = '' } = useParams()
  const [lesson, setLesson] = useState<Lesson | null>(null)
  const [progress, setProgress] = useState<Progress>(EMPTY)
  const [page, setPage] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [saveState, setSaveState] = useState('')
  const [helpRef, setHelpRef] = useState<string | null>(null)
  const [helpOpen, setHelpOpen] = useState(false)

  const progressRef = useRef<Progress>(EMPTY)
  const pageRef = useRef(0)
  const saveTimer = useRef<number | undefined>(undefined)
  const scrollRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError('')
    setHelpRef(null)
    Promise.all([
      api<LessonResponse>('/api/curriculum/lessons/' + encodeURIComponent(id)),
      api<ProgressResponse>('/api/learning/lesson/' + encodeURIComponent(id) + '/progress').catch(
        () => ({ ok: false, progress: EMPTY }),
      ),
    ])
      .then(([l, p]) => {
        if (!alive) return
        setLesson(l.lesson)
        const pr = { ...EMPTY, ...(p.progress || {}) }
        pr.answers = pr.answers || {}
        pr.notes = pr.notes || {}
        progressRef.current = pr
        setProgress(pr)
        const idx = clampPage(pr.page_index || 0, l.lesson.pages.length || 1)
        pageRef.current = idx
        setPage(idx)
        document.title = l.lesson.title + ' · 我的学习'
      })
      .catch((err) => {
        if (!alive) return
        setError(err instanceof Error ? err.message : '课节加载失败')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [id])

  useEffect(() => {
    return () => {
      if (saveTimer.current) window.clearTimeout(saveTimer.current)
    }
  }, [])

  useEffect(() => {
    if (helpRef) setHelpOpen(true)
  }, [helpRef])

  const save = useCallback(
    (idx: number, notes: Record<string, unknown>) => {
      setSaveState('保存中…')
      if (saveTimer.current) window.clearTimeout(saveTimer.current)
      saveTimer.current = window.setTimeout(async () => {
        try {
          await api('/api/learning/lesson/' + encodeURIComponent(id) + '/progress', {
            method: 'POST',
            body: { page_index: idx, notes },
          })
          setSaveState('已保存')
          window.dispatchEvent(new Event('kt:lesson-updated'))
        } catch {
          setSaveState('未保存（可重试）')
        }
      }, 400)
    },
    [id],
  )

  const setNote = useCallback(
    (key: string, value: unknown) => {
      const nextNotes = { ...progressRef.current.notes, [key]: value }
      const nextProgress = { ...progressRef.current, notes: nextNotes }
      progressRef.current = nextProgress
      setProgress(nextProgress)
      save(pageRef.current, nextNotes)
    },
    [save],
  )

  const goPage = useCallback(
    (i: number) => {
      if (!lesson) return
      const next = clampPage(i, lesson.pages.length)
      pageRef.current = next
      setPage(next)
      setHelpRef(null)
      save(next, progressRef.current.notes)
      scrollRef.current?.scrollTo({ top: 0 })
    },
    [lesson, save],
  )

  const submitAnswer = useCallback(
    async (block: QBlock, choice: string): Promise<AnswerResult> => {
      const current = lesson?.pages[pageRef.current]
      const r = await api<AnswerResponse>(
        '/api/learning/lesson/' + encodeURIComponent(id) + '/answer',
        { method: 'POST', body: { page_id: current?.id || '', question_id: block.id, answer: choice } },
      )
      if (r.ok && r.progress?.answers) {
        const nextProgress = { ...progressRef.current, answers: r.progress.answers }
        progressRef.current = nextProgress
        setProgress(nextProgress)
      }
      return r
    },
    [id, lesson],
  )

  if (loading) {
    return (
      <div className="lesson-loading">
        <div className="sk" style={{ width: '38%', height: 24 }} />
        <div className="sk" style={{ width: '92%' }} />
        <div className="sk" style={{ width: '86%' }} />
        <div className="sk" style={{ width: '70%' }} />
      </div>
    )
  }

  if (error || !lesson) {
    return (
      <div className="page">
        <div className="fb bad">课节加载失败：{error || '未找到课节'}</div>
        <p style={{ marginTop: 14 }}>
          <Link className="btn sm" to="/mine">
            返回我的学习
          </Link>
        </p>
      </div>
    )
  }

  const current = lesson.pages[page]
  const total = lesson.pages.length
  const ctx: BlockCtx = {
    lessonId: lesson.id,
    pageId: current?.id || '',
    idx: 0,
    answers: progress.answers || {},
    notes: progress.notes || {},
    setNote,
    submitAnswer,
    helpRef,
    setHelpRef,
  }

  return (
    <div className="classroom">
      <aside className="lesson-nav">
        <div className="nav-lesson">
          <div className="nav-title">{lesson.title}</div>
          <div className="faint tiny">
            {[lesson.module, lesson.level ? 'L' + lesson.level : ''].filter(Boolean).join(' · ')}
          </div>
        </div>
        <div className="hd">本节内容</div>
        {lesson.pages.map((p, i) => (
          <button
            key={p.id || i}
            className={
              'lnav' + (i === page ? ' active' : '') + (i < page ? ' done' : '')
            }
            onClick={() => goPage(i)}
          >
            <span className="num">{i + 1}</span>
            <span>{p.title || `第 ${i + 1} 页`}</span>
          </button>
        ))}
      </aside>

      <div className="lesson-body">
        <div className="lesson-scroll" ref={scrollRef}>
          <div className="paper">
            <div className="paper-overline">
              {lesson.concept || lesson.module || '初中物理'}
            </div>
            <h2>{current?.title}</h2>
            {(current?.blocks || []).map((b, i) => (
              <BlockView
                key={`${current.id}-${i}`}
                block={b}
                ctx={{ ...ctx, idx: i }}
              />
            ))}
          </div>
        </div>
        <div className="taskbar">
          <button className="btn sm" onClick={() => goPage(page - 1)} disabled={page <= 0}>
            ← 上一页
          </button>
          <select
            className="page-picker"
            aria-label="选择页面"
            value={page}
            onChange={(e) => goPage(Number(e.target.value))}
          >
            {lesson.pages.map((p, i) => (
              <option key={p.id || i} value={i}>
                第 {i + 1} 页 · {p.title}
              </option>
            ))}
          </select>
          <span className="pos">
            第 {page + 1} / {total} 页
          </span>
          <span className="faint tiny save-state" aria-live="polite">
            {saveState}
          </span>
          <button className="btn sm help-toggle" onClick={() => setHelpOpen((v) => !v)}>
            帮助
          </button>
          <button
            className="btn sm"
            onClick={() => {
              if (page < total - 1) goPage(page + 1)
              else {
                save(page, progressRef.current.notes)
                setSaveState('已读到最后一页')
              }
            }}
          >
            {page >= total - 1 ? '完成本页' : '下一页 →'}
          </button>
        </div>
      </div>

      <div className={'help-slot' + (helpOpen ? ' open' : '')}>
        <HelpPanel lessonId={lesson.id} helpRef={helpRef} onClose={() => setHelpOpen(false)} />
      </div>
    </div>
  )
}

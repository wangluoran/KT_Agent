import { useEffect, useState } from 'react'
import { api } from '../api'
import { FORCES, OBJ_LABEL } from './SceneActivity'

interface Props {
  lessonId: string
  helpRef: string | null
  onClose: () => void
}

interface HelpResponse {
  guidance?: string
  source?: string
}

export default function HelpPanel({ lessonId, helpRef, onClose }: Props) {
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [res, setRes] = useState<{ text: string; local?: boolean; bad?: boolean } | null>(null)

  useEffect(() => {
    setRes(null)
  }, [helpRef])

  const force = helpRef ? FORCES[helpRef] : null

  async function ask() {
    const text = q.trim()
    if (!text) return
    setBusy(true)
    setRes(null)
    try {
      const r = await api<HelpResponse>('/api/tutor/help', {
        method: 'POST',
        timeout: 25000,
        body: { question: text, lesson_id: lessonId },
      })
      setRes({
        text: r.guidance || '暂时没有更多说明。',
        local: r.source === 'local',
      })
    } catch {
      setRes({ text: '暂时无法回答，可继续学习。', bad: true })
    } finally {
      setBusy(false)
    }
  }

  return (
    <aside className="help">
      <div className="hh">
        <span>帮我理解</span>
        <button className="btn ghost sm" onClick={onClose}>
          收起
        </button>
      </div>
      <div className="hb">
        {force ? (
          <>
            <div className="pill brand" style={{ marginBottom: 10 }}>
              已引用：{force.label}
            </div>
            <p className="small" style={{ margin: '0 0 8px' }}>
              {force.label}：{force.from} → {OBJ_LABEL[force.on]}，方向
              {force.dir === 'up' ? '竖直向上' : '竖直向下'}。
            </p>
            <p className="small muted" style={{ margin: '0 0 12px' }}>
              判断它是否属于你的研究对象：看受力物体是谁。
            </p>
          </>
        ) : (
          <p className="muted small" style={{ margin: '0 0 12px' }}>
            点击图中的力箭头或示意图元素，这里会显示与它相关的说明。也可以直接问一个问题。
          </p>
        )}

        <div className="divider" />
        <div className="faint tiny" style={{ marginBottom: 6 }}>
          继续问
        </div>
        <textarea
          rows={3}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              void ask()
            }
          }}
          placeholder={force ? '针对这个力继续问…' : '例如：为什么支持力作用在书上？'}
        />
        <button className="btn sm" style={{ marginTop: 8 }} onClick={() => void ask()} disabled={busy}>
          {busy ? '正在想…' : '提问'}
        </button>
        {res ? (
          <div
            className={'fb ' + (res.bad ? 'bad' : res.local ? 'warn' : 'ok')}
            style={{ whiteSpace: 'pre-wrap' }}
          >
            {res.text}
          </div>
        ) : null}
      </div>
    </aside>
  )
}

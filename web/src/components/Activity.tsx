import { useState } from 'react'
import type { ActivityBlock } from '../types'
import ForceFigure, { fcol } from './ForceFigure'

export interface ActState {
  sel: string[]
  checked: boolean
  ok: boolean
  extra: number
  missing: number
}

function normalize(v: unknown): ActState {
  const o = (v && typeof v === 'object' ? v : {}) as Partial<ActState>
  return {
    sel: Array.isArray(o.sel) ? o.sel.slice() : [],
    checked: Boolean(o.checked),
    ok: Boolean(o.ok),
    extra: Number(o.extra) || 0,
    missing: Number(o.missing) || 0,
  }
}

interface Props {
  block: ActivityBlock
  note?: unknown
  onChange: (v: ActState) => void
}

export default function Activity({ block, note, onChange }: Props) {
  const [st, setSt] = useState<ActState>(() => normalize(note))
  const forces = block.forces || []
  const correctIds = forces.filter((f) => f.correct).map((f) => f.id)
  const shown = st.checked ? correctIds : st.sel

  function commit(next: ActState) {
    setSt(next)
    onChange(next)
  }

  function toggle(id: string) {
    if (st.checked) return
    const sel = st.sel.indexOf(id) >= 0 ? st.sel.filter((x) => x !== id) : [...st.sel, id]
    commit({ ...st, sel })
  }

  function check() {
    if (!st.sel.length) return
    const extra = st.sel.filter((k) => correctIds.indexOf(k) < 0)
    const missing = correctIds.filter((k) => st.sel.indexOf(k) < 0)
    commit({
      ...st,
      checked: true,
      ok: !extra.length && !missing.length,
      extra: extra.length,
      missing: missing.length,
    })
  }

  function reset() {
    commit({ sel: [], checked: false, ok: false, extra: 0, missing: 0 })
  }

  return (
    <div className="activity">
      {block.title ? <div className="act-title">{block.title}</div> : null}
      <div className="canvas">
        <ForceFigure
          object={block.object}
          surface={block.surface}
          objectState={block.object_state}
          forces={forces}
          activeIds={shown}
        />
      </div>
      <div className="faint tiny" style={{ margin: '10px 0 6px' }}>
        点一下，把作用在「{block.object || '物体'}」上的力选进来：
      </div>
      <div className="palette">
        {forces.map((f) => {
          const on = st.checked ? Boolean(f.correct) : st.sel.indexOf(f.id) >= 0
          return (
            <button
              key={f.id}
              className={'fbtn' + (on ? ' on' : '')}
              onClick={() => toggle(f.id)}
              disabled={st.checked}
            >
              <b>
                <span className="dot" style={{ background: fcol(f.color) }} />
                {f.label}
              </b>
              <span>{f.from || ''}</span>
            </button>
          )
        })}
      </div>
      <div className="row wrap" style={{ marginTop: 11 }}>
        <button className="btn primary sm" onClick={check} disabled={st.checked}>
          检查受力图
        </button>
        <button className="btn sm" onClick={reset}>
          重置
        </button>
      </div>
      {st.checked ? (
        <div className={'fb ' + (st.ok ? 'ok' : 'bad')}>
          {st.ok
            ? '✓ 正确：这些力确实都作用在它上面。'
            : '✗ ' +
              (block.hint || `再检查一下：多选了 ${st.extra} 个、漏选了 ${st.missing} 个。`)}
        </div>
      ) : null}
    </div>
  )
}

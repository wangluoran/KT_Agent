import type { KeyboardEvent } from 'react'
import { fcol } from './ForceFigure'

type Obj = 'book' | 'desk'

interface SceneState {
  object: Obj | null
  forces: string[]
  ok?: boolean
}

export const FORCES: Record<string, { label: string; from: string; on: Obj; color: string; dir: 'up' | 'down' }> = {
  G_book: { label: '书的重力', from: '地球', on: 'book', color: 'g', dir: 'down' },
  N_book: { label: '桌面对书的支持力', from: '桌面', on: 'book', color: 'n', dir: 'up' },
  P_desk: { label: '书对桌面的压力', from: '书', on: 'desk', color: 'p', dir: 'down' },
  G_desk: { label: '桌面的重力', from: '地球', on: 'desk', color: 'gd', dir: 'down' },
  N_ground: { label: '地面对桌面的支持力', from: '地面', on: 'desk', color: 'ng', dir: 'up' },
}

const EXPECT: Record<Obj, string[]> = {
  book: ['G_book', 'N_book'],
  desk: ['P_desk', 'G_desk', 'N_ground'],
}

export const OBJ_LABEL: Record<Obj, string> = { book: '书', desk: '桌面' }

interface Props {
  state: SceneState
  onChange: (s: SceneState) => void
  onHelp: (id: string) => void
  helpRef: string | null
}

export default function SceneActivity({ state, onChange, onHelp, helpRef }: Props) {
  const object = state.object
  const forces = state.forces || []

  function selectObject(o: Obj) {
    onChange({ object: o, forces: [], ok: undefined })
  }

  function toggleForce(id: string) {
    if (!object) return
    const next = forces.indexOf(id) >= 0 ? forces.filter((x) => x !== id) : [...forces, id]
    onChange({ ...state, forces: next })
  }

  function check() {
    if (!object) return
    const expect = EXPECT[object]
    const extra = forces.filter((k) => expect.indexOf(k) < 0)
    const missing = expect.filter((k) => forces.indexOf(k) < 0)
    onChange({ ...state, ok: extra.length === 0 && missing.length === 0 })
  }

  function feedback(): string {
    if (!object) return '先选择研究对象'
    const expect = EXPECT[object]
    const extra = forces.filter((k) => expect.indexOf(k) < 0)
    const missing = expect.filter((k) => forces.indexOf(k) < 0)
    if (extra.length) {
      const f = FORCES[extra[0]]
      return `「${f.label}」的受力物体是${OBJ_LABEL[f.on]}，不是${OBJ_LABEL[object]}。`
    }
    if (missing.length) {
      return object === 'desk' && missing.indexOf('G_desk') >= 0
        ? '桌面受力图还不完整：桌面有质量，也受重力。'
        : `还缺一个作用在${OBJ_LABEL[object]}上的力。`
    }
    return '正确：这些力都作用在你的研究对象上。'
  }

  function arrow(id: string, x1: number, y1: number, x2: number, y2: number) {
    const f = FORCES[id]
    const c = fcol(f.color)
    const on = helpRef === id
    const act = () => onHelp(id)
    return (
      <g
        key={id}
        role="button"
        tabIndex={0}
        style={{ cursor: 'pointer' }}
        onClick={act}
        onKeyDown={(e: KeyboardEvent) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            act()
          }
        }}
      >
        <line
          x1={x1}
          y1={y1}
          x2={x2}
          y2={y2}
          stroke={c}
          strokeWidth={on ? 5 : 3}
          strokeLinecap="round"
        />
        <polygon
          points={head(x1, y1, x2, y2)}
          fill={c}
        />
        <text x={x2 + 11} y={y2 + 4} fontSize="12.5" fontWeight="600" fill={c}>
          {f.label}
        </text>
      </g>
    )
  }

  const has = (k: string) => forces.indexOf(k) >= 0

  return (
    <div className="activity">
      <div className="canvas">
        <svg viewBox="0 0 720 400" role="img" aria-label="受力图活动" className="force-svg">
          <rect x="60" y="326" width="600" height="8" rx="3" fill="#e9e7e1" />
          <text x="70" y="352" fontSize="11.5" fill="#8a8d93">
            地面
          </text>
          <rect x="120" y="296" width="480" height="16" rx="3" fill="#fff" stroke="#d3d0c7" strokeWidth="1.5" />
          <g data-obj="desk" style={{ cursor: 'pointer' }} onClick={() => selectObject('desk')}>
            <rect x="120" y="296" width="480" height="16" fill="transparent" />
            <text
              x="130"
              y="290"
              fontSize="12.5"
              fontWeight="600"
              fill={object === 'desk' ? '#0f4a43' : '#55585e'}
            >
              桌面
            </text>
            {object === 'desk' ? (
              <rect x="120" y="296" width="480" height="16" fill="none" stroke="#175d55" strokeWidth="2.5" />
            ) : null}
          </g>
          <g data-obj="book" style={{ cursor: 'pointer' }} onClick={() => selectObject('book')}>
            <rect
              x="285"
              y="254"
              width="150"
              height="42"
              rx="4"
              fill={object === 'book' ? '#e6f0ed' : '#fff'}
              stroke={object === 'book' ? '#175d55' : '#d3d0c7'}
              strokeWidth={object === 'book' ? 2.5 : 1.5}
            />
            <text
              x="360"
              y="280"
              textAnchor="middle"
              fontSize="13"
              fontWeight="600"
              fill={object === 'book' ? '#0f4a43' : '#55585e'}
            >
              书
            </text>
          </g>
          {has('G_book') ? arrow('G_book', 360, 296, 360, 354) : null}
          {has('N_book') ? arrow('N_book', 360, 254, 360, 196) : null}
          {has('P_desk') ? arrow('P_desk', 470, 312, 470, 370) : null}
          {has('G_desk') ? arrow('G_desk', 200, 312, 200, 370) : null}
          {has('N_ground') ? arrow('N_ground', 150, 326, 150, 268) : null}
          <text x="22" y="26" fontSize="12" fill="#8a8d93">
            选择研究对象，把作用在它上面的力加进来。点击箭头查看说明。
          </text>
        </svg>
      </div>

      <div className="row wrap" style={{ marginTop: 11 }}>
        <span className="faint tiny">研究对象</span>
        <button
          className={'btn sm' + (object === 'book' ? ' primary' : '')}
          onClick={() => selectObject('book')}
        >
          书
        </button>
        <button
          className={'btn sm' + (object === 'desk' ? ' primary' : '')}
          onClick={() => selectObject('desk')}
        >
          桌面
        </button>
        <span className="faint tiny">{object ? '' : '先选择研究对象'}</span>
      </div>

      <div className="palette">
        {Object.keys(FORCES).map((k) => {
          const f = FORCES[k]
          const on = forces.indexOf(k) >= 0
          return (
            <button
              key={k}
              className={'fbtn' + (on ? ' on' : '')}
              onClick={() => toggleForce(k)}
            >
              <b>
                <span className="dot" style={{ background: fcol(f.color) }} />
                {f.label}
              </b>
              <span>
                {f.from} → {OBJ_LABEL[f.on]}
              </span>
            </button>
          )
        })}
      </div>

      <div className="row wrap" style={{ marginTop: 11 }}>
        <button className="btn primary sm" onClick={check}>
          检查受力图
        </button>
        <button className="btn sm" onClick={() => onChange({ object: null, forces: [] })}>
          重置
        </button>
        <span className="faint tiny">
          {object && state.ok === true ? '已通过' : object && state.ok === false ? '再试一次' : ''}
        </span>
      </div>
      {state.ok !== undefined ? (
        <div className={'fb ' + (state.ok ? 'ok' : 'bad')}>{feedback()}</div>
      ) : null}
    </div>
  )
}

function head(x1: number, y1: number, x2: number, y2: number) {
  const a = Math.atan2(y2 - y1, x2 - x1)
  const L = 11
  const W = 6
  const bx = x2 - L * Math.cos(a)
  const by = y2 - L * Math.sin(a)
  const px = -Math.sin(a) * W
  const py = Math.cos(a) * W
  return `${x2},${y2} ${bx + px},${by + py} ${bx - px},${by - py}`
}

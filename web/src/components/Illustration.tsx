import { useState, type KeyboardEvent, type ReactNode } from 'react'
import type { IllustrationBlock, IllustrationShape } from '../types'

const ICOL: Record<string, string> = {
  ink: '#3d3d4d',
  accent: '#722ed1',
  muted: '#8a8d93',
  g: '#e5484d',
  n: '#2f6f9f',
  p: '#2c7a58',
  gd: '#c78b1a',
  ng: '#6b7280',
}

function icol(c?: string): string {
  return (c && ICOL[c]) || ICOL.ink
}

function head100(x1: number, y1: number, x2: number, y2: number) {
  const a = Math.atan2(y2 - y1, x2 - x1)
  const L = 3.2
  const W = 1.7
  const bx = x2 - L * Math.cos(a)
  const by = y2 - L * Math.sin(a)
  const px = -Math.sin(a) * W
  const py = Math.cos(a) * W
  return `${x2},${y2} ${bx + px},${by + py} ${bx - px},${by - py}`
}

function Shape({
  sh,
  active,
  onSelect,
}: {
  sh: IllustrationShape
  active: boolean
  onSelect: () => void
}) {
  const col = icol(sh.color)
  const sw = active ? 1.2 : 0.7
  const fill = active ? '#f0e8fb' : '#f7f7fb'
  const clickable = Boolean(sh.note)
  const common = {
    role: clickable ? 'button' : undefined,
    tabIndex: clickable ? 0 : undefined,
    style: { cursor: clickable ? 'pointer' : 'default' },
    onClick: clickable ? onSelect : undefined,
    onKeyDown: clickable
      ? (e: KeyboardEvent) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            onSelect()
          }
        }
      : undefined,
  }

  if (sh.s === 'box') {
    return (
      <g {...common}>
        <rect
          x={sh.x ?? 0}
          y={sh.y ?? 0}
          width={sh.w ?? 10}
          height={sh.h ?? 10}
          rx={1.5}
          fill={fill}
          stroke={col}
          strokeWidth={sw}
        />
        {sh.label ? (
          <text
            x={(sh.x ?? 0) + (sh.w ?? 0) / 2}
            y={(sh.y ?? 0) + (sh.h ?? 0) / 2 + 1.2}
            textAnchor="middle"
            fontSize="3.4"
            fontWeight="600"
            fill={col}
          >
            {sh.label}
          </text>
        ) : null}
      </g>
    )
  }
  if (sh.s === 'circle') {
    return (
      <g {...common}>
        <circle
          cx={sh.x ?? 0}
          cy={sh.y ?? 0}
          r={sh.r ?? 5}
          fill={fill}
          stroke={col}
          strokeWidth={sw}
        />
        {sh.label ? (
          <text
            x={sh.x ?? 0}
            y={(sh.y ?? 0) + (sh.r ?? 5) + 3.6}
            textAnchor="middle"
            fontSize="3.2"
            fontWeight="600"
            fill={col}
          >
            {sh.label}
          </text>
        ) : null}
      </g>
    )
  }
  if (sh.s === 'arrow' || sh.s === 'ray') {
    const x1 = sh.x1 ?? 0
    const y1 = sh.y1 ?? 0
    const x2 = sh.x2 ?? 0
    const y2 = sh.y2 ?? 0
    return (
      <g {...common}>
        <line
          x1={x1}
          y1={y1}
          x2={x2}
          y2={y2}
          stroke={col}
          strokeWidth={sw}
          strokeLinecap="round"
          strokeDasharray={sh.s === 'ray' ? '2.6 1.6' : undefined}
        />
        <polygon points={head100(x1, y1, x2, y2)} fill={col} />
        {sh.label ? (
          <text
            x={(x1 + x2) / 2 + 1.4}
            y={(y1 + y2) / 2 - 1.2}
            fontSize="3.2"
            fill={col}
          >
            {sh.label}
          </text>
        ) : null}
      </g>
    )
  }
  if (sh.s === 'wave') {
    const x1 = sh.x1 ?? 0
    const y1 = sh.y1 ?? 0
    const x2 = sh.x2 ?? 0
    const y2 = sh.y2 ?? 0
    const A = 3.0
    const cy = (y1 + y2) / 2
    const xa = Math.min(x1, x2)
    const xb = Math.max(x1, x2)
    const n = 6
    const dx = (xb - xa) / n
    let d = `M ${xa} ${cy}`
    for (let k = 0; k < n; k++) {
      d += ` q ${dx / 4} ${k % 2 ? A : -A} ${dx / 2} 0`
    }
    return (
      <g {...common}>
        <path d={d} fill="none" stroke={col} strokeWidth={sw} strokeLinecap="round" />
        {sh.label ? (
          <text
            x={(x1 + x2) / 2}
            y={cy - 5}
            textAnchor="middle"
            fontSize="3.2"
            fill={col}
          >
            {sh.label}
          </text>
        ) : null}
      </g>
    )
  }
  if (sh.s === 'text') {
    return (
      <g {...common}>
        <text
          x={sh.x ?? 0}
          y={sh.y ?? 0}
          textAnchor="middle"
          fontSize="3.7"
          fontWeight="600"
          fill={col}
        >
          {sh.label}
        </text>
      </g>
    )
  }
  return null
}

export default function Illustration({ block }: { block: IllustrationBlock }) {
  const [active, setActive] = useState<number | null>(null)
  const shapes = block.shapes || []
  const cur = active == null ? null : shapes[active]
  const note: ReactNode =
    cur && cur.note ? (
      <div className="fb wait" style={{ marginTop: 10 }}>
        {cur.label ? `${cur.label}：` : ''}
        {cur.note}
      </div>
    ) : (
      <div className="faint tiny" style={{ marginTop: 8 }}>
        点一下图中的元素，看它表示什么。
      </div>
    )

  return (
    <div className="activity">
      {block.title ? <div className="act-title">{block.title}</div> : null}
      <div className="canvas">
        <svg
          className="ill-svg"
          viewBox="-3 -3 106 106"
          role="img"
          aria-label="示意图"
        >
          {shapes.map((sh, i) => (
            <Shape
              key={i}
              sh={sh}
              active={active === i}
              onSelect={() => setActive(active === i ? null : i)}
            />
          ))}
        </svg>
      </div>
      {note}
      {block.caption ? (
        <div className="faint tiny" style={{ marginTop: 8 }}>
          {block.caption}
        </div>
      ) : null}
    </div>
  )
}

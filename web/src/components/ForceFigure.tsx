import type { ReactNode } from 'react'
import type { Force, ForceDir } from '../types'

const FCOL: Record<string, string> = {
  g: '#e5484d',
  n: '#2f6f9f',
  p: '#2c7a58',
  gd: '#c78b1a',
  ng: '#6b7280',
}

export function fcol(color?: string): string {
  return (color && FCOL[color]) || FCOL.n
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

function Surface({ kind }: { kind: string }) {
  if (kind === 'water') {
    return (
      <>
        <rect x="60" y="230" width="600" height="238" rx="6" fill="#dbeafe" />
        <path
          d="M60 230q30 -11 60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0"
          fill="none"
          stroke="#7fb0e8"
          strokeWidth="2"
        />
        <text x="70" y="460" fontSize="11.5" fill="#4a7fb5">
          水
        </text>
      </>
    )
  }
  if (kind === 'ground') {
    return (
      <>
        <rect x="60" y="300" width="600" height="10" rx="3" fill="#e9e7e1" />
        <text x="70" y="330" fontSize="11.5" fill="#8a8d93">
          地面
        </text>
      </>
    )
  }
  if (kind === 'table') {
    return (
      <>
        <rect
          x="120"
          y="300"
          width="480"
          height="14"
          rx="3"
          fill="#fff"
          stroke="#d3d0c7"
          strokeWidth="1.5"
        />
        <text x="130" y="326" fontSize="11.5" fill="#8a8d93">
          桌面
        </text>
      </>
    )
  }
  return null
}

interface Props {
  object?: string
  surface?: string
  objectState?: string
  forces: Force[]
  activeIds?: string[]
  onClickForce?: (id: string) => void
}

export default function ForceFigure({
  object = '物体',
  surface = 'none',
  objectState,
  forces,
  activeIds,
  onClickForce,
}: Props) {
  const isWater = surface === 'water'
  const sy = isWater ? 230 : 300
  const w = 140
  const h = 80
  const cx = 360
  let oy = sy - h
  if (isWater) {
    const st = objectState || 'partial'
    if (st === 'partial') oy = sy - h + 26
    else if (st === 'submerged') oy = sy + 26
    else if (st === 'bottom') oy = sy + 60
  }
  const isBall = /球/.test(object)
  const oy2 = oy + h
  const cy = oy + h / 2
  const left = isBall ? cx - 40 : cx - w / 2
  const right = isBall ? cx + 40 : cx + w / 2

  const groups: Record<string, (Force & { id?: string })[]> = {}
  forces.forEach((f) => {
    if (activeIds && (!f.id || activeIds.indexOf(f.id) < 0)) return
    const key = f.dir
    groups[key] = groups[key] || []
    groups[key].push(f)
  })

  const arrows: ReactNode[] = []
  ;(Object.keys(groups) as ForceDir[]).forEach((dir) => {
    const arr = groups[dir]
    arr.forEach((f, i) => {
      const off = (i - (arr.length - 1) / 2) * 34
      const side = arr.length > 1 ? (i % 2 === 0 ? -1 : 1) : 1
      const c = fcol(f.color)
      const L = 78 * (Number(f.len) || 1)
      let x1 = cx
      let y1 = cy
      let x2 = cx
      let y2 = cy
      let lx = 0
      let ly = 0
      let anchor: 'start' | 'end' = 'start'
      if (dir === 'up') {
        x1 = cx + off
        y1 = oy
        x2 = x1
        y2 = Math.max(16, oy - L)
        anchor = side < 0 ? 'end' : 'start'
        lx = x2 + (side < 0 ? -8 : 8)
        ly = Math.max(14, y2 + 5)
      } else if (dir === 'down') {
        x1 = cx + off
        y1 = oy2
        x2 = x1
        y2 = Math.min(474, oy2 + L)
        anchor = side < 0 ? 'end' : 'start'
        lx = x2 + (side < 0 ? -8 : 8)
        ly = y2 - 8
      } else if (dir === 'left') {
        x1 = left
        y1 = cy + off
        x2 = Math.max(40, left - L)
        y2 = y1
        lx = x2 - 10
        ly = y2 - 9
        anchor = 'end'
      } else {
        x1 = right
        y1 = cy + off
        x2 = Math.min(680, right + L)
        y2 = y1
        lx = x2 + 10
        ly = y2 - 9
      }
      const fid = f.id
      const clickable = Boolean(onClickForce && fid)
      arrows.push(
        <g
          key={dir + '-' + i + '-' + (f.label || '')}
          role={clickable ? 'button' : undefined}
          tabIndex={clickable ? 0 : undefined}
          style={{ cursor: clickable ? 'pointer' : 'default' }}
          onClick={clickable ? () => onClickForce?.(fid as string) : undefined}
          onKeyDown={
            clickable
              ? (e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    onClickForce?.(fid as string)
                  }
                }
              : undefined
          }
        >
          <line
            x1={x1}
            y1={y1}
            x2={x2}
            y2={y2}
            stroke={c}
            strokeWidth={3.5}
            strokeLinecap="round"
          />
          <polygon points={head(x1, y1, x2, y2)} fill={c} />
          <text
            x={lx}
            y={ly}
            textAnchor={anchor}
            fontSize="13"
            fontWeight="600"
            fill={c}
          >
            {f.label}
          </text>
        </g>,
      )
    })
  })

  return (
    <svg
      className="force-svg"
      viewBox="0 0 720 480"
      role="img"
      aria-label="受力示意图"
    >
      <Surface kind={surface} />
      {isBall ? (
        <circle cx={cx} cy={cy} r={40} fill="#eef0fb" stroke="#722ed1" strokeWidth="2" />
      ) : (
        <rect
          x={left}
          y={oy}
          width={w}
          height={h}
          rx={8}
          fill="#eef0fb"
          stroke="#722ed1"
          strokeWidth="2"
        />
      )}
      <text
        x={cx}
        y={cy + 5}
        textAnchor="middle"
        fontSize="14"
        fontWeight="700"
        fill="#4a3b7a"
      >
        {object}
      </text>
      {arrows}
    </svg>
  )
}

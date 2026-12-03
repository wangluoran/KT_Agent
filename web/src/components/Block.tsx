import type { AnswerRecord, Block, QuestionBlock as QBlock } from '../types'
import type { AnswerResult } from './QuestionBlock'
import Activity from './Activity'
import Figure from './Figure'
import ForceFigure from './ForceFigure'
import Illustration from './Illustration'
import QuestionBlock from './QuestionBlock'
import SceneActivity from './SceneActivity'

export interface BlockCtx {
  lessonId: string
  pageId: string
  idx: number
  answers: Record<string, AnswerRecord>
  notes: Record<string, unknown>
  setNote: (key: string, value: unknown) => void
  submitAnswer: (b: QBlock, choice: string) => Promise<AnswerResult>
  helpRef: string | null
  setHelpRef: (v: string | null) => void
}

interface SceneNote {
  object: 'book' | 'desk' | null
  forces: string[]
  ok?: boolean
}

function sceneNote(v: unknown): SceneNote {
  const o = (v && typeof v === 'object' ? v : {}) as Partial<SceneNote>
  return {
    object: o.object === 'book' || o.object === 'desk' ? o.object : null,
    forces: Array.isArray(o.forces) ? o.forces.filter((x) => typeof x === 'string') : [],
    ok: typeof o.ok === 'boolean' ? o.ok : undefined,
  }
}

export default function BlockView({ block, ctx }: { block: Block; ctx: BlockCtx }) {
  switch (block.type) {
    case 'simulation':
      return (
        <section className="phet-simulation">
          <h3>PhET 交互实验 · {block.title}</h3>
          {block.task ? <p>操作任务：{block.task}</p> : null}
          {block.src.startsWith('/phet/') ? <>
            <iframe src={block.src} title={block.title} loading="lazy" allowFullScreen
              style={{ width: '100%', height: 540, minHeight: 380, maxHeight: '75vh', border: 0, borderRadius: 12, background: 'white' }} />
            <a href={block.src} target="_blank" rel="noopener noreferrer">在新窗口打开实验 ↗</a>
          </> : null}
          <p className="faint tiny">{block.credit || 'PhET Interactive Simulations'}</p>
        </section>
      )

    case 'paragraph':
      return <p className="b-para">{block.text}</p>

    case 'bullets':
      return (
        <ul className="bullets">
          {(block.items || []).map((x, i) => (
            <li key={i}>{x}</li>
          ))}
        </ul>
      )

    case 'callout':
      return <div className={'callout ' + (block.kind || '')}>{block.text}</div>

    case 'compare':
      return (
        <div className="cmp">
          <div className="c">
            <h4>{block.left.title}</h4>
            {(block.left.lines || []).map((x, i) => (
              <div className="small" key={i}>
                {x}
              </div>
            ))}
            {block.left.note ? <div className="note">{block.left.note}</div> : null}
          </div>
          <div className="c">
            <h4>{block.right.title}</h4>
            {(block.right.lines || []).map((x, i) => (
              <div className="small" key={i}>
                {x}
              </div>
            ))}
            {block.right.note ? <div className="note">{block.right.note}</div> : null}
          </div>
        </div>
      )

    case 'steps':
      return (
        <div className="steps">
          {(block.items || []).map((s, i) => (
            <div className="stepx" key={i}>
              <div className="st">{s.title}</div>
              <div className="sx">{s.text}</div>
            </div>
          ))}
        </div>
      )

    case 'figure':
      return (
        <div className="diagram-wrap">
          <Figure name={block.figure} />
        </div>
      )

    case 'scene': {
      const note = sceneNote(ctx.notes['p2.activity'])
      return (
        <SceneActivity
          state={note}
          helpRef={ctx.helpRef}
          onHelp={(id) => ctx.setHelpRef(id)}
          onChange={(next) => ctx.setNote('p2.activity', next)}
        />
      )
    }

    case 'diagram':
      return (
        <div className="diagram-wrap">
          <ForceFigure
            object={block.object}
            surface={block.surface}
            objectState={block.object_state}
            forces={block.forces || []}
          />
          {block.caption ? <div className="faint tiny">{block.caption}</div> : null}
        </div>
      )

    case 'activity': {
      const key = `act:${ctx.lessonId}:${ctx.pageId}:${ctx.idx}`
      return (
        <Activity
          block={block}
          note={ctx.notes[key]}
          onChange={(next) => ctx.setNote(key, next)}
        />
      )
    }

    case 'illustration':
      return <Illustration block={block} />

    case 'question':
      return (
        <QuestionBlock
          block={block}
          saved={ctx.answers[block.id]}
          onSubmit={(choice) => ctx.submitAnswer(block, choice)}
        />
      )

    default:
      return null
  }
}

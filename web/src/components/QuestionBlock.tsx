import { useState } from 'react'
import type { AnswerRecord, QuestionBlock as QBlock } from '../types'

export interface AnswerResult {
  ok: boolean
  correct?: boolean
  explain?: string
  answer?: string
  msg?: string
}

interface Props {
  block: QBlock
  saved?: AnswerRecord
  onSubmit: (choice: string) => Promise<AnswerResult>
}

export default function QuestionBlock({ block, saved, onSubmit }: Props) {
  const [selected, setSelected] = useState<string | null>(saved ? saved.answer : null)
  const [result, setResult] = useState<AnswerResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function choose(letter: string) {
    if (busy || saved || result) return
    setSelected(letter)
    setBusy(true)
    setError('')
    try {
      const r = await onSubmit(letter)
      if (r.ok) {
        setResult(r)
      } else {
        setError(r.msg || '判题失败，可以继续下一页。')
        setSelected(null)
      }
    } catch (err) {
      setError(
        '判题服务暂时不可用（' +
          (err instanceof Error ? err.message : '未知错误') +
          '），可以继续下一页。',
      )
      setSelected(null)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="qbox">
      <div className="qstem">{block.stem}</div>
      <div>
        {(block.options || []).map(([letter, text]) => {
          let cls = 'opt'
          if (saved) {
            if (letter === saved.answer) cls += saved.correct ? ' right' : ' wrong'
          } else if (result) {
            if (result.correct && letter === result.answer) cls += ' right'
            if (!result.correct && letter === selected) cls += ' wrong'
          } else if (selected === letter) {
            cls += ' sel'
          }
          return (
            <button
              key={letter}
              className={cls}
              disabled={busy || Boolean(saved) || Boolean(result)}
              onClick={() => choose(letter)}
            >
              {letter}. {text}
            </button>
          )
        })}
      </div>
      {error ? <div className="fb bad">{error}</div> : null}
      {result ? (
        <div className={'fb ' + (result.correct ? 'ok' : 'bad')}>
          {(result.correct ? '✓ ' : '✗ ') + (result.explain || '')}
        </div>
      ) : saved ? (
        <div className={'fb ' + (saved.correct ? 'ok' : 'bad')}>
          {saved.correct ? '这题已答对。' : '这题已作答。可以回到上面讲解再看一次。'}
        </div>
      ) : null}
    </div>
  )
}

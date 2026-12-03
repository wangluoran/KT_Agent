export type ForceDir = 'up' | 'down' | 'left' | 'right'

export interface Force {
  id?: string
  label: string
  dir: ForceDir
  color?: string
  len?: number
}

export interface ActForce extends Force {
  id: string
  from?: string
  correct?: boolean
}

export interface DiagramBlock {
  type: 'diagram'
  caption?: string
  object?: string
  surface?: 'none' | 'ground' | 'water' | 'table'
  object_state?: 'partial' | 'submerged' | 'bottom' | 'none'
  forces: Force[]
}

export interface ActivityBlock {
  type: 'activity'
  title?: string
  object?: string
  surface?: DiagramBlock['surface']
  object_state?: DiagramBlock['object_state']
  hint?: string
  forces: ActForce[]
}

export interface QuestionBlock {
  type: 'question'
  id: string
  stem: string
  options: [string, string][]
  answer?: string
  explain_ok?: string
  explain_bad?: string
}

export interface IllustrationShape {
  s: 'box' | 'circle' | 'arrow' | 'ray' | 'wave' | 'text'
  x?: number
  y?: number
  w?: number
  h?: number
  r?: number
  x1?: number
  y1?: number
  x2?: number
  y2?: number
  label?: string
  note?: string
  color?: string
}

export interface IllustrationBlock {
  type: 'illustration'
  title?: string
  caption?: string
  shapes: IllustrationShape[]
}

export interface CompareSide {
  title: string
  lines?: string[]
  note?: string
}

export type Block =
  | { type: 'simulation'; sim_id: string; title: string; task?: string; src: string; credit?: string; license_url?: string }
  | { type: 'paragraph'; text: string }
  | { type: 'callout'; kind?: 'key' | 'tip' | 'warn'; text: string }
  | { type: 'bullets'; items: string[] }
  | { type: 'compare'; left: CompareSide; right: CompareSide }
  | { type: 'steps'; items: { title: string; text: string }[] }
  | { type: 'scene'; scene: string }
  | { type: 'figure'; figure: string }
  | DiagramBlock
  | ActivityBlock
  | IllustrationBlock
  | QuestionBlock

export interface LessonPage {
  id: string
  type?: string
  title: string
  blocks: Block[]
}

export interface Lesson {
  id: string
  title: string
  summary?: string
  concept?: string
  module?: string
  level?: number
  pages: LessonPage[]
}

export interface AnswerRecord {
  answer: string
  correct: boolean
  at?: number
}

export interface Progress {
  lesson_id?: string
  page_index?: number
  answers: Record<string, AnswerRecord>
  notes: Record<string, unknown>
  updated?: number
}

export interface RecentLesson {
  id: string
  title: string
  concept?: string
  module?: string
  level?: number
  updated: number
  page_index: number
  pages: number
}

export interface KtConcept {
  concept: string
  module?: string
  attempts: number
  predicted_mastery: number
  mastered?: boolean
}

export interface KtSummary {
  ok?: boolean
  attempted: number
  total: number
  xp: number
  streak: number
  concepts: KtConcept[]
  evidence?: Record<string, { title?: string; status?: string; hints_used?: number }>
  next?: { concept: string; module?: string; reason?: string }
  disclaimer?: string
}

export interface ReviewItem {
  problem_id: string
  due: number
  overdue_days: number
  text?: string
  title?: string
}

export interface MistakeItem {
  problem_id: string
  text: string
  options: string[]
  answer: string
  concepts: string[]
  wrong: number
  seen: number
  last: number
}

export interface Me {
  username: string
  role: string
  name?: string
}

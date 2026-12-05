export type ProposalQuestion = {
  id: string
  order: number | null
  question: string
  type: string
  options?: string[]
  notes?: string | null
  category?: 'HEALTH' | 'LIFESTYLE' | 'OTHER' | string
  answer?: string | null
  status: 'answered' | 'needs_confirmation' | 'missing' | 'uncertain' | 'skipped' | string
  suggested_answer?: string | null
  evidence?: string | null
  source?: string | null
  confidence?: number | null
  reason?: string | null
  gap_filled?: boolean
}

export type ProposalForm = {
  id: string
  user_id: string
  original_name: string
  content_type: string
  status: string
  extract_error?: string | null
  questions: ProposalQuestion[]
}

export type GapFillNext = {
  proposal_id: string
  done: boolean
  remaining: number
  question: null | {
    proposal_question_id: string
    question: string
    original_question: string
    message?: string | null
  }
}

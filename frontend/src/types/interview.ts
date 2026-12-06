export type InterviewQuestion = {
  session_id: string
  status: string
  message?: string | null
  turn_id: string | null
  turn_index?: number
  question: string | null
  question_type: string
  category: string | null
  allow_image_upload: boolean
  vision_reason?: string | null
  /** Tap-to-answer options for screening questions, e.g. Yes / No. */
  answer_choices?: string[] | null
  /** Areas finished so far, out of the total, shown as progress. */
  progress?: { done: number; total: number } | null
}

export type InterviewTurn = {
  id: string
  turn_index: number
  question: string
  question_type: string
  category: string | null
  allow_image_upload: boolean
  answer_text: string | null
  answered_at: string | null
  vision_reason: string | null
  vision_result: any | null
}

export type InterviewSessionState = {
  session_id: string
  status: string
  purpose: string
  current_category: string | null
  turns: InterviewTurn[]
}

export type InterviewSummaryResponse = {
  session_id: string
  status: string
  summary: any
  summary_text: string | null
  confirmed_by_user: boolean
}

import { FormEvent, useEffect, useRef, useState } from 'react'
import * as interviewApi from '../../api/endpoints/interview'
import type { InterviewQuestion } from '../../types/interview'
import { Notice, Thinking } from './shared'

export type HistoryItem = { question: string; answer: string }

type Props = {
  initialQuestion: InterviewQuestion
  initialHistory: HistoryItem[]
  onFinished: () => void
}

export function InterviewStage({ initialQuestion, initialHistory, onFinished }: Props) {
  const [current, setCurrent] = useState<InterviewQuestion>(initialQuestion)
  const [history, setHistory] = useState<HistoryItem[]>(initialHistory)
  const [pending, setPending] = useState<HistoryItem | null>(null)
  const [text, setText] = useState('')
  const [image, setImage] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const boxRef = useRef<HTMLTextAreaElement>(null)
  // The newest item (the answer being read, or the next question) is brought to the top of the view.
  // Only one of these is mounted at a time, so the scroll uses whichever exists.
  const pendingRef = useRef<HTMLLIElement>(null)
  const promptRef = useRef<HTMLDivElement>(null)

  // Keep the cursor in the answer box. preventScroll: focusing must not undo the scroll below.
  useEffect(() => {
    if (!pending) boxRef.current?.focus({ preventScroll: true })
  }, [current.turn_id, pending])

  useEffect(() => {
    ;(pendingRef.current ?? promptRef.current)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [history.length, pending, current.turn_id])

  const send = async (choice?: string) => {
    if (pending || !current.turn_id || !current.question) return
    const answer = (choice ?? text).trim()
    if (!answer && !image) return

    const sentImage = image
    const item: HistoryItem = {
      question: current.question,
      answer: answer || `Attached: ${sentImage?.name ?? 'file'}`,
    }
    // Show the answer immediately; the next question follows when the model replies.
    setPending(item)
    if (choice === undefined) setText('')
    setImage(null)
    setError(null)
    try {
      const res = await interviewApi.answerInterview({
        sessionId: current.session_id,
        turnId: current.turn_id,
        answerText: answer,
        image: sentImage,
      })
      setHistory((h) => [...h, item])
      setPending(null)
      if (res.question && res.turn_id) {
        setCurrent(res)
      } else {
        onFinished()
      }
    } catch (e: any) {
      // Put the answer back so nothing is lost, and say what happened.
      setPending(null)
      setText(answer)
      setImage(sentImage)
      setError(e?.message || 'Your answer could not be sent. Please try again.')
    }
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    void send()
  }

  const canSend = !pending && (text.trim().length > 0 || image !== null)

  return (
    <section>
      <ol className="thread">
        {history.map((h, i) => (
          <li key={i} className="exchange">
            <p className="past-q">{h.question}</p>
            <p className="past-a">{h.answer}</p>
          </li>
        ))}
        {pending && (
          <li className="exchange" ref={pendingRef}>
            <p className="past-q">{pending.question}</p>
            <p className="past-a pending">{pending.answer}</p>
          </li>
        )}
      </ol>

      {!pending && current.question && (
        <div className="prompt question" ref={promptRef}>
          <p className="step-count">
            {current.progress && current.question_type === 'SCREENING'
              ? `Area ${Math.min(current.progress.done + 1, current.progress.total)} of ${current.progress.total}`
              : current.question_type === 'FOLLOW_UP'
                ? 'Follow-up'
                : current.question_type === 'FINAL_REVIEW'
                  ? 'Last check'
                  : `Question ${history.length + 1}`}
          </p>
          {current.message && <p className="ack">{current.message}</p>}
          <h2>{current.question}</h2>
          {current.answer_choices && current.answer_choices.length > 0 && (
            <div className="choices">
              {current.answer_choices.map((choice) => (
                <button key={choice} type="button" className="choice" disabled={!!pending} onClick={() => void send(choice)}>
                  {choice}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {pending && <Thinking label="Reading your answer" />}

      {error && <Notice>{error}</Notice>}

      {current.question && (
        <form className="composer" onSubmit={onSubmit}>
          <textarea
            ref={boxRef}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
                e.preventDefault()
                void send()
              }
            }}
            disabled={!!pending}
            rows={3}
            placeholder="Answer in your own words"
            aria-label="Your answer"
          />
          <div className="composer-row">
            {current.allow_image_upload ? (
              image ? (
                <span className="attached">
                  <span className="attach-icon" aria-hidden>✓</span>
                  <span className="attach-text">
                    <strong>{image.name}</strong>
                    <small>Attached to this answer</small>
                  </span>
                  <button type="button" className="quiet" onClick={() => setImage(null)}>
                    Remove
                  </button>
                </span>
              ) : (
                <label className="attach">
                  <span className="attach-icon" aria-hidden>+</span>
                  <span className="attach-text">
                    <strong>Add a prescription or medical report</strong>
                    <small>Optional · PDF, JPG or PNG</small>
                  </span>
                  <input
                    type="file"
                    accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf"
                    onChange={(e) => setImage(e.target.files?.[0] || null)}
                  />
                </label>
              )
            ) : (
              <span className="muted small">Ctrl or ⌘ + Enter to send</span>
            )}
            <button type="submit" disabled={!canSend}>
              Send
            </button>
          </div>
        </form>
      )}
    </section>
  )
}

'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import QuestionList from '@/components/QuestionList'
import QuestionReview from '@/components/QuestionReview'
import { Button } from '@/components/ui'
import { errorMessage, generateQuiz, submitQuiz } from '@/lib/api'
import type { QuizQuestion, QuizResult, StudySession } from '@/types'

interface QuizPanelProps {
  sessionId: string
  goalId: string
  /** Best score so far (0-1), if the quiz was taken before. */
  bestScore?: number | null
  onCompleted?: () => void
  onFollowupAdded?: (session: StudySession | null) => void
}

export default function QuizPanel({
  sessionId,
  goalId,
  bestScore,
  onCompleted,
  onFollowupAdded,
}: QuizPanelProps) {
  const router = useRouter()
  const [busy, setBusy] = useState(false)
  const [questions, setQuestions] = useState<QuizQuestion[]>([])
  const [answers, setAnswers] = useState<Record<number, number>>({})
  const [result, setResult] = useState<QuizResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const start = () =>
    run(async () => {
      const fresh = await generateQuiz(sessionId)
      setQuestions(fresh)
      setAnswers({})
      setResult(null)
    })

  const submit = () =>
    run(async () => {
      const quizResult = await submitQuiz(sessionId, {
        answers: Object.fromEntries(questions.map((q, i) => [q.id, answers[i]])),
      })
      setResult(quizResult)
      onCompleted?.()
      if (quizResult.followup_session_added) onFollowupAdded?.(quizResult.followup_session ?? null)
    })

  const unanswered = questions.length - Object.keys(answers).length
  const percent = result ? Math.round(result.score * 100) : 0

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      {!questions.length && (
        <div className="space-y-4 py-10 text-center">
          <p className="text-ink-soft">
            Five questions on this session&apos;s notes.
            {bestScore != null && ` Your best score so far is ${Math.round(bestScore * 100)}%, and it is kept.`}
          </p>
          <Button onClick={start} disabled={busy}>
            {busy ? 'Writing your questions…' : 'Begin quiz'}
          </Button>
        </div>
      )}

      {questions.length > 0 && !result && (
        <>
          <QuestionList
            name="q"
            questions={questions}
            answers={answers}
            onAnswer={(i, option) => setAnswers((prev) => ({ ...prev, [i]: option }))}
          />
          <Button onClick={submit} disabled={unanswered > 0 || busy} className="w-full">
            {busy ? 'Marking…' : unanswered ? `${unanswered} left to answer` : 'Submit quiz'}
          </Button>
        </>
      )}

      {result && (
        <>
          <div className="text-center" role="status">
            <p className="font-serif text-4xl font-semibold text-ink">{percent}%</p>
            <p className="mt-1 text-sm text-ink-soft">
              {result.correct_count} of {result.total_questions} correct.{' '}
              {percent >= 65 ? 'Well done, you know this topic.' : 'Look over the answers below, then try again.'}
            </p>
          </div>
          <QuestionReview questions={questions} answers={answers} results={result.per_question} />
          <div className="flex flex-wrap gap-3">
            <Button onClick={() => router.push(`/goals/${goalId}`)}>Back to study plan</Button>
            <Button variant="secondary" onClick={start} disabled={busy}>
              {busy ? 'Writing your questions…' : 'Try new questions'}
            </Button>
          </div>
        </>
      )}

      {error && (
        <p role="alert" className="rounded-lg bg-danger-50 px-4 py-3 text-sm text-danger-700">
          {error}
        </p>
      )}
    </div>
  )
}

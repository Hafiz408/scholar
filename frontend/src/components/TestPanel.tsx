'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import QuestionList from '@/components/QuestionList'
import QuestionReview from '@/components/QuestionReview'
import { Button, Card } from '@/components/ui'
import { errorMessage, generateFinalTest, submitFinalTest } from '@/lib/api'
import type { StudySession, TestQuestion, TestResult } from '@/types'

const CONFETTI_COLORS = ['#ef4444', '#f97316', '#eab308', '#22c55e', '#3b82f6', '#a855f7', '#ec4899']

interface TestPanelProps {
  goalId: string
  goalComplete: boolean
  sessions: StudySession[]
  onCompleted: () => void
}

interface SavedTest {
  questions: TestQuestion[]
  answers: Record<number, number>
  result: TestResult | null
}

const storageKey = (goalId: string) => `final-test:${goalId}`

/** The test and its feedback, kept through a reload of this tab. */
function loadSaved(goalId: string): SavedTest | null {
  try {
    return JSON.parse(sessionStorage.getItem(storageKey(goalId)) ?? 'null')
  } catch {
    return null
  }
}

export default function TestPanel({ goalId, goalComplete, sessions, onCompleted }: TestPanelProps) {
  const [busy, setBusy] = useState(false)
  const [saved] = useState(() => loadSaved(goalId))
  const [questions, setQuestions] = useState<TestQuestion[]>(saved?.questions ?? [])
  const [answers, setAnswers] = useState<Record<number, number>>(saved?.answers ?? {})
  const [result, setResult] = useState<TestResult | null>(saved?.result ?? null)
  const [error, setError] = useState<string | null>(null)
  const topRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!questions.length) return
    try {
      sessionStorage.setItem(storageKey(goalId), JSON.stringify({ questions, answers, result }))
    } catch {
      // Storage is blocked: the test still works, it just isn't kept.
    }
  }, [goalId, questions, answers, result])

  // The pressed button disappears at each step, so move focus and view to the new content.
  const showTop = () =>
    requestAnimationFrame(() => {
      topRef.current?.focus({ preventScroll: true })
      topRef.current?.scrollIntoView({ block: 'start' })
    })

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
      const fresh = await generateFinalTest(goalId)
      setQuestions(fresh)
      setAnswers({})
      setResult(null)
      showTop()
    })

  const submit = () =>
    run(async () => {
      setResult(
        await submitFinalTest(goalId, Object.fromEntries(questions.map((q, i) => [q.id, answers[i]])))
      )
      showTop()
      onCompleted()
    })

  const unanswered = questions.length - Object.keys(answers).length
  // Practice sessions share a planned session's number, and the test doesn't cover them.
  const review = sessions.filter((s) => !s.followup_for && result?.weak_session_numbers.includes(s.session_number))

  return (
    <Card className="space-y-5">
      <div ref={topRef} tabIndex={-1} aria-label="Final test" role="region" className="scroll-mt-10 focus:outline-none" />
      <p role="status" className="sr-only">
        {busy ? 'Working' : questions.length && !result ? 'Your questions are ready' : ''}
      </p>
      <h2 className="font-serif text-lg font-semibold text-ink">Final test</h2>

      {!questions.length && (
        <>
          <p className="text-sm text-ink-soft">
            {goalComplete
              ? 'You passed this goal. You can take a fresh test for practice; it stays complete.'
              : 'You finished every session. Score 70% or more on questions from the whole plan to complete this goal.'}
          </p>
          <Button onClick={start} disabled={busy} variant={goalComplete ? 'secondary' : 'primary'}>
            {busy ? 'Writing your test, about 20 seconds…' : goalComplete ? 'Practise again' : 'Take final test'}
          </Button>
        </>
      )}

      {questions.length > 0 && !result && (
        <>
          <QuestionList
            name="t"
            questions={questions}
            answers={answers}
            onAnswer={(i, option) => setAnswers((prev) => ({ ...prev, [i]: option }))}
          />
          <Button onClick={submit} disabled={unanswered > 0 || busy}>
            {busy ? 'Marking…' : unanswered ? `${unanswered} left to answer` : 'Submit test'}
          </Button>
        </>
      )}

      {result && (
        <>
          <div role="status">
            <p className="font-serif text-4xl font-semibold text-ink">{Math.round(result.score * 100)}%</p>
            <p className="mt-1 text-sm text-ink-soft">
              {result.correct_count} of {result.total_questions} correct.{' '}
              {result.goal_complete ? 'You passed. Goal complete!' : 'You need 70% to complete this goal.'}
            </p>
          </div>
          {review.length > 0 && (
            <div className="rounded-lg bg-warning-50 px-4 py-3 text-sm text-ink-soft">
              <p className="font-medium text-ink">Worth reviewing (opens in a new tab)</p>
              <ul className="mt-1 list-inside list-disc">
                {review.map((s) => (
                  <li key={s.id}>
                    <Link
                      href={`/study/${s.id}`}
                      target="_blank" // keeps these results open
                      className="text-primary-700 underline"
                    >
                      Session {s.session_number}: {s.title}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <QuestionReview questions={questions} answers={answers} results={result.per_question} />
          <Button onClick={start} disabled={busy} variant="secondary">
            {busy ? 'Writing your test, about 20 seconds…' : 'Try a new test'}
          </Button>
        </>
      )}

      {error && (
        <p role="alert" className="rounded-lg bg-danger-50 px-4 py-3 text-sm text-danger-700">
          {error}
        </p>
      )}

      {result?.goal_complete && (
        <div className="confetti-container" aria-hidden="true">
          {Array.from({ length: 20 }).map((_, i) => (
            <span
              key={i}
              className="confetti-piece"
              style={{
                left: `${(i * 37) % 100}%`,
                backgroundColor: CONFETTI_COLORS[i % CONFETTI_COLORS.length],
                animationDelay: `${(i % 6) * 0.1}s`,
              }}
            />
          ))}
        </div>
      )}
    </Card>
  )
}

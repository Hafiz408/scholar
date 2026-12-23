import type { QuestionResult } from '@/types'

interface QuestionReviewProps {
  questions: Array<{ id: string; question: string; options: string[]; session_number?: number }>
  /** Selected option per question, keyed by question position. */
  answers: Record<number, number>
  results: QuestionResult[]
}

/** Marked answers with the correct option and why, after a quiz or the final test. */
export default function QuestionReview({ questions, answers, results }: QuestionReviewProps) {
  return (
    <ol className="space-y-5">
      {questions.map((q, i) => {
        const result = results.find((r) => r.question_id === q.id)
        if (!result) return null
        return (
          <li
            key={q.id}
            className={`border-l-4 pl-4 ${result.correct ? 'border-success-500' : 'border-danger-500'}`}
          >
            <p className="font-medium text-ink">
              {i + 1}. {q.question}
              {q.session_number && (
                <span className="font-normal text-ink-muted"> (Session {q.session_number})</span>
              )}
            </p>
            <p className={`mt-1 text-sm ${result.correct ? 'text-success-700' : 'text-danger-700'}`}>
              {result.correct ? 'Correct: ' : 'Your answer: '}
              {q.options[answers[i]]}
            </p>
            {!result.correct && (
              <p className="mt-0.5 text-sm text-success-700">
                Correct answer: {q.options[result.correct_index]}
              </p>
            )}
            {result.explanation && <p className="mt-1 text-sm text-ink-soft">{result.explanation}</p>}
          </li>
        )
      })}
    </ol>
  )
}

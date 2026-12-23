interface QuestionListProps {
  /** Unique per list; groups each question's radio buttons. */
  name: string
  questions: Array<{ id: string; question: string; options: string[] }>
  answers: Record<number, number>
  onAnswer: (question: number, option: number) => void
}

export default function QuestionList({ name, questions, answers, onAnswer }: QuestionListProps) {
  return (
    <div className="space-y-6">
      {questions.map((q, i) => (
        <fieldset key={q.id}>
          <legend className="font-medium text-ink">
            {i + 1}. {q.question}
          </legend>
          <div className="mt-2 space-y-1">
            {q.options.map((option, optIdx) => (
              <label
                key={optIdx}
                className="flex cursor-pointer items-start gap-3 rounded-lg px-2 py-2 text-sm text-ink-soft hover:bg-surface-subtle"
              >
                <input
                  type="radio"
                  name={`${name}-${i}`}
                  checked={answers[i] === optIdx}
                  onChange={() => onAnswer(i, optIdx)}
                  className="mt-0.5 h-4 w-4 shrink-0 accent-primary-600"
                />
                {option}
              </label>
            ))}
          </div>
        </fieldset>
      ))}
    </div>
  )
}

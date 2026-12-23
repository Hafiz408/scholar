import { useEffect, useState } from 'react'

interface Progress<Q, R> {
  questions: Q[]
  answers: Record<number, number>
  result: R | null
}

/**
 * A quiz or test in progress, with its feedback, kept through a reload of this tab.
 * Use it only in components that mount after their data has loaded, never during server rendering.
 */
export function useProgress<Q, R>(key: string) {
  const [progress, setProgress] = useState<Progress<Q, R>>(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem(key) ?? 'null')
      if (saved) return saved
    } catch {
      // Storage is blocked: everything still works, it just isn't kept.
    }
    return { questions: [], answers: {}, result: null }
  })

  useEffect(() => {
    try {
      if (!progress.questions.length) return sessionStorage.removeItem(key)
      sessionStorage.setItem(key, JSON.stringify(progress))
    } catch {
      // As above.
    }
  }, [key, progress])

  return {
    ...progress,
    begin: (questions: Q[]) => setProgress({ questions, answers: {}, result: null }),
    answer: (i: number, option: number) =>
      setProgress((p) => ({ ...p, answers: { ...p.answers, [i]: option } })),
    /** Back to the start, forgetting the saved questions. */
    reset: () => setProgress({ questions: [], answers: {}, result: null }),
    finish: (result: R) => setProgress((p) => ({ ...p, result })),
  }
}

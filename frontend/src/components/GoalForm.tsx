'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import { Button, Card, ErrorState, LinkButton, Skeleton } from '@/components/ui'
import { focusSoon } from '@/lib/focus'
import { createGoal, errorMessage } from '@/lib/api'
import { useSources } from '@/lib/hooks'

const LEVELS = ['beginner', 'intermediate', 'advanced'] as const
const DEADLINES = [7, 14, 21, 30, 60, 90]
const MAX_SESSIONS = 30 // same cap as the backend planner

export default function GoalForm() {
  const router = useRouter()
  const { data, error: loadError, mutate } = useSources()
  const sources = data?.filter((s) => s.status === 'ready')

  const [title, setTitle] = useState('')
  const [topic, setTopic] = useState('')
  const [chosen, setChosen] = useState<string[]>([])
  const [days, setDays] = useState(30)
  const [level, setLevel] = useState<string>('beginner')
  const [perWeek, setPerWeek] = useState(3)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (loadError) return <ErrorState message={errorMessage(loadError)} onRetry={() => mutate()} />
  if (!sources) return <Skeleton className="h-96 w-full max-w-xl" />
  if (sources.length === 0) {
    return (
      <Card className="max-w-xl">
        <p className="text-ink-soft">Scholar builds your plan from your own books, so add one first.</p>
        <LinkButton href="/knowledge" className="mt-4">
          Add a book
        </LinkButton>
      </Card>
    )
  }

  // With a single book there is nothing to choose.
  const sourceIds = sources.length === 1 ? [sources[0].id] : chosen
  const sessions = Math.min(Math.ceil((days / 7) * perWeek), MAX_SESSIONS)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!title.trim() || !topic.trim()) return setError('Give your goal a name and a topic.')
    if (!sourceIds.length) return setError('Choose at least one book to study from.')
    setSubmitting(true)
    setError(null)
    try {
      const { goal_id } = await createGoal({
        title,
        topic,
        source_ids: sourceIds,
        deadline_days: days,
        level,
        sessions_per_week: perWeek,
      })
      router.push(`/goals/${goal_id}`)
    } catch (err) {
      setError(errorMessage(err))
      setSubmitting(false)
      focusSoon('create-goal')
    }
  }

  return (
    <Card className="max-w-xl">
      <form onSubmit={handleSubmit} className="space-y-6">
        <div>
          <label htmlFor="goal-title" className="mb-1 block text-sm font-medium text-ink">
            Name your goal
          </label>
          <input id="goal-title" required maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Pass my biology exam" className="field" />
        </div>

        <div>
          <label htmlFor="goal-topic" className="mb-1 block text-sm font-medium text-ink">
            What do you want to learn?
          </label>
          <input id="goal-topic" required maxLength={200} value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="Cell structure and function" className="field" />
        </div>

        <fieldset>
          <legend className="mb-1 text-sm font-medium text-ink">Study from</legend>
          <div className="max-h-56 space-y-1 overflow-y-auto">
            {sources.map((source) => (
              <label key={source.id} className="flex cursor-pointer items-start gap-3 rounded-lg px-2 py-2 text-sm text-ink-soft hover:bg-surface-subtle">
                <input
                  type="checkbox"
                  checked={sourceIds.includes(source.id)}
                  disabled={sources.length === 1}
                  onChange={(e) =>
                    setChosen((prev) => (e.target.checked ? [...prev, source.id] : prev.filter((id) => id !== source.id)))
                  }
                  className="mt-0.5 h-4 w-4 shrink-0 accent-primary-600"
                />
                <span className="min-w-0 break-words">{source.title}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend className="mb-1 text-sm font-medium text-ink">How much do you know already?</legend>
          <div className="flex flex-wrap gap-x-5">
            {LEVELS.map((l) => (
              <label key={l} className="flex cursor-pointer items-center gap-2 py-2 text-sm capitalize text-ink-soft">
                <input type="radio" name="level" checked={level === l} onChange={() => setLevel(l)} className="h-4 w-4 accent-primary-600" />
                {l}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="goal-days" className="mb-1 block text-sm font-medium text-ink">
              Finish within
            </label>
            <select id="goal-days" value={days} onChange={(e) => setDays(Number(e.target.value))} className="field">
              {DEADLINES.map((d) => (
                <option key={d} value={d}>
                  {d} days
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="goal-pace" className="mb-1 block text-sm font-medium text-ink">
              Sessions per week
            </label>
            <select id="goal-pace" value={perWeek} onChange={(e) => setPerWeek(Number(e.target.value))} className="field">
              {[1, 2, 3, 4, 5, 6, 7].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </div>
        </div>
        <p className="text-sm text-ink-muted">
          Up to {sessions} session{sessions === 1 ? '' : 's'}, 30 to 90 minutes each. Short books get fewer.
        </p>

        {error && <ErrorState message={error} />}

        <p role="status" className="sr-only">
          {submitting ? 'Building your plan' : ''}
        </p>
        <Button id="create-goal" type="submit" disabled={submitting}>
          {submitting ? 'Building your plan, about 10 seconds…' : 'Create study plan'}
        </Button>
      </form>
    </Card>
  )
}

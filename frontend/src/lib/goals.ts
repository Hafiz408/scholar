import type { GoalSummary, StudyGoal } from '@/types'

const DAY_MS = 86_400_000

/** e.g. "Due 30 Dec, 7 days left" */
export function dueLabel(goal: Pick<GoalSummary | StudyGoal, 'created_at' | 'deadline_days'>): string {
  if (!goal.created_at) return ''
  const due = new Date(new Date(goal.created_at).getTime() + goal.deadline_days * DAY_MS)
  const days = Math.ceil((due.getTime() - Date.now()) / DAY_MS)
  const date = due.toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
  if (days < 0) return `Was due ${date}`
  if (days === 0) return 'Due today'
  return `Due ${date}, ${days} day${days === 1 ? '' : 's'} left`
}

/** What the student does next on a goal. */
export function nextStep(goal: GoalSummary): string {
  if (goal.status === 'complete') return 'Completed'
  if (goal.completed_sessions >= goal.total_sessions) return 'Final test'
  return `Session ${goal.completed_sessions + 1} of ${goal.total_sessions}`
}

'use client'

import { useCallback, useEffect, useState } from 'react'
import { useParams, useRouter } from 'next/navigation'
import { mutate } from 'swr'
import { dueLabel } from '@/lib/goals'
import { deleteGoal, errorMessage, getGoalPlan } from '@/lib/api'
import StudyPlan from '@/components/StudyPlan'
import TestPanel from '@/components/TestPanel'
import NotionExportButton from '@/components/NotionExportButton'
import {
  Button,
  Card,
  ErrorState,
  PageHeader,
  ProgressRing,
  Skeleton,
} from '@/components/ui'
import type { StudyPlan as StudyPlanType } from '@/types'

// ─── Progress summary card ────────────────────────────────────────────────────

interface ProgressSummaryProps {
  completed: number
  total: number
  avgQuizScore: number | null
  goalComplete: boolean
}

function ProgressSummary({ completed, total, avgQuizScore, goalComplete }: ProgressSummaryProps) {
  const progress = total > 0 ? Math.round((completed / total) * 100) : 0
  const isComplete = total > 0 && completed === total

  const ringLabel = goalComplete ? (
    <span className="text-success-600 text-base leading-none">✓</span>
  ) : (
    `${progress}%`
  )

  return (
    <Card className="flex flex-wrap items-center gap-6 sm:gap-8">
      {/* Ring */}
      <ProgressRing
        value={progress}
        size={88}
        strokeWidth={8}
        label={ringLabel}
      />

      {/* Stat group */}
      <div className="flex flex-col gap-1">
        <p className="text-sm font-medium text-ink-muted uppercase tracking-wide text-[0.7rem]">
          Sessions
        </p>
        <p className="font-serif text-2xl font-semibold text-ink leading-none">
          {completed}
          <span className="text-base text-ink-muted font-sans font-normal"> / {total}</span>
        </p>
        <p className="text-sm text-ink-soft">
          {goalComplete ? 'Goal complete' : isComplete ? 'Final test is next' : `${total - completed} remaining`}
        </p>
      </div>

      {/* Average quiz score — only when at least one session has a score */}
      {avgQuizScore !== null && (
        <div className="flex flex-col gap-1 sm:border-l sm:border-surface-border sm:pl-8">
          <p className="text-sm font-medium text-ink-muted uppercase tracking-wide text-[0.7rem]">
            Avg. Quiz Score
          </p>
          <p className="font-serif text-2xl font-semibold text-ink leading-none">
            {avgQuizScore}%
          </p>
          <p className="text-sm text-ink-soft">across completed sessions</p>
        </div>
      )}
    </Card>
  )
}

// ─── Loading skeleton ─────────────────────────────────────────────────────────

function DetailSkeleton() {
  return (
    <div className="page max-w-2xl space-y-6">
      {/* Header skeleton */}
      <div className="space-y-3 mb-8">
        <Skeleton className="h-4 w-28" />
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-40" />
      </div>
      {/* Progress summary skeleton */}
      <Card className="flex items-center gap-6">
        <Skeleton className="h-[88px] w-[88px] rounded-full" />
        <div className="flex-1 space-y-2">
          <Skeleton className="h-3 w-20" />
          <Skeleton className="h-6 w-32" />
          <Skeleton className="h-4 w-24" />
        </div>
      </Card>
      {/* Session list skeleton */}
      <div className="space-y-3 mt-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-16 w-full rounded-xl" />
        ))}
      </div>
    </div>
  )
}

// ─── Page ──────────────────────────────────────────────────────────────────────

export default function GoalDetailPage() {
  const { id: goalId } = useParams<{ id: string }>()
  const router = useRouter()

  const [plan, setPlan] = useState<StudyPlanType | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(() => {
    getGoalPlan(goalId)
      .then((loaded) => {
        setPlan(loaded)
        setError(null)
      })
      .catch((err) => setError(errorMessage(err)))
  }, [goalId])
  useEffect(refresh, [refresh])

  async function handleDelete() {
    if (!window.confirm('Delete this goal with its notes, quiz scores and chats? This cannot be undone.')) return
    try {
      await deleteGoal(goalId)
      await mutate('goals')
      router.push('/goals')
    } catch (err) {
      window.alert(errorMessage(err))
    }
  }

  // ── Error ──
  if (error) {
    return (
      <div className="page max-w-2xl">
        <PageHeader title="Goal" />
        <ErrorState message={error} onRetry={refresh} back={{ href: '/goals', label: 'All goals' }} />
      </div>
    )
  }

  // ── Loading ──
  if (!plan) {
    return <DetailSkeleton />
  }

  // ── Derived values ──
  const planned = plan.sessions.filter((s) => !s.followup_for) // follow-ups are optional
  const completed = planned.filter((s) => s.status === 'complete').length
  const total = planned.length
  const allSessionsComplete =
    total > 0 && completed === total

  // Average quiz score: only sessions that are complete AND have a quiz_score
  const scoredSessions = plan.sessions.filter(
    (s) => s.status === 'complete' && s.quiz_score != null
  )
  const avgQuizScore =
    scoredSessions.length > 0
      ? Math.round(
          (scoredSessions.reduce((sum, s) => sum + (s.quiz_score ?? 0), 0) /
            scoredSessions.length) *
            100
        )
      : null

  return (
    <div className="page max-w-2xl">
      {/* ── Page header ── */}
      <PageHeader
        title={plan.goal.title}
        subtitle={plan.goal.status === 'complete' ? plan.goal.topic : `${plan.goal.topic} · ${dueLabel(plan.goal)}`}
        breadcrumbs={[
          { label: 'Goals', href: '/goals' },
          { label: plan.goal.title },
        ]}
        actions={
          <Button variant="ghost" size="sm" onClick={handleDelete}>
            Delete goal
          </Button>
        }
      />

      {/* ── Overall progress summary ── */}
      <ProgressSummary
        completed={completed}
        total={total}
        avgQuizScore={avgQuizScore}
        goalComplete={plan.goal.status === 'complete'}
      />

      {/* ── Study sessions ── */}
      <section className="mt-8">
        <h2 className="mb-4 font-serif text-lg font-semibold text-ink">
          Study sessions
        </h2>
        <StudyPlan sessions={plan.sessions} />
      </section>

      {/* ── Notion export ── */}
      <div className="mt-6">
        <NotionExportButton
          goalId={goalId}
          initialNotionUrl={plan.goal.notion_page_url}
        />
      </div>

      {/* ── Final test (shown only when all sessions are complete) ── */}
      {allSessionsComplete && (
        <div className="mt-6">
          <TestPanel
            goalId={goalId}
            goalComplete={plan.goal.status === 'complete'}
            sessions={plan.sessions}
            onCompleted={refresh}
          />
        </div>
      )}
    </div>
  )
}

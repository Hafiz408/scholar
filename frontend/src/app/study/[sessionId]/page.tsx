'use client'

import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'next/navigation'
import { focusSoon } from '@/lib/focus'
import { errorMessage, getSession } from '@/lib/api'
import type { StudySession } from '@/types'
import SessionNotes from '@/components/SessionNotes'
import ChatPanel from '@/components/ChatPanel'
import QuizPanel from '@/components/QuizPanel'
import AdaptiveAlert from '@/components/AdaptiveAlert'
import PageHeader from '@/components/ui/PageHeader'
import Card from '@/components/ui/Card'
import Button from '@/components/ui/Button'
import Badge from '@/components/ui/Badge'
import ErrorState from '@/components/ui/ErrorState'
import Skeleton from '@/components/ui/Skeleton'

type Mode = 'study' | 'quiz'

const STATUS_TONE = {
  pending: 'neutral',
  in_progress: 'info',
  complete: 'success',
} as const

export default function StudySessionPage() {
  const { sessionId } = useParams<{ sessionId: string }>()
  const [session, setSession] = useState<StudySession | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [mode, setMode] = useState<Mode>('study')
  // Small screens show one pane at a time.
  const [pane, setPane] = useState<'notes' | 'chat'>('notes')
  // undefined = not triggered, null = triggered with no session data
  const [followupSession, setFollowupSession] = useState<StudySession | null | undefined>(undefined)

  const refresh = useCallback(() => {
    getSession(sessionId)
      .then((loaded) => {
        setSession(loaded)
        setLoadError(null)
      })
      .catch((err) => setLoadError(errorMessage(err)))
  }, [sessionId])
  useEffect(refresh, [refresh])

  // ── Error state ──────────────────────────────────────────────────────────────
  if (loadError) {
    return (
      <div className="page max-w-3xl">
        <PageHeader title="Study session" />
        <ErrorState message={loadError} onRetry={refresh} back={{ href: '/goals', label: 'All goals' }} />
      </div>
    )
  }

  // ── Loading skeleton ─────────────────────────────────────────────────────────
  if (!session) {
    return (
      <div className="flex h-full flex-col px-6 py-6">
        {/* Header skeleton */}
        <div className="mb-8 space-y-3">
          <div className="flex gap-2">
            <Skeleton className="h-3.5 w-16" />
            <Skeleton className="h-3.5 w-3" />
            <Skeleton className="h-3.5 w-24" />
            <Skeleton className="h-3.5 w-3" />
            <Skeleton className="h-3.5 w-20" />
          </div>
          <Skeleton className="h-9 w-80" />
          <Skeleton className="h-4 w-56" />
        </div>
        {/* Two-pane skeleton */}
        <div className="grid flex-1 grid-cols-1 gap-4 lg:grid-cols-2">
          <Card className="flex flex-col gap-3 p-5">
            <Skeleton className="h-5 w-24" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-5/6" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-4 w-full" />
          </Card>
          <Card className="flex flex-col gap-3 p-5">
            <Skeleton className="h-5 w-16" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-4/5" />
          </Card>
        </div>
      </div>
    )
  }

  // ── Derived values ───────────────────────────────────────────────────────────
  const needsReview = session.status === 'complete' && (session.quiz_score ?? 1) < 0.65
  const statusTone = needsReview ? 'warning' : STATUS_TONE[session.status] ?? 'neutral'
  const statusLabel =
    session.status === 'in_progress'
      ? 'In progress'
      : session.status === 'complete'
      ? needsReview ? 'Needs review' : 'Complete'
      : 'New'

  const quizScoreLabel =
    session.quiz_score !== undefined && session.quiz_score !== null
      ? `Quiz: ${Math.round(session.quiz_score * 100)}%`
      : null

  // ── Actions slot for PageHeader ──────────────────────────────────────────────
  const headerActions = (
    <>
      {mode === 'study' && (
        <Button
          variant="primary"
          size="sm"
          id="take-quiz"
          onClick={() => {
            setMode('quiz')
            focusSoon('back-to-session')
          }}
          disabled={!session.notes_markdown}
          title={session.notes_markdown ? undefined : 'Available once your notes are ready'}
        >
          {session.status === 'complete' ? 'Retake quiz' : 'Take quiz'}
        </Button>
      )}
    </>
  )

  // ── Shared page wrapper ──────────────────────────────────────────────────────
  return (
    // The minimum height lets short screens, such as a phone on its side, scroll the page.
    <div className="flex h-full min-h-[34rem] flex-col">
      {/* ── Scrollable header + content area ──────────────────────────────── */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden px-4 pt-4 md:px-6 md:pt-6">
        {/* Header */}
        <div className="shrink-0">
          <PageHeader
            title={session.title}
            breadcrumbs={[
              { label: 'Goals', href: '/goals' },
              { label: 'Study plan', href: `/goals/${session.goal_id}` },
              { label: `${session.followup_for ? 'Practice for session' : 'Session'} ${session.session_number}` },
            ]}
            actions={
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={statusTone}>{statusLabel}</Badge>
                {quizScoreLabel && (
                  <Badge tone={session.quiz_score! >= 0.65 ? 'success' : 'warning'}>
                    {quizScoreLabel}
                  </Badge>
                )}
                {headerActions}
              </div>
            }
          />
        </div>

        {/* AdaptiveAlert — shown when a follow-up session was triggered */}
        {followupSession !== undefined && (
          <div className="mb-4 shrink-0">
            <AdaptiveAlert
              session={followupSession}
              onDismiss={() => setFollowupSession(undefined)}
            />
          </div>
        )}

        {/* ── STUDY MODE: two-pane split ─────────────────────────────────── */}
        {mode === 'study' && (
          <div className="mb-3 grid shrink-0 grid-cols-2 gap-1 rounded-xl bg-surface-ring/50 p-1 lg:hidden">
            {(['notes', 'chat'] as const).map((p) => (
              <button
                key={p}
                type="button"
                aria-pressed={pane === p}
                onClick={() => setPane(p)}
                className={`rounded-lg py-2 text-sm font-medium ${pane === p ? 'bg-surface-card text-ink shadow-soft' : 'text-ink-soft'}`}
              >
                {p === 'notes' ? 'Notes' : 'Ask Scholar'}
              </button>
            ))}
          </div>
        )}

        {/* Hidden rather than unmounted, so chat and quiz answers survive switching */}
          <div className={mode === 'study' ? 'grid min-h-0 flex-1 grid-cols-1 gap-4 pb-6 lg:grid-cols-2' : 'hidden'}>
            {/* Left pane — Notes */}
            <Card className={`flex min-h-0 flex-col overflow-hidden p-0 ${pane === 'notes' ? '' : 'max-lg:hidden'}`}>
              {/* Pane header */}
              <div className="flex shrink-0 items-center justify-between border-b border-surface-border px-5 py-3 max-lg:hidden">
                <h2 className="font-serif text-base font-semibold text-ink">
                  Notes
                </h2>
                {session.estimated_minutes && (
                  <span className="text-xs text-ink-muted">
                    ~{session.estimated_minutes} min
                  </span>
                )}
              </div>
              {/* Scrollable notes body */}
              <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4" tabIndex={0} role="region" aria-label="Session notes">
                <SessionNotes
                  sessionId={sessionId}
                  initialNotes={session.notes_markdown ?? null}
                  onReady={refresh}
                />
              </div>
            </Card>

            {/* Right pane — Chat */}
            <Card className={`flex min-h-0 flex-col overflow-hidden p-0 ${pane === 'chat' ? '' : 'max-lg:hidden'}`}>
              {/* Pane header */}
              <div className="flex shrink-0 items-center border-b border-surface-border px-5 py-3 max-lg:hidden">
                <h2 className="font-serif text-base font-semibold text-ink">
                  Ask Scholar
                </h2>
              </div>
              {/* Chat fills remaining height */}
              <div className="min-h-0 flex-1 overflow-hidden px-4 py-3">
                <ChatPanel sessionId={sessionId} />
              </div>
            </Card>
          </div>

        {/* ── QUIZ MODE: full-width takeover ─────────────────────────────── */}
          <div className={mode === 'quiz' ? 'flex min-h-0 flex-1 flex-col pb-6' : 'hidden'}>
            {/* Back affordance */}
            <div className="mb-4 shrink-0">
              <Button
                variant="ghost"
                size="sm"
                id="back-to-session"
                onClick={() => {
                  setMode('study')
                  focusSoon('take-quiz')
                }}
                className="gap-1.5"
              >
                <svg
                  aria-hidden
                  xmlns="http://www.w3.org/2000/svg"
                  viewBox="0 0 16 16"
                  fill="currentColor"
                  className="h-4 w-4"
                >
                  <path
                    fillRule="evenodd"
                    d="M9.78 4.22a.75.75 0 0 1 0 1.06L7.06 8l2.72 2.72a.75.75 0 1 1-1.06 1.06l-3.25-3.25a.75.75 0 0 1 0-1.06l3.25-3.25a.75.75 0 0 1 1.06 0Z"
                    clipRule="evenodd"
                  />
                </svg>
                Back to session
              </Button>
            </div>

            {/* Quiz card — full width, scrollable */}
            <Card className="min-h-0 flex-1 overflow-y-auto p-4 md:p-6">
              <QuizPanel
                sessionId={sessionId}
                goalId={session.goal_id}
                bestScore={session.quiz_score}
                onCompleted={refresh}
                onFollowupAdded={(s) => setFollowupSession(s ?? null)}
              />
            </Card>
          </div>
      </div>
    </div>
  )
}

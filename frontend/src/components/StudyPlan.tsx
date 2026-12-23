import Link from 'next/link'
import { Badge, Card } from '@/components/ui'
import type { StudySession } from '@/types'

/** The ordered sessions of a goal. A session unlocks once the planned one before it is complete. */
export default function StudyPlan({ sessions }: { sessions: StudySession[] }) {
  return (
    <ol className="space-y-3">
      {sessions.map((session, i) => {
        // Follow-ups are optional practice: never locked, and never in the way.
        const previous = sessions.slice(0, i).findLast((s) => !s.followup_for)
        const locked =
          session.status === 'pending' &&
          !session.followup_for &&
          previous !== undefined &&
          previous.status !== 'complete'
        const score = session.quiz_score

        const card = (
          <Card
            interactive={!locked}
            className={`flex items-start gap-4 p-4 ${locked ? 'bg-surface-subtle shadow-none' : ''}`}
          >
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary-50 text-sm font-semibold text-primary-700">
              {session.followup_for ? '+' : session.session_number}
            </span>
            <div className="min-w-0 flex-1">
              <h3 className="font-medium text-ink">{session.title}</h3>
              <p className="mt-0.5 text-sm text-ink-soft">{session.topic}</p>
              <p className="mt-1 text-xs text-ink-muted">
                About {session.estimated_minutes} min
                {session.followup_for && ' · Optional practice'}
                {locked && ` · Opens after session ${previous?.session_number}`}
              </p>
            </div>
            <div className="flex shrink-0 flex-col items-end gap-1">
              {locked && <Badge tone="neutral">Locked</Badge>}
              {!locked && session.status === 'pending' && <Badge tone="info">Start</Badge>}
              {session.status === 'in_progress' && <Badge tone="info">In progress</Badge>}
              {session.status === 'complete' && (
                <Badge tone={score != null && score < 0.65 ? 'warning' : 'success'}>
                  {score == null ? 'Complete' : `${score < 0.65 ? 'Review' : 'Passed'}: ${Math.round(score * 100)}%`}
                </Badge>
              )}
            </div>
          </Card>
        )

        return (
          <li key={session.id}>
            {locked ? (
              card
            ) : (
              <Link href={`/study/${session.id}`} className="block rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-400">
                {card}
              </Link>
            )}
          </li>
        )
      })}
    </ol>
  )
}

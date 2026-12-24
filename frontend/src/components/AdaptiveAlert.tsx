'use client'

import Link from 'next/link'
import { focusSoon } from '@/lib/focus'
import type { StudySession } from '@/types'

interface AdaptiveAlertProps {
  session: StudySession | null
  onDismiss: () => void
}

export default function AdaptiveAlert({ session, onDismiss }: AdaptiveAlertProps) {
  return (
    <div className="bg-amber-50 border border-amber-300 rounded-lg px-4 py-3 flex items-start justify-between gap-3">
      <div>
        <p className="text-amber-800 font-medium text-sm">Optional practice added</p>
        {session && (
          <p className="text-amber-700 text-sm mt-0.5">
            &quot;{session.title}&quot; is in your study plan if you want more practice on what you missed.{' '}
            <Link href={`/study/${session.id}`} className="font-medium underline">Open it</Link>
          </p>
        )}
        {!session && (
          <p className="text-amber-700 text-sm mt-0.5">
            A follow-up session has been added to your study plan.
          </p>
        )}
      </div>
      <button
        onClick={() => {
          onDismiss()
          focusSoon('main')
        }}
        className="-mr-2 px-2 py-1 text-amber-600 hover:text-amber-800 text-lg leading-none flex-shrink-0 mt-0.5"
        aria-label="Dismiss"
      >
        &times;
      </button>
    </div>
  )
}

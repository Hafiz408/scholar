'use client'

import { useGoals, useSources } from '@/lib/hooks'
import LinkButton from '@/components/ui/LinkButton'
import EmptyState from '@/components/ui/EmptyState'

import IntroBanner from '@/components/home/IntroBanner'
import QuickActions from '@/components/home/QuickActions'
import ActiveGoals from '@/components/home/ActiveGoals'
import StatsStrip from '@/components/home/StatsStrip'

/**
 * Scholar Home page — "Hybrid Dashboard"
 *
 * Layout (top → bottom):
 *   1. Dismissible intro banner (newcomers only)
 *   2. Greeting + quick-action buttons
 *   3. Active goals summary (up to 4, with skeletons + empty state)
 *   4. Stats strip (indexed sources / goals / super threads)
 *
 * Overall empty state: when there are no goals AND no sources, a centred
 * EmptyState replaces sections 3–4 and prompts the user to upload their
 * first source. The banner still renders above it.
 */
export default function Home() {
  const { data: goalsData } = useGoals()
  const { data: sourcesData } = useSources()

  // Only when both really loaded and are empty; a failed load is not an empty workspace.
  const isEmptyWorkspace = goalsData?.length === 0 && sourcesData?.length === 0

  return (
    <div className="page max-w-5xl">
      <title>Scholar</title>
      {/* ── 1. Dismissible intro banner ─────────────────────────────────────── */}
      <IntroBanner />

      {/* ── 2. Greeting + quick actions ─────────────────────────────────────── */}
      <QuickActions greeting="Welcome to Scholar" />

      {/* ── Overall empty state ─────────────────────────────────────────────── */}
      {isEmptyWorkspace ? (
        <EmptyState
          icon="📖"
          title="Start by adding a book"
          description="Add a PDF or a web page. Scholar turns it into a study plan with notes, quizzes and a chat that answers from your book."
          className="mt-4"
        >
          <LinkButton href="/knowledge">Add your first book</LinkButton>
        </EmptyState>
      ) : (
        <>
          {/* ── 3. Active goals summary ───────────────────────────────────────── */}
          <ActiveGoals />

          {/* ── 4. Stats strip ────────────────────────────────────────────────── */}
          <StatsStrip />
        </>
      )}
    </div>
  )
}

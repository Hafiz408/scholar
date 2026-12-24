'use client'

import { Button, Skeleton } from '@/components/ui'
import type { SuperThreadSummary } from '@/types'

interface ThreadRailProps {
  threads: SuperThreadSummary[]
  isLoading: boolean
  activeThreadId: string
  onNewChat: () => void
  onSelectThread: (threadId: string) => void
  onDeleteThread: (threadId: string) => void
  failed: boolean
  /** On small screens the list covers the chat while open. */
  open: boolean
  onClose: () => void
}

/** Format a UTC ISO timestamp to a short relative or absolute label. */
function formatRelative(isoString: string): string {
  const now = Date.now()
  const then = new Date(isoString).getTime()
  if (isNaN(then)) return ''
  const diffMs = now - then
  const diffMins = Math.floor(diffMs / 60_000)
  if (diffMins < 1) return 'Just now'
  if (diffMins < 60) return `${diffMins}m ago`
  const diffHours = Math.floor(diffMins / 60)
  if (diffHours < 24) return `${diffHours}h ago`
  const diffDays = Math.floor(diffHours / 24)
  if (diffDays < 7) return `${diffDays}d ago`
  return new Date(isoString).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

export default function ThreadRail({
  threads,
  isLoading,
  activeThreadId,
  onNewChat,
  onSelectThread,
  onDeleteThread,
  failed,
  open,
  onClose,
}: ThreadRailProps) {
  return (
    <aside
      aria-label="Conversations"
      onKeyDown={(e) => e.key === 'Escape' && onClose()}
      className={`${open ? 'flex' : 'hidden'} absolute inset-0 z-10 flex-col bg-surface-subtle md:static md:flex md:w-64 md:shrink-0 md:border-r md:border-surface-border`}
    >
      {/* New chat button */}
      <div className="flex shrink-0 gap-2 p-3">
        <Button
          variant="secondary"
          size="sm"
          className="w-full justify-start gap-2"
          id="new-chat"
          key={open ? 'open' : 'closed'}
          autoFocus={open} // the list covers the chat on phones, so focus moves into it
          onClick={() => {
            onNewChat()
            onClose()
          }}
        >
          <span className="text-base leading-none" aria-hidden>＋</span>
          New chat
        </Button>
        <Button variant="ghost" size="sm" className="md:hidden" onClick={onClose}>
          Close
        </Button>
      </div>

      {/* Divider */}
      <div className="flex-shrink-0 border-t border-surface-border" />

      {/* Thread list — scrollable */}
      <div className="flex-1 overflow-y-auto py-2">
        {isLoading ? (
          <div className="space-y-2 px-3 pt-1">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="space-y-1.5">
                <Skeleton className="h-3.5 w-full" />
                <Skeleton className="h-3 w-2/3" />
              </div>
            ))}
          </div>
        ) : failed ? (
          <p role="alert" className="px-4 py-6 text-center text-xs text-danger-700">
            Your conversations could not be loaded.
          </p>
        ) : threads.length === 0 ? (
          <p className="px-4 py-6 text-center text-xs text-ink-muted">
            No conversations yet.
          </p>
        ) : (
          <ul className="space-y-0.5 px-2">
            {threads.map((thread) => {
              const isActive = thread.thread_id === activeThreadId
              return (
                <li key={thread.thread_id} className="flex items-center">
                  <button
                    onClick={() => {
                      onSelectThread(thread.thread_id)
                      onClose()
                    }}
                    aria-current={isActive || undefined}
                    className={[
                      'group min-w-0 flex-1 rounded-xl px-3 py-2.5 text-left transition-colors',
                      isActive
                        ? 'bg-primary-100 text-ink'
                        : 'text-ink-soft hover:bg-surface-card hover:text-ink',
                    ].join(' ')}
                  >
                    <p
                      className={[
                        'truncate text-sm font-medium leading-snug',
                        isActive ? 'text-primary-700' : '',
                      ].join(' ')}
                    >
                      {thread.title?.trim() || 'Untitled'}
                    </p>
                    <p className={`mt-0.5 text-xs ${isActive ? 'text-ink-soft' : 'text-ink-muted'}`}>
                      {formatRelative(thread.updated_at)}
                      {thread.message_count > 0 && (
                        <> · {thread.message_count} question{thread.message_count !== 1 ? 's' : ''}</>
                      )}
                    </p>
                  </button>
                  <button
                    onClick={() => onDeleteThread(thread.thread_id)}
                    aria-label={`Delete conversation: ${thread.title?.trim() || 'Untitled'}`}
                    className="shrink-0 rounded-lg p-2 text-ink-muted hover:bg-danger-50 hover:text-danger-700"
                  >
                    <span aria-hidden>✕</span>
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </aside>
  )
}

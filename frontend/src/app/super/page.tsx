'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { mutate } from 'swr'
import { streamSuperChat } from '@/lib/sse'
import { deleteSuperThread, errorMessage, followConversation, withoutPending, getSuperThread } from '@/lib/api'
import { focusSoon } from '@/lib/focus'
import { useSuperThreads, useSources } from '@/lib/hooks'
import { Button } from '@/components/ui'
import ThreadRail from '@/components/super/ThreadRail'
import MessageBubble from '@/components/MessageBubble'
import type { ChatMessage } from '@/types'

// ─── Helpers ──────────────────────────────────────────────────────────────────

function freshThreadId(): string {
  return crypto.randomUUID()
}

// ─── Page ─────────────────────────────────────────────────────────────────────

export default function SuperPage() {
  // On first mount we start a brand-new thread (the rail shows all past history).
  const [activeThreadId, setActiveThreadId] = useState<string>(() => freshThreadId())

  // Local in-memory conversation for the active thread.
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [isStreaming, setIsStreaming] = useState(false)
  const [pending, setPending] = useState(false) // an answer from an earlier visit; it doesn't block a new question
  const [status, setStatus] = useState('') // announced to screen readers

  const cancelRef = useRef<(() => void) | null>(null)
  const listRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // ── Data hooks ──────────────────────────────────────────────────────────────

  const { data: threadList = [], isLoading: threadsLoading, error: threadsError } = useSuperThreads()
  const [railOpen, setRailOpen] = useState(false) // small screens only

  // ── Source count (optional header badge) ────────────────────────────────────
  const { data: sources = [], isLoading: sourcesLoading, error: sourcesError } = useSources()
  const readySourceCount = sources.filter((s) => s.status === 'ready').length

  // ── Auto-scroll ──────────────────────────────────────────────────────────────
  useEffect(() => {
    listRef.current?.scrollTo(0, listRef.current.scrollHeight)
  }, [messages])

  // ── SSE cleanup on unmount ───────────────────────────────────────────────────
  useEffect(() => {
    return () => {
      cancelRef.current?.()
    }
  }, [])

  // ── Handlers ─────────────────────────────────────────────────────────────────

  const handleNewChat = useCallback(() => {
    setStatus('')
    cancelRef.current?.()
    cancelRef.current = null
    setIsStreaming(false)
    setPending(false)
    setMessages([])
    setInput('')
    setActiveThreadId(freshThreadId())
  }, [])

  const handleSelectThread = useCallback(
    (threadId: string) => {
      if (threadId === activeThreadId) return
      cancelRef.current?.()
      cancelRef.current = null
      setIsStreaming(false)
      setPending(false)
      setMessages([])
      setInput('')
      setActiveThreadId(threadId)
      cancelRef.current = followConversation(
        () => getSuperThread(threadId).then((thread) => thread.messages),
        (loaded, pending) => {
          setMessages(pending ? [...loaded, { role: 'assistant', content: '', citations: [] }] : loaded)
          setPending(pending)
        },
        () => {
          setStatus('This conversation could not be loaded')
          setActiveThreadId(freshThreadId()) // so choosing it again retries
          setMessages([
            {
              role: 'assistant',
              content: '_This conversation could not be loaded. Please try again._',
              citations: [],
            },
          ])
        }
      )
    },
    [activeThreadId]
  )

  async function handleDeleteThread(threadId: string) {
    if (!window.confirm("Delete this conversation? This can't be undone.")) return
    try {
      await deleteSuperThread(threadId)
      if (threadId === activeThreadId) handleNewChat()
      focusSoon('new-chat')
      mutate('super-threads')
    } catch (err) {
      window.alert(errorMessage(err))
    }
  }

  const handleSend = useCallback(() => {
    const msg = input.trim()
    if (!msg || isStreaming) return
    cancelRef.current?.() // stop loading history, or it would replace this turn
    setPending(false)

    setInput('')
    if (textareaRef.current) textareaRef.current.style.height = 'auto'
    setIsStreaming(true)
    setStatus('Scholar is answering')
    textareaRef.current?.focus()

    // Optimistically append user + empty assistant bubbles.
    setMessages((prev) => [
      ...withoutPending(prev),
      { role: 'user', content: msg, citations: [] },
      { role: 'assistant', content: '', citations: [] },
    ])

    const cancel = streamSuperChat(
      msg,
      activeThreadId,
      // onToken — append to last assistant bubble
      (token) => {
        setMessages((prev) => {
          const updated = [...prev]
          const last = updated[updated.length - 1]
          if (last?.role === 'assistant') {
            updated[updated.length - 1] = {
              ...last,
              content: last.content + token,
            }
          }
          return updated
        })
      },
      // onCitations — set on last assistant bubble
      (chunks) => {
        setMessages((prev) => {
          const updated = [...prev]
          const last = updated[updated.length - 1]
          if (last?.role === 'assistant') {
            updated[updated.length - 1] = { ...last, citations: chunks }
          }
          return updated
        })
      },
      // onDone — stop streaming, revalidate rail so new/updated thread shows up
      () => {
        setIsStreaming(false)
        setStatus('Answer ready')
        mutate('super-threads')
      },
      // onError
      (errMsg) => {
        setMessages((prev) => {
          const updated = [...prev]
          const last = updated[updated.length - 1]
          if (last?.role === 'assistant') {
            updated[updated.length - 1] = {
              ...last,
              content: [last.content, `_${errMsg}_`].filter(Boolean).join('\n\n'),
            }
          }
          return updated
        })
        setInput(msg) // so the question needn't be typed again
        setStatus(`The answer failed. ${errMsg}`)
        mutate('super-threads')
        setIsStreaming(false)
      }
    )

    cancelRef.current = cancel
  }, [input, isStreaming, activeThreadId])

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
        e.preventDefault()
        handleSend()
      }
    },
    [handleSend]
  )

  // ─── Sorted threads — newest-first (API returns them in order, but be safe) ──
  const sortedThreads = [...threadList].sort(
    (a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
  )

  // ─── Streaming indicator on the last assistant bubble ────────────────────────
  const lastMessageIsStreaming =
    (isStreaming || pending) &&
    messages.length > 0 &&
    messages[messages.length - 1].role === 'assistant'

  return (
    // Full-height two-pane layout; the main <main> in layout is overflow-auto,
    // so we set this container to fill the viewport height.
    <div className="relative flex h-full overflow-hidden">
      <title>Super Agent · Scholar</title>
      {/* ── Thread rail (left) ─────────────────────────────────────────────── */}
      <ThreadRail
        threads={sortedThreads}
        isLoading={threadsLoading}
        failed={Boolean(threadsError)}
        open={railOpen}
        onClose={() => {
          if (railOpen) focusSoon('open-chats')
          setRailOpen(false)
        }}
        onDeleteThread={handleDeleteThread}
        activeThreadId={activeThreadId}
        onNewChat={handleNewChat}
        onSelectThread={handleSelectThread}
      />

      {/* ── Conversation pane (right) ──────────────────────────────────────── */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden" inert={railOpen}>
        {/* Header */}
        <header className="flex flex-shrink-0 items-center justify-between border-b border-surface-border bg-surface-card px-4 py-3 shadow-soft md:px-6 md:py-4">
          <Button variant="secondary" size="sm" id="open-chats" className="mr-3 md:hidden" onClick={() => setRailOpen(true)}>
            Chats
          </Button>
          <div className="min-w-0 flex-1">
            <h1 className="font-serif text-xl font-semibold tracking-tight text-ink md:text-2xl">
              Super Agent
            </h1>
            <p className="mt-0.5 text-xs text-ink-muted">
              Ask one question across all your books
            </p>
          </div>
          {readySourceCount > 0 && (
            <span className="hidden items-center gap-1.5 rounded-full border border-success-500/20 md:inline-flex bg-success-50 px-3 py-1 text-xs font-medium text-success-700">
              <span className="h-1.5 w-1.5 rounded-full bg-success-500" aria-hidden />
              {readySourceCount} book{readySourceCount !== 1 ? 's' : ''} ready
            </span>
          )}
        </header>

        {/* Messages area */}
        <div ref={listRef} className="flex-1 overflow-y-auto px-4 py-6 md:px-6" tabIndex={0} role="region" aria-label="Conversation">
          {messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <div className="mb-4 text-5xl" aria-hidden>
                ✦
              </div>
              <h2 className="font-serif text-xl font-semibold text-ink">
                What would you like to explore?
              </h2>
              <p className="mt-2 max-w-sm text-sm text-ink-muted">
                {readySourceCount > 0 || sourcesLoading || sourcesError
                  ? 'Answers come only from your books, with the exact pages they came from.'
                  : 'Add a book first, then ask anything about it here.'}
              </p>
            </div>
          ) : (
            <div className="mx-auto max-w-2xl space-y-5">
              {messages.map((msg, i) => {
                const isLast = i === messages.length - 1
                return (
                  <MessageBubble
                    key={i}
                    message={msg}
                    isStreaming={isLast && lastMessageIsStreaming}
                  />
                )
              })}
            </div>
          )}
        </div>

        {/* Input row */}
        <div className="flex-shrink-0 border-t border-surface-border bg-surface-card px-4 py-3 md:px-6 md:py-4">
          <p role="status" className="sr-only">
            {status}
          </p>
          <div className="mx-auto flex max-w-2xl items-end gap-3">
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask across all your books…"
              readOnly={isStreaming}
              aria-label="Ask across all your books"
              className={[
                'min-w-0 flex-1 resize-none rounded-xl border border-surface-ring bg-surface px-4 py-3 text-base md:text-sm text-ink-soft placeholder:text-ink-muted',
                'focus:border-primary-400 focus:outline-none focus:ring-2 focus:ring-primary-400/30',
                'disabled:cursor-not-allowed disabled:opacity-50',
                'max-h-36 overflow-y-auto leading-relaxed',
              ].join(' ')}
              style={{
                // Auto-grow height with content up to max-h via scrollHeight
                height: 'auto',
              }}
              onInput={(e) => {
                const target = e.currentTarget
                target.style.height = 'auto'
                target.style.height = `${Math.min(target.scrollHeight, 144)}px`
              }}
            />
            <Button
              variant="primary"
              size="md"
              onClick={handleSend}
              disabled={isStreaming || !input.trim()}
              className="flex-shrink-0"
              aria-label="Send" // the dots shown while answering have no text
            >
              {isStreaming ? (
                <span className="flex items-center gap-1.5">
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-white/80 [animation-delay:-0.3s]" />
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-white/80 [animation-delay:-0.15s]" />
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-white/80" />
                </span>
              ) : (
                'Send'
              )}
            </Button>
          </div>
        </div>
      </div>
    </div>
  )
}

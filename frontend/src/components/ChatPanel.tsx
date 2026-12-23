'use client'

import { useEffect, useRef, useState } from 'react'
import { followConversation, getSessionChat } from '@/lib/api'
import { streamChat } from '@/lib/sse'
import MessageBubble from '@/components/MessageBubble'
import type { ChatMessage } from '@/types'

interface ChatPanelProps {
  sessionId: string
}

export default function ChatPanel({ sessionId }: ChatPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [inputValue, setInputValue] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [status, setStatus] = useState('') // announced to screen readers
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const cleanupRef = useRef<(() => void) | null>(null)

  // Restore the saved conversation.
  useEffect(() => {
    cleanupRef.current = followConversation(
      () => getSessionChat(sessionId),
      (saved, pending) => {
        setMessages(pending ? [...saved, { role: 'assistant', content: '', citations: [] }] : saved)
        setStreaming(pending)
      },
      () => {} // the chat still works without its history
    )
    return () => cleanupRef.current?.()
  }, [sessionId])

  // Scrolling an empty list on load would move keyboard focus past the page header.
  useEffect(() => {
    if (messages.length) messagesEndRef.current?.scrollIntoView({ block: 'nearest' })
  }, [messages])

  function updateAnswer(change: (last: ChatMessage) => ChatMessage) {
    setMessages((prev) => [...prev.slice(0, -1), change(prev[prev.length - 1])])
  }

  function finish(outcome: string) {
    setStreaming(false)
    setStatus(outcome)
    inputRef.current?.focus()
  }

  function handleSend() {
    const text = inputValue.trim()
    if (!text || streaming) return
    cleanupRef.current?.() // stop loading history, or it would replace this turn
    setInputValue('')
    setStreaming(true)
    setStatus('Scholar is answering')
    setMessages((prev) => [
      ...prev,
      { role: 'user', content: text, citations: [] },
      { role: 'assistant', content: '', citations: [] },
    ])
    cleanupRef.current = streamChat(
      sessionId,
      text,
      (token) => updateAnswer((m) => ({ ...m, content: m.content + token })),
      (citations) => updateAnswer((m) => ({ ...m, citations })),
      () => finish('Answer ready'),
      (msg) => {
        updateAnswer((m) => ({ ...m, content: [m.content, `_${msg}_`].filter(Boolean).join('\n\n') }))
        setInputValue(text) // so the question needn't be typed again
        finish(`The answer failed. ${msg}`)
      }
    )
  }

  return (
    <div className="flex h-full flex-col gap-3">
      {/* Messages list */}
      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto pr-1" tabIndex={0} role="region" aria-label="Chat messages">
        {messages.length === 0 && (
          <p className="mt-6 text-center text-sm text-ink-muted">
            Ask a question about your study material.
          </p>
        )}
        {messages.map((message, i) => (
          <MessageBubble key={i} message={message} isStreaming={streaming && i === messages.length - 1} />
        ))}
        <div ref={messagesEndRef} />
      </div>
      <p role="status" className="sr-only">
        {status}
      </p>

      {/* Input area */}
      <div className="flex shrink-0 gap-2 border-t border-surface-border pt-3">
        <input
          type="text"
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.nativeEvent.isComposing) handleSend()
          }}
          ref={inputRef}
          readOnly={streaming}
          aria-label="Ask a question about this session"
          placeholder="Ask a question…"
          className={[
            'flex-1 rounded-xl border border-surface-ring bg-surface-subtle px-3.5 py-2 text-base text-ink-soft md:text-sm',
            'placeholder:text-ink-muted',
            'focus:border-primary-400 focus:bg-white focus:outline-none focus:ring-2 focus:ring-primary-400/30',
            'disabled:cursor-not-allowed disabled:opacity-50',
          ].join(' ')}
        />
        <button
          type="button"
          onClick={handleSend}
          disabled={streaming || !inputValue.trim()}
          className={[
            'inline-flex shrink-0 items-center justify-center rounded-xl px-4 py-2 text-sm font-medium transition-all',
            'bg-primary-600 text-white shadow-soft hover:bg-primary-700 active:bg-primary-700',
            'focus:outline-none focus-visible:ring-2 focus-visible:ring-primary-400 focus-visible:ring-offset-2',
            'disabled:cursor-not-allowed disabled:opacity-50',
          ].join(' ')}
        >
          {streaming ? (
            <svg
              aria-hidden
              className="h-4 w-4 animate-spin"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 0 1 8-8V0C5.373 0 0 5.373 0 12h4Z"
              />
            </svg>
          ) : (
            <svg
              aria-hidden
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 16 16"
              fill="currentColor"
              className="h-4 w-4"
            >
              <path d="M2.87 2.298a.75.75 0 0 0-.812.21.75.75 0 0 0-.1.786l1.83 4.614a.75.75 0 0 0 .526.456l4.74 1.186-4.74 1.186a.75.75 0 0 0-.526.456L1.958 15.7a.75.75 0 0 0 .912.985l12-5.25a.75.75 0 0 0 0-1.37l-12-5.25a.75.75 0 0 0-.001 0Z" />
            </svg>
          )}
          <span className="sr-only">Send</span>
        </button>
      </div>
    </div>
  )
}

'use client'

import { useEffect, useRef, useState } from 'react'
import Markdown from '@/components/Markdown'
import { Button } from '@/components/ui'
import { streamNotes } from '@/lib/sse'

interface SessionNotesProps {
  sessionId: string
  initialNotes?: string | null
  onReady?: () => void
}

export default function SessionNotes({ sessionId, initialNotes, onReady }: SessionNotesProps) {
  const [notesContent, setNotesContent] = useState('')
  const [streaming, setStreaming] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const onReadyRef = useRef(onReady)
  useEffect(() => {
    onReadyRef.current = onReady
  })

  useEffect(() => {
    if (initialNotes) return

    let cancel: (() => void) | undefined
    // Deferred so React StrictMode's mount/unmount/mount doesn't pay for the notes twice.
    const timer = setTimeout(() => {
      setNotesContent('')
      setError(null)
      setStreaming(true)
      cancel = streamNotes(
        sessionId,
        (chunk) => setNotesContent((prev) => prev + chunk),
        () => {
          setStreaming(false)
          onReadyRef.current?.()
        },
        (msg) => {
          setStreaming(false)
          setError(msg)
        }
      )
    }, 0)

    return () => {
      clearTimeout(timer)
      cancel?.()
    }
  }, [sessionId, initialNotes, attempt])

  const notes = initialNotes || notesContent

  return (
    <div>
      <p role="status" className="text-sm text-ink-muted">
        {!streaming && notesContent && !error && <span className="sr-only">Your notes are ready</span>}
        {streaming && !initialNotes && (notesContent ? 'Writing your notes…' : 'Reading your book…')}
      </p>
      {notes && <Markdown>{notes}</Markdown>}
      {error && (
        <div role="alert" className="mt-3 space-y-2 text-sm text-danger-600">
          <p>{error}</p>
          <Button variant="secondary" size="sm" onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </Button>
        </div>
      )}
    </div>
  )
}

import type { RetrievedChunk } from '@/types'

/**
 * Extract a human-readable message from an SSE `error` event's data.
 * Falls back to the raw data string when it is not JSON.
 */
function unwrapErrorData(data: string): string {
  try {
    return (JSON.parse(data) as { content: string }).content
  } catch {
    return data
  }
}

/**
 * Minimal SSE parser for a ReadableStream of text.
 * Yields parsed { event, data } objects from the stream.
 */
async function* parseSSE(
  reader: ReadableStreamDefaultReader<Uint8Array>
): AsyncGenerator<{ event: string; data: string }> {
  const decoder = new TextDecoder()
  let buf = ''
  let event = 'message'

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const lines = buf.split('\n')
    buf = lines.pop() ?? ''
    for (const line of lines) {
      if (line.startsWith('event:')) {
        event = line.slice(6).trim()
      } else if (line.startsWith('data:')) {
        yield { event, data: line.slice(5).trim() }
        event = 'message'
      }
    }
  }
}

/**
 * POST to an SSE endpoint and pass each event to `handle` until it returns true (finished).
 * Always ends by finishing or calling onError, so callers never stay locked.
 * Returns a cancel function.
 */
function stream(
  path: string,
  body: object,
  handle: (event: string, data: string) => boolean | void,
  onError: (msg: string) => void
): () => void {
  const ctrl = new AbortController()

  ;(async () => {
    try {
      const res = await fetch(`/api${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal: ctrl.signal,
      })
      if (!res.ok || !res.body) {
        onError('Scholar could not respond. Please try again.')
        return
      }
      for await (const { event, data } of parseSSE(res.body.getReader())) {
        if (event === 'error') {
          onError(unwrapErrorData(data))
          return
        }
        if (handle(event, data)) return
      }
      onError('The connection ended early. Please try again.')
    } catch {
      if (!ctrl.signal.aborted) onError('Connection lost. Please try again.')
    }
  })()

  return () => ctrl.abort()
}

/** Stream a session's study notes. */
export function streamNotes(
  sessionId: string,
  onChunk: (chunk: string) => void,
  onDone: () => void,
  onError: (msg: string) => void
): () => void {
  return stream(
    `/sessions/${sessionId}/start`,
    {},
    (event, data) => {
      if (event === 'notes_chunk') onChunk(JSON.parse(data).content)
      if (event === 'notes_done') {
        onDone()
        return true
      }
    },
    onError
  )
}

function streamAnswer(
  path: string,
  body: object,
  onToken: (token: string) => void,
  onCitations: (chunks: RetrievedChunk[]) => void,
  onDone: () => void,
  onError: (msg: string) => void
): () => void {
  return stream(
    path,
    body,
    (event, data) => {
      if (event === 'token') onToken(JSON.parse(data).content)
      if (event === 'citations') onCitations(JSON.parse(data).chunks)
      if (event === 'done') {
        onDone()
        return true
      }
    },
    onError
  )
}

type AnswerHandlers = [
  onToken: (token: string) => void,
  onCitations: (chunks: RetrievedChunk[]) => void,
  onDone: () => void,
  onError: (msg: string) => void,
]

/** Stream an answer in a session's chat. */
export const streamChat = (sessionId: string, message: string, ...handlers: AnswerHandlers) =>
  streamAnswer(`/sessions/${sessionId}/chat`, { message }, ...handlers)

/** Stream a Super Agent answer. threadId is created by the browser. */
export const streamSuperChat = (message: string, threadId: string, ...handlers: AnswerHandlers) =>
  streamAnswer('/super/chat/stream', { message, thread_id: threadId }, ...handlers)

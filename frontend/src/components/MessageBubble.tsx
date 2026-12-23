import type { ChatMessage } from '@/types'
import CitationChips from './CitationChips'
import Markdown from './Markdown'

interface MessageBubbleProps {
  message: ChatMessage
  isStreaming?: boolean
}

/**
 * A single chat message bubble.
 * User messages: right-aligned, primary bg.
 * Assistant messages: left-aligned, card bg, with optional citation chips.
 */
export default function MessageBubble({ message, isStreaming = false }: MessageBubbleProps) {
  const isUser = message.role === 'user'

  return (
    <div className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}>
      <div
        className={[
          'max-w-[92%] break-words rounded-2xl md:max-w-[85%] px-4 py-3 text-sm leading-relaxed shadow-soft',
          isUser
            ? 'bg-primary-600 text-white'
            : 'border border-surface-border bg-surface-card text-ink-soft',
        ].join(' ')}
      >
        {isUser ? (
          <p className="whitespace-pre-wrap">{message.content}</p>
        ) : (
          <Markdown>{message.content}</Markdown>
        )}
        {isStreaming && (
          <span className="animate-pulse text-xs text-ink-muted">{message.content ? '▋' : 'Searching your books…'}</span>
        )}
      </div>

      {/* Citation chips — only on completed assistant messages */}
      {!isUser && !isStreaming && message.citations && message.citations.length > 0 && (
        <div className="mt-1.5 max-w-[85%]">
          <CitationChips citations={message.citations} />
        </div>
      )}
    </div>
  )
}

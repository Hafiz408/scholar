'use client'

import { useState } from 'react'
import type { RetrievedChunk } from '@/types'

// ─── Citation chip + expandable detail ────────────────────────────────────────

interface CitationChipProps {
  chunk: RetrievedChunk
  expanded: boolean
  onToggle: () => void
}

function CitationChip({ chunk, expanded, onToggle }: CitationChipProps) {
  const methodLabel =
    chunk.retrieval_method === 'pageindex'
      ? 'PageIndex'
      : chunk.retrieval_method === 'vector'
      ? 'Vector'
      : 'Hybrid'

  return (
    <div className="max-w-full">
      {/* The clickable chip */}
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        title={`${chunk.source_title}${chunk.page_number ? ` · p.${chunk.page_number}` : ''} — click to ${expanded ? 'hide' : 'show'} excerpt`}
        className={[
          'inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium transition-all',
          'border ring-inset focus:outline-none focus-visible:ring-2 focus-visible:ring-primary-400',
          expanded
            ? 'border-primary-300 bg-primary-50 text-primary-700 ring-primary-200/60'
            : 'border-surface-border bg-surface-subtle text-ink-muted hover:border-primary-200 hover:bg-primary-50 hover:text-primary-700',
        ].join(' ')}
      >
        {/* Source icon */}
        <svg
          aria-hidden
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 16 16"
          fill="currentColor"
          className="h-3 w-3 shrink-0"
        >
          <path d="M3 3.5A1.5 1.5 0 0 1 4.5 2h4.879a1.5 1.5 0 0 1 1.06.44l2.122 2.12A1.5 1.5 0 0 1 13 5.62V12.5A1.5 1.5 0 0 1 11.5 14h-7A1.5 1.5 0 0 1 3 12.5v-9Z" />
        </svg>

        <span className="max-w-[14ch] truncate">{chunk.source_title}</span>

        {chunk.page_number != null && (
          <span className="opacity-60">p.{chunk.page_number}</span>
        )}

        {/* Chevron */}
        <svg
          aria-hidden
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 16 16"
          fill="currentColor"
          className={['h-3 w-3 shrink-0 transition-transform', expanded ? 'rotate-180' : ''].join(' ')}
        >
          <path
            fillRule="evenodd"
            d="M4.22 6.22a.75.75 0 0 1 1.06 0L8 8.94l2.72-2.72a.75.75 0 1 1 1.06 1.06l-3.25 3.25a.75.75 0 0 1-1.06 0L4.22 7.28a.75.75 0 0 1 0-1.06Z"
            clipRule="evenodd"
          />
        </svg>
      </button>

      {/* Expanded excerpt panel */}
      {expanded && (
        <div className="mt-1.5 rounded-xl border border-primary-200 bg-primary-50/60 p-3 text-xs shadow-soft">
          {/* Source meta row */}
          <div className="mb-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-primary-600">
            <span className="font-semibold">{chunk.source_title}</span>
            {chunk.page_number != null && (
              <span className="text-primary-500">Page {chunk.page_number}</span>
            )}
            {chunk.section_title && (
              <>
                <span className="text-primary-300">·</span>
                <span className="italic text-primary-500">{chunk.section_title}</span>
              </>
            )}
            <span className="ml-auto shrink-0 rounded-full border border-primary-200 bg-white/70 px-2 py-0.5 text-[10px] font-medium text-primary-600">
              {methodLabel}
            </span>
          </div>

          {/* Excerpt text */}
          {chunk.content ? (
            <p className="leading-relaxed text-ink-soft">{chunk.content}</p>
          ) : (
            <p className="italic text-ink-muted">No excerpt available for this source.</p>
          )}

          {/* Relevance score */}
          <div className="mt-2 flex items-center gap-1.5 text-[10px] text-ink-muted">
            <span>Relevance</span>
            <div className="h-1.5 w-16 overflow-hidden rounded-full bg-primary-100">
              <div
                className="h-full rounded-full bg-primary-400"
                style={{ width: `${Math.round(Math.min(chunk.relevance_score, 1) * 100)}%` }}
              />
            </div>
            <span>{Math.round(Math.min(chunk.relevance_score, 1) * 100)}%</span>
          </div>
        </div>
      )}
    </div>
  )
}

/** Citations under an answer; each opens to show the passage it came from. */
export default function CitationChips({ citations }: { citations: RetrievedChunk[] }) {
  const [open, setOpen] = useState<number | null>(null)
  if (citations.length === 0) return null

  return (
    <div className="mt-2 flex flex-col gap-1.5">
      <p className="text-xs font-medium text-ink-muted">Passages searched</p>
      <div className="flex flex-wrap gap-1.5">
        {citations.map((chunk, i) => (
          <CitationChip
            key={i}
            chunk={chunk}
            expanded={open === i}
            onToggle={() => setOpen(open === i ? null : i)}
          />
        ))}
      </div>
    </div>
  )
}

'use client'

import { useState } from 'react'
import { useDropzone } from 'react-dropzone'
import { Badge, Button, Card, ErrorState, LinkButton, Skeleton } from '@/components/ui'
import { focusSoon } from '@/lib/focus'
import { deleteSource, errorMessage, uploadSource } from '@/lib/api'
import { useSources } from '@/lib/hooks'
import type { KnowledgeSource } from '@/types'

const STATUS = {
  pending: { label: 'Reading…', tone: 'info' },
  indexing_pageindex: { label: 'Reading…', tone: 'info' },
  indexing_vectors: { label: 'Preparing…', tone: 'info' },
  ready: { label: 'Ready', tone: 'success' },
  failed: { label: "Couldn't add", tone: 'danger' },
} as const

export default function KnowledgeUpload() {
  const { data: sources, error: loadError, mutate } = useSources()
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      await mutate()
      return true
    } catch (err) {
      setError(errorMessage(err))
      return false
    } finally {
      setBusy(false)
    }
  }

  function upload(field: 'file' | 'url', value: File | string) {
    const form = new FormData()
    form.append(field, value)
    return run(() => uploadSource(form))
  }

  const { getRootProps, getInputProps, isDragActive, open } = useDropzone({
    accept: { 'application/pdf': ['.pdf'] },
    maxSize: 50 * 1024 * 1024,
    multiple: false,
    disabled: busy,
    noClick: true, // the button inside opens the file picker
    noKeyboard: true,
    onDropAccepted: ([file]) => upload('file', file),
    onDropRejected: () => setError('Choose a PDF of up to 50 MB.'),
  })

  function remove(source: KnowledgeSource) {
    if (window.confirm(`Remove "${source.title}"? This can't be undone.`)) {
      run(() => deleteSource(source.id)).then(() => focusSoon('sources-heading'))
    }
  }

  return (
    <div className="space-y-6">
      <div
        {...getRootProps()}
        className={[
          'rounded-xl border-2 border-dashed p-8 text-center transition-colors',
          isDragActive
            ? 'border-primary-500 bg-primary-50'
            : 'border-surface-ring bg-surface-card',
        ].join(' ')}
      >
        <input {...getInputProps({ 'aria-label': 'PDF file' })} />
        <Button onClick={open} disabled={busy}>
          {busy ? 'Uploading…' : 'Choose a PDF'}
        </Button>
        <p className="mt-3 font-medium text-ink">{isDragActive ? 'Drop it here' : 'or drop one here'}</p>
        <p className="mt-1 text-sm text-ink-muted">Up to 50 MB, with text you can select (not a scan)</p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (url.trim()) upload('url', url.trim()).then((added) => added && setUrl(''))
        }}
      >
        <label htmlFor="source-url" className="mb-1 block text-sm font-medium text-ink">
          Or add a web page
        </label>
        <div className="flex gap-2">
          <input
            id="source-url"
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://"
            className="field"
          />
          <Button type="submit" variant="secondary" disabled={busy || !url.trim()}>
            Add
          </Button>
        </div>
      </form>

      {error && <ErrorState message={error} />}

      <section aria-labelledby="sources-heading">
        <h2 id="sources-heading" tabIndex={-1} className="focus:outline-none mb-3 font-serif text-lg font-semibold text-ink">
          Your sources
        </h2>
        {loadError ? (
          <ErrorState message={errorMessage(loadError)} onRetry={() => mutate()} />
        ) : !sources ? (
          <Skeleton className="h-16 w-full" />
        ) : sources.length === 0 ? (
          <p className="text-sm text-ink-muted">Nothing here yet. Add your first book above.</p>
        ) : (
          <ul className="space-y-2">
            {sources.map((source) => {
              const status = STATUS[source.status]
              return (
                <li key={source.id}>
                  <Card className="p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="break-words font-medium text-ink">{source.title}</p>
                        <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-ink-muted" role="status">
                          <Badge tone={status.tone}>{status.label}</Badge>
                          {source.status === 'ready' && `${source.page_count} page${source.page_count === 1 ? '' : 's'}`}
                        </p>
                      </div>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => remove(source)}
                        disabled={busy}
                        aria-label={`Remove ${source.title}`}
                      >
                        Remove
                      </Button>
                    </div>
                    {source.error && <p className="mt-2 text-sm text-danger-700">{source.error}</p>}
                  </Card>
                </li>
              )
            })}
          </ul>
        )}
        {sources?.some((s) => s.status === 'ready') && (
          <LinkButton href="/goals/new" className="mt-5">
            Create a study goal
          </LinkButton>
        )}
      </section>
    </div>
  )
}

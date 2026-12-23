'use client'

import { useState } from 'react'
import { Button } from '@/components/ui'
import { errorMessage, exportToNotion } from '@/lib/api'

interface NotionExportButtonProps {
  goalId: string
  initialNotionUrl?: string | null
}

export default function NotionExportButton({ goalId, initialNotionUrl }: NotionExportButtonProps) {
  const [exportedUrl, setExportedUrl] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const url = exportedUrl ?? initialNotionUrl

  async function handleExport() {
    setBusy(true)
    setError(null)
    try {
      setExportedUrl((await exportToNotion(goalId)).url)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <Button variant="secondary" size="sm" onClick={handleExport} disabled={busy}>
        {busy ? 'Exporting…' : url ? 'Export to Notion again' : 'Export to Notion'}
      </Button>
      {url && (
        <a href={url} target="_blank" rel="noopener noreferrer" className="text-sm text-primary-700 underline">
          Open in Notion
        </a>
      )}
      {error && (
        <p role="alert" className="text-sm text-danger-700">
          {error}
        </p>
      )}
    </div>
  )
}

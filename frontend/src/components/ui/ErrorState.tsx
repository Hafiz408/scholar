import Button from './Button'
import LinkButton from './LinkButton'

interface ErrorStateProps {
  message: string
  onRetry?: () => void
  back?: { href: string; label: string }
}

/** Shown instead of content that failed to load, so a failure never looks like missing data. */
export default function ErrorState({ message, onRetry, back }: ErrorStateProps) {
  return (
    <div role="alert" className="rounded-xl border border-danger-500/30 bg-danger-50 p-5">
      <p className="text-sm font-medium text-danger-700">{message}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {onRetry && (
          <Button variant="secondary" size="sm" onClick={onRetry}>
            Try again
          </Button>
        )}
        {back && (
          <LinkButton variant="secondary" size="sm" href={back.href}>
            {back.label}
          </LinkButton>
        )}
      </div>
    </div>
  )
}

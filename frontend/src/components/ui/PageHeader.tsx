import type { ReactNode } from 'react'
import Link from 'next/link'

export interface Breadcrumb {
  label: string
  href?: string
}

export interface PageHeaderProps {
  title: string
  subtitle?: string
  /** Optional breadcrumb trail rendered above the title. */
  breadcrumbs?: Breadcrumb[]
  /** Optional actions rendered on the right (e.g. a primary button). */
  actions?: ReactNode
}

/**
 * Page heading block: optional breadcrumbs, a serif title, optional subtitle,
 * and an optional right-aligned actions slot.
 */
export default function PageHeader({
  title,
  subtitle,
  breadcrumbs,
  actions,
}: PageHeaderProps) {
  return (
    <header className="mb-6 md:mb-8">
      <title>{`${title} · Scholar`}</title>
      {breadcrumbs && breadcrumbs.length > 0 && (
        <nav aria-label="Breadcrumb" className="mb-3">
          <ol className="flex flex-wrap items-center gap-1.5 text-sm text-ink-muted">
            {breadcrumbs.map((crumb, i) => {
              const last = i === breadcrumbs.length - 1
              return (
                <li key={`${crumb.label}-${i}`} className="flex items-center gap-1.5">
                  {crumb.href && !last ? (
                    <Link
                      href={crumb.href}
                      className="py-0.5 transition-colors hover:text-primary-700"
                    >
                      {crumb.label}
                    </Link>
                  ) : (
                    <span className={last ? 'text-ink-soft' : undefined}>
                      {crumb.label}
                    </span>
                  )}
                  {!last && <span aria-hidden className="text-surface-ring">/</span>}
                </li>
              )
            })}
          </ol>
        </nav>
      )}

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="break-words font-serif text-2xl font-semibold tracking-tight md:text-3xl text-ink">
            {title}
          </h1>
          {subtitle && (
            <p className="mt-1 max-w-2xl text-ink-muted md:mt-2">{subtitle}</p>
          )}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
    </header>
  )
}

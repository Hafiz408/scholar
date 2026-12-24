'use client'

import { useEffect, useRef } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'

interface NavItem {
  href: string
  label: string
  icon: string
}

const ITEMS: NavItem[] = [
  { href: '/', label: 'Home', icon: '🏠' },
  { href: '/knowledge', label: 'Books', icon: '📚' },
  { href: '/goals', label: 'Goals', icon: '🎯' },
  { href: '/super', label: 'Super Agent', icon: '✨' },
]

/**
 * Active when the pathname equals the href, or (for non-root links) begins with
 * `href/` so nested routes (e.g. /goals/123) keep their parent highlighted.
 */
function isActive(pathname: string, href: string): boolean {
  if (href === '/') return pathname === '/'
  if (href === '/goals' && pathname.startsWith('/study/')) return true
  return pathname === href || pathname.startsWith(`${href}/`)
}

export default function Nav() {
  const pathname = usePathname()
  const lastPath = useRef(pathname)

  // The link or button that led here is gone, so start keyboard users at the new page.
  useEffect(() => {
    if (lastPath.current !== pathname) document.getElementById('main')?.focus()
    lastPath.current = pathname
  }, [pathname])

  return (
    <nav
      aria-label="Main"
      className="order-last flex shrink-0 justify-around border-t border-surface-border bg-surface-card px-2 py-1 md:order-none md:h-full md:w-56 md:flex-col md:justify-start md:gap-1 md:border-r md:border-t-0 md:p-4"
    >
      {/* Wordmark */}
      <Link href="/" className="mb-6 mt-1 hidden px-2 md:block">
        <span className="font-serif text-2xl font-semibold tracking-tight text-ink">
          Scholar
        </span>
        <span className="ml-1 align-super text-primary-600">.</span>
      </Link>

      {ITEMS.map((item) => {
        const active = isActive(pathname, item.href)
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? 'page' : undefined}
            className={[
              'group flex min-w-0 flex-1 flex-col items-center gap-1 rounded-xl px-1 py-2 text-xs font-medium transition-all md:flex-none md:flex-row md:gap-3 md:px-3 md:py-2.5 md:text-sm',
              active
                ? 'bg-primary-50 text-primary-700 shadow-soft'
                : 'text-ink-soft hover:bg-surface-subtle hover:text-ink',
            ].join(' ')}
          >
            <span
              className={[
                'text-base leading-none transition-transform',
                active ? '' : 'opacity-80 group-hover:scale-110',
              ].join(' ')}
              aria-hidden
            >
              {item.icon}
            </span>
            <span>{item.label}</span>
            {active && (
              <span className="ml-auto hidden h-1.5 w-1.5 rounded-full md:block bg-primary-600" aria-hidden />
            )}
          </Link>
        )
      })}

      <div className="mt-auto hidden px-2 pt-4 text-xs md:block leading-relaxed text-ink-muted">
        Your AI study companion
      </div>
    </nav>
  )
}

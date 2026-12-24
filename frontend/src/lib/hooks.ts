'use client'

import useSWR from 'swr'
import {
  listGoals,
  listSources,
  listSuperThreads,
} from './api'

/**
 * Typed SWR data hooks over the api module.
 *
 * Cache keys are stable strings (or tuples for parameterized fetches) so callers
 * can `mutate('goals')`, `mutate('sources')`, etc. after writes. The fetcher
 * closures defer to the api functions, which carry their own error handling.
 */

export function useGoals() {
  return useSWR('goals', () => listGoals())
}

export function useSources() {
  return useSWR('sources', () => listSources(), {
    // Check often only while a book is still being read.
    refreshInterval: (sources) =>
      sources?.some((s) => s.status !== 'ready' && s.status !== 'failed') ? 2000 : 0,
  })
}

export function useSuperThreads() {
  return useSWR('super-threads', () => listSuperThreads())
}

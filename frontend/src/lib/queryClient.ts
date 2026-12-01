import { QueryClient } from '@tanstack/react-query'

/** How long fetched data counts as fresh: no re-request for it, however often you switch pages. */
export const STALE_TIME_MS = 30_000

// Cache freshness: the backend and DB run on free tiers, so reuse data for 30s instead of
// refetching on every page switch. Refetch-on-focus stays on (default), so returning to a tab
// after 30s+ picks up changes made on another device. Mutations invalidate explicitly.
export function createQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { staleTime: STALE_TIME_MS } } })
}

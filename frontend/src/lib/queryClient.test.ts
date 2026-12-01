import { createQueryClient, STALE_TIME_MS } from './queryClient'

describe('createQueryClient', () => {
  it('keeps fetched data fresh for 30 seconds', () => {
    const queries = createQueryClient().getDefaultOptions().queries
    expect(queries?.staleTime).toBe(STALE_TIME_MS)
    expect(STALE_TIME_MS).toBe(30_000)
  })

  it('still refetches on window focus, so other devices catch up', () => {
    expect(createQueryClient().getDefaultOptions().queries?.refetchOnWindowFocus).toBeUndefined()
  })
})

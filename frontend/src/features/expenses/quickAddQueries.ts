import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Expense } from './queries'

/** Mirrors the backend's DraftRead: a suggestion that is not saved yet. */
export type Draft = {
  amount: string
  spent_on: string
  category: string | null
  merchant: string | null
  note: string | null
}

/** Mirrors the backend's ParseResponse. */
export type ParseResult = {
  attempt_id: string
  status: 'accepted' | 'rejected'
  confidence: number
  reasoning: string
  drafts: Draft[]
}

export type InputMode = 'text' | 'voice'

export function useParseExpenses() {
  return useMutation({
    mutationFn: (input: { text: string; input_mode: InputMode; today: string }) =>
      api<ParseResult>('/expenses/parse', { method: 'POST', body: JSON.stringify(input) }),
  })
}

export function useBulkCreateExpenses() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: { parse_attempt_id: string; expenses: Record<string, unknown>[] }) =>
      api<Expense[]>('/expenses/bulk', { method: 'POST', body: JSON.stringify(input) }),
    // Same as any other change to expenses: the list and the monthly totals are now stale.
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ['expenses'] }),
        queryClient.invalidateQueries({ queryKey: ['summary'] }),
      ]),
  })
}

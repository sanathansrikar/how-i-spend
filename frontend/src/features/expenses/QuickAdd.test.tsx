import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import QuickAdd from './QuickAdd'

afterEach(() => vi.unstubAllGlobals())

function jsonResponse(body: unknown, status = 200, ok = true) {
  return { ok, status, statusText: 'x', json: async () => body }
}

const DRAFTS = [
  { amount: '450.00', spent_on: '2026-12-04', category: null, merchant: 'Garage', note: 'tyre' },
  { amount: '180.00', spent_on: '2026-12-04', category: 'Food', merchant: null, note: null },
]

/** Fake backend: categories, a parse answer, and a bulk-save answer. */
function stubApi(parse: ReturnType<typeof jsonResponse>) {
  const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => {
    if (url.endsWith('/categories')) return jsonResponse(['Bills', 'Food'])
    if (url.endsWith('/expenses/parse')) return parse
    if (url.endsWith('/expenses/bulk')) return jsonResponse(DRAFTS, 201)
    return jsonResponse([])
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function renderQuickAdd() {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <QuickAdd />
    </QueryClientProvider>,
  )
}

function body(fetchMock: ReturnType<typeof stubApi>, suffix: string) {
  const call = fetchMock.mock.calls.find(([url]) => url.endsWith(suffix))
  return JSON.parse(call?.[1]?.body as string)
}

const ACCEPTED = jsonResponse({
  attempt_id: 'a1',
  status: 'accepted',
  confidence: 0.9,
  reasoning: 'ok',
  drafts: DRAFTS,
})

test('shows the AI drafts for review and saves the edited ones in bulk', async () => {
  const fetchMock = stubApi(ACCEPTED)
  const user = userEvent.setup()
  renderQuickAdd()

  await user.type(screen.getByLabelText('Describe your expenses'), 'tyre 450 holder 180')
  await user.click(screen.getByRole('button', { name: 'Parse with AI' }))

  expect(await screen.findByLabelText('Amount 1')).toHaveValue(450)
  expect(screen.getByLabelText('Merchant 1')).toHaveValue('Garage')
  expect(body(fetchMock, '/expenses/parse')).toMatchObject({
    text: 'tyre 450 holder 180',
    input_mode: 'text',
  })

  // The user fixes the first amount; the correction is what gets saved.
  await user.clear(screen.getByLabelText('Amount 1'))
  await user.type(screen.getByLabelText('Amount 1'), '460')
  await user.click(screen.getByRole('button', { name: 'Save 2 expenses' }))

  expect(await screen.findByText('Saved 2 expenses.')).toBeInTheDocument()
  const saved = body(fetchMock, '/expenses/bulk')
  expect(saved.parse_attempt_id).toBe('a1')
  expect(saved.expenses[0]).toMatchObject({ amount: '460', merchant: 'Garage', category: null })
  expect(saved.expenses[1]).toMatchObject({ amount: '180.00', category: 'Food' })
  expect(screen.queryByLabelText('Amount 1')).not.toBeInTheDocument()
})

test('removing a draft leaves it out of the save', async () => {
  const fetchMock = stubApi(ACCEPTED)
  const user = userEvent.setup()
  renderQuickAdd()
  await user.type(screen.getByLabelText('Describe your expenses'), 'x')
  await user.click(screen.getByRole('button', { name: 'Parse with AI' }))
  await screen.findByLabelText('Amount 1')

  await user.click(screen.getByRole('button', { name: 'Remove 1' }))
  await user.click(screen.getByRole('button', { name: 'Save 1 expense' }))

  await screen.findByText('Saved 2 expenses.')
  expect(body(fetchMock, '/expenses/bulk').expenses).toHaveLength(1)
})

test('a rejected parse explains why and offers nothing to save', async () => {
  stubApi(
    jsonResponse({
      attempt_id: 'a2',
      status: 'rejected',
      confidence: 0.2,
      reasoning: 'No amounts found.',
      drafts: [],
    }),
  )
  const user = userEvent.setup()
  renderQuickAdd()
  await user.type(screen.getByLabelText('Describe your expenses'), 'hello')
  await user.click(screen.getByRole('button', { name: 'Parse with AI' }))

  expect(await screen.findByText(/No amounts found\./)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Save/ })).not.toBeInTheDocument()
})

test('shows the API error when parsing fails', async () => {
  stubApi(jsonResponse({ detail: 'AI service returned 429' }, 502, false))
  const user = userEvent.setup()
  renderQuickAdd()
  await user.type(screen.getByLabelText('Describe your expenses'), 'x')
  await user.click(screen.getByRole('button', { name: 'Parse with AI' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('AI service returned 429')
})

test('Parse is disabled until there is text', () => {
  stubApi(ACCEPTED)
  renderQuickAdd()

  expect(screen.getByRole('button', { name: 'Parse with AI' })).toBeDisabled()
})

test('hides the dictate button where the browser has no speech recognition', () => {
  stubApi(ACCEPTED)
  renderQuickAdd()

  expect(screen.queryByRole('button', { name: 'Dictate' })).not.toBeInTheDocument()
})

test('dictated phrases are appended to the text and sent as voice input', async () => {
  const fetchMock = stubApi(ACCEPTED)
  class FakeRecognition {
    static current: FakeRecognition | undefined
    onresult: (e: unknown) => void = () => {}
    onend: () => void = () => {}
    start() {
      FakeRecognition.current = this
    }
    stop() {
      this.onend()
    }
  }
  vi.stubGlobal('webkitSpeechRecognition', FakeRecognition)
  const user = userEvent.setup()
  renderQuickAdd()

  await user.click(screen.getByRole('button', { name: 'Dictate' }))
  FakeRecognition.current?.onresult({
    resultIndex: 0,
    results: [{ isFinal: true, 0: { transcript: ' coffee 120 ' } }],
  })
  await waitFor(() =>
    expect(screen.getByLabelText('Describe your expenses')).toHaveValue('coffee 120'),
  )
  await user.click(screen.getByRole('button', { name: 'Parse with AI' }))

  await screen.findByLabelText('Amount 1')
  expect(body(fetchMock, '/expenses/parse')).toMatchObject({
    text: 'coffee 120',
    input_mode: 'voice',
  })
})

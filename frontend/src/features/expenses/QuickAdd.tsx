import { useState } from 'react'
import { MicIcon, SquareIcon, Trash2Icon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { useCategories } from './queries'
import {
  useBulkCreateExpenses,
  useParseExpenses,
  type Draft,
  type InputMode,
  type ParseResult,
} from './quickAddQueries'
import { useSpeechRecognition } from './useSpeechRecognition'

/** Today as YYYY-MM-DD in the user's own time zone (en-CA formats dates that way). */
function today(): string {
  return new Date().toLocaleDateString('en-CA')
}

export default function QuickAdd() {
  const categories = useCategories()
  const parse = useParseExpenses()
  const save = useBulkCreateExpenses()
  const [text, setText] = useState('')
  // Voice and typing share one box; remember if the mic was used so the attempt is labelled.
  const [mode, setMode] = useState<InputMode>('text')
  const [result, setResult] = useState<ParseResult | null>(null)
  // Editable copy of the AI's drafts: the user fixes mistakes here before anything is saved.
  const [rows, setRows] = useState<Draft[]>([])
  const [savedCount, setSavedCount] = useState<number | null>(null)

  const speech = useSpeechRecognition((phrase) => {
    setMode('voice')
    setText((current) => (current ? `${current} ${phrase}` : phrase))
  })

  function reset() {
    setText('')
    setMode('text')
    setResult(null)
    setRows([])
  }

  function handleParse() {
    if (speech.listening) speech.stop()
    setSavedCount(null)
    parse.mutate(
      { text: text.trim(), input_mode: mode, today: today() },
      {
        onSuccess: (data) => {
          setResult(data)
          setRows(data.drafts)
        },
      },
    )
  }

  function handleSave() {
    if (!result) return
    save.mutate(
      {
        parse_attempt_id: result.attempt_id,
        expenses: rows.map((row) => ({
          amount: row.amount,
          spent_on: row.spent_on,
          category: row.category || null,
          ...(row.merchant && { merchant: row.merchant }),
          ...(row.note && { note: row.note }),
        })),
      },
      {
        onSuccess: (created) => {
          setSavedCount(created.length)
          reset()
        },
      },
    )
  }

  function change(index: number, patch: Partial<Draft>) {
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...patch } : row)))
  }

  const error = parse.error ?? save.error

  return (
    <div className="space-y-4">
      <div className="grid gap-2">
        <label htmlFor="quick-add-text" className="text-sm font-medium">
          Describe your expenses
        </label>
        <textarea
          id="quick-add-text"
          className="min-h-20 w-full rounded-lg border border-input bg-transparent p-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
          placeholder="e.g. bike tyre fitting 450 and mobile holder 180 yesterday, lunch at Swiggy 320"
          maxLength={2000}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <div className="flex flex-wrap items-center gap-2">
          <Button onClick={handleParse} disabled={!text.trim() || parse.isPending}>
            {parse.isPending ? 'Reading…' : 'Parse with AI'}
          </Button>
          {speech.supported && (
            <Button
              variant="outline"
              onClick={speech.listening ? speech.stop : speech.start}
              aria-pressed={speech.listening}
            >
              {speech.listening ? <SquareIcon /> : <MicIcon />}
              {speech.listening ? 'Stop dictating' : 'Dictate'}
            </Button>
          )}
          {speech.listening && (
            <span className="text-sm text-muted-foreground" role="status">
              Listening…
            </span>
          )}
        </div>
        {speech.error && (
          <p role="alert" className="text-sm text-destructive">
            {speech.error}
          </p>
        )}
      </div>

      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error instanceof Error ? error.message : 'Something went wrong.'}
        </p>
      )}
      {savedCount !== null && (
        <p role="status" className="text-sm text-muted-foreground">
          Saved {savedCount} expense{savedCount === 1 ? '' : 's'}.
        </p>
      )}

      {result && result.status === 'rejected' && (
        <p role="status" className="text-sm text-muted-foreground">
          Could not find expenses to add: {result.reasoning} Try rephrasing.
        </p>
      )}

      {result && rows.length > 0 && (
        <div className="space-y-3">
          <p className="text-sm text-muted-foreground">
            Check these before saving. Nothing is added until you press Save.
          </p>
          <div className="space-y-3">
            {rows.map((row, index) => (
              <div
                key={index}
                className="grid gap-2 rounded-lg border p-3 sm:grid-cols-[7rem_9rem_1fr_1fr_auto]"
              >
                <Input
                  aria-label={`Amount ${index + 1}`}
                  type="number"
                  inputMode="decimal"
                  step="0.01"
                  min="0.01"
                  value={row.amount}
                  onChange={(event) => change(index, { amount: event.target.value })}
                />
                <Input
                  aria-label={`Date ${index + 1}`}
                  type="date"
                  value={row.spent_on}
                  onChange={(event) => change(index, { spent_on: event.target.value })}
                />
                <NativeSelect
                  aria-label={`Category ${index + 1}`}
                  className="w-full"
                  value={row.category ?? ''}
                  onChange={(event) => change(index, { category: event.target.value || null })}
                >
                  <NativeSelectOption value="">Uncategorised</NativeSelectOption>
                  {categories.data?.map((name) => (
                    <NativeSelectOption key={name} value={name}>
                      {name}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
                <Input
                  aria-label={`Merchant ${index + 1}`}
                  placeholder="Merchant"
                  maxLength={100}
                  value={row.merchant ?? ''}
                  onChange={(event) => change(index, { merchant: event.target.value || null })}
                />
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Remove ${index + 1}`}
                  onClick={() => setRows((current) => current.filter((_, i) => i !== index))}
                >
                  <Trash2Icon />
                </Button>
                <Input
                  aria-label={`Note ${index + 1}`}
                  className="sm:col-span-5"
                  placeholder="Note"
                  value={row.note ?? ''}
                  onChange={(event) => change(index, { note: event.target.value || null })}
                />
              </div>
            ))}
          </div>
          <div className="flex gap-2">
            <Button onClick={handleSave} disabled={save.isPending}>
              {save.isPending
                ? 'Saving…'
                : `Save ${rows.length} expense${rows.length === 1 ? '' : 's'}`}
            </Button>
            <Button variant="ghost" onClick={reset}>
              Discard
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}

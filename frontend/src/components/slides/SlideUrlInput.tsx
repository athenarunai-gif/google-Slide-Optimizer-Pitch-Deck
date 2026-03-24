"use client"

import { useState } from "react"

interface Props {
  onIdChange: (googlePresentationId: string | null) => void
}

const SLIDES_REGEX = /\/presentation\/d\/([\w-]+)/

export function SlideUrlInput({ onIdChange }: Props) {
  const [value, setValue] = useState("")
  const [error, setError] = useState<string | null>(null)

  function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
    const input = e.target.value
    setValue(input)

    if (!input) {
      setError(null)
      onIdChange(null)
      return
    }

    const match = input.match(SLIDES_REGEX)
    if (match) {
      setError(null)
      onIdChange(match[1])
    } else {
      setError("Not a valid Google Slides URL")
      onIdChange(null)
    }
  }

  return (
    <div className="space-y-1.5">
      <label className="text-sm font-medium text-[var(--text-primary)]">
        Google Slides URL
      </label>
      <input
        type="url"
        value={value}
        onChange={handleChange}
        placeholder="https://docs.google.com/presentation/d/..."
        className="w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)]
                   px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)]
                   focus:border-brand-orange focus:outline-none focus:ring-1 focus:ring-brand-orange"
      />
      {error && (
        <p className="text-xs text-red-500">{error}</p>
      )}
    </div>
  )
}

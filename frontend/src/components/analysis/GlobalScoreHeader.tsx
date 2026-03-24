interface Props {
  globalScore: number
  globalSummary: string
  slideCount: number
}

function scoreColor(score: number) {
  if (score < 40) return "text-red-500"
  if (score < 70) return "text-amber-500"
  return "text-green-500"
}

export function GlobalScoreHeader({ globalScore, globalSummary, slideCount }: Props) {
  return (
    <div className="mb-8 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-8">
      <div className="flex items-start gap-8">
        <div className="text-center">
          <p className={`text-6xl font-bold tabular-nums ${scoreColor(globalScore)}`}>
            {globalScore}
          </p>
          <p className="mt-1 text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">
            / 100
          </p>
        </div>
        <div className="flex-1">
          <p className="text-sm font-semibold uppercase tracking-widest text-[var(--text-muted)]">
            Overall Score
          </p>
          <p className="mt-2 text-[var(--text-primary)]">{globalSummary}</p>
          <p className="mt-2 text-sm text-[var(--text-secondary)]">{slideCount} slides analysed</p>
        </div>
      </div>
    </div>
  )
}

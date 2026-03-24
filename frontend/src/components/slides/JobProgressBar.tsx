"use client"

const WIDTH: Record<string, number> = {
  pending: 10,
  running: 60,
  completed: 100,
  failed: 100,
}

interface Props {
  status: "pending" | "running" | "completed" | "failed"
  errorMessage?: string
}

export function JobProgressBar({ status, errorMessage }: Props) {
  const width = WIDTH[status] ?? 0
  const isFailed = status === "failed"

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
        <span>
          {status === "pending" && "Queued..."}
          {status === "running" && "Analysing slides..."}
          {status === "completed" && "Analysis complete"}
          {status === "failed" && "Analysis failed"}
        </span>
        <span>{width}%</span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-border)]">
        <div
          className={`h-full rounded-full transition-all duration-500 ease-out ${
            isFailed ? "bg-red-500" : "bg-brand-orange"
          }`}
          style={{ width: `${width}%` }}
        />
      </div>
      {isFailed && errorMessage && (
        <p className="text-xs text-red-500">{errorMessage}</p>
      )}
    </div>
  )
}

"use client"

import Link from "next/link"
import { usePresentations } from "@/hooks/usePresentations"

const STATUS_STYLES: Record<string, string> = {
  completed: "bg-green-100 text-green-700",
  running: "bg-amber-100 text-amber-700",
  pending: "bg-gray-100 text-gray-500",
  failed: "bg-red-100 text-red-600",
}

export default function DashboardPage() {
  const { data: presentations, isLoading } = usePresentations()

  const totalSlides = presentations?.reduce((sum, p) => sum + p.slide_count, 0) ?? 0
  const completedJobs = presentations?.filter((p) => p.latest_job_status === "completed").length ?? 0

  return (
    <section className="p-8">
      <header className="mb-8">
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">Dashboard</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Your imported presentations and analysis results.
        </p>
      </header>

      <article className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
        {[
          { label: "Presentations", value: presentations?.length ?? 0, hint: "imported" },
          { label: "Analyses", value: completedJobs, hint: "completed" },
          { label: "Slides", value: totalSlides, hint: "total reviewed" },
        ].map(({ label, value, hint }) => (
          <div
            key={label}
            className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-6"
          >
            <p className="text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">{label}</p>
            <p className="mt-2 text-4xl font-bold text-[var(--text-primary)]">{value}</p>
            <p className="mt-0.5 text-xs text-[var(--text-secondary)]">{hint}</p>
          </div>
        ))}
      </article>

      {isLoading && (
        <p className="text-sm text-[var(--text-secondary)]">Loading presentations...</p>
      )}

      {!isLoading && (!presentations || presentations.length === 0) && (
        <article className="rounded-xl border border-brand-orange/20 bg-brand-orange/5 p-6">
          <h2 className="font-semibold text-[var(--text-primary)]">Get started</h2>
          <p className="mt-2 text-sm text-[var(--text-secondary)]">
            Go to{" "}
            <Link href="/import" className="font-medium text-brand-orange hover:underline">
              Import
            </Link>{" "}
            to analyse your first presentation.
          </p>
        </article>
      )}

      {presentations && presentations.length > 0 && (
        <div className="space-y-3">
          {presentations.map((p) => (
            <div
              key={p.id}
              className="flex items-center justify-between rounded-xl border border-[var(--surface-border)]
                         bg-[var(--surface-card)] px-6 py-4"
            >
              <div>
                <p className="font-medium text-[var(--text-primary)]">{p.title}</p>
                <p className="text-xs text-[var(--text-muted)]">{p.slide_count} slides</p>
              </div>
              <div className="flex items-center gap-3">
                {p.latest_job_status && (
                  <span className={`rounded-full px-2 py-0.5 text-xs font-semibold capitalize
                                    ${STATUS_STYLES[p.latest_job_status] ?? ""}`}>
                    {p.latest_job_status}
                  </span>
                )}
                {p.latest_job_status === "completed" && p.latest_job_id && (
                  <Link
                    href={`/analysis/${p.latest_job_id}`}
                    className="text-xs font-medium text-brand-orange hover:underline"
                  >
                    View analysis →
                  </Link>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

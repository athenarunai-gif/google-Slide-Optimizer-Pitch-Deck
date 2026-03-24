"use client"

import { use, useEffect, useState } from "react"
import Link from "next/link"
import { apiFetch } from "@/lib/api"
import { GlobalScoreHeader } from "@/components/analysis/GlobalScoreHeader"
import { SuggestionCard } from "@/components/analysis/SuggestionCard"

interface SlideIssue {
  issue_type: string
  severity: string
  description: string
  suggested_fix: string
}

interface SlideResult {
  slide_index: number
  score: number
  issues: SlideIssue[]
}

interface FullAnalysisResponse {
  job_id: string
  status: string
  presentation_id: string
  global_score: number | null
  global_summary: string | null
  slide_results: SlideResult[]
  error: string | null
}

export default function AnalysisPage({ params }: { params: Promise<{ job_id: string }> }) {
  const { job_id } = use(params)
  const [data, setData] = useState<FullAnalysisResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiFetch<FullAnalysisResponse>(`/api/analysis/${job_id}`)
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [job_id])

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-brand-orange border-t-transparent" />
      </div>
    )
  }

  if (error || !data) {
    return (
      <section className="p-8">
        <p className="text-[var(--text-secondary)]">Analysis not found.</p>
        <Link href="/dashboard" className="mt-4 inline-block text-sm text-brand-orange hover:underline">
          ← Back to dashboard
        </Link>
      </section>
    )
  }

  if (data.status === "failed") {
    return (
      <section className="p-8">
        <div className="max-w-lg rounded-xl border border-red-200 bg-red-50 p-6">
          <p className="font-semibold text-red-700">Analysis failed</p>
          <p className="mt-1 text-sm text-red-600">{data.error ?? "Unknown error"}</p>
          <Link href="/import" className="mt-4 inline-block text-sm text-brand-orange hover:underline">
            ← Try again
          </Link>
        </div>
      </section>
    )
  }

  const allIssues = data.slide_results.flatMap((s) =>
    s.issues.map((issue) => ({ issue, slideIndex: s.slide_index }))
  )

  return (
    <section className="p-8">
      <GlobalScoreHeader
        globalScore={data.global_score ?? 0}
        globalSummary={data.global_summary ?? ""}
        slideCount={data.slide_results.length}
      />

      <h2 className="mb-4 text-lg font-semibold text-[var(--text-primary)]">
        Suggestions ({allIssues.length})
      </h2>

      {allIssues.length === 0 ? (
        <p className="text-sm text-[var(--text-secondary)]">No issues found. Great deck!</p>
      ) : (
        <div className="space-y-3">
          {allIssues.map((item, i) => (
            <SuggestionCard key={i} issue={item.issue} slideIndex={item.slideIndex} />
          ))}
        </div>
      )}
    </section>
  )
}

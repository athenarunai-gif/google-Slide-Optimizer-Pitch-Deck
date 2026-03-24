"use client"

import { useState } from "react"
import { useRouter } from "next/navigation"
import { SlideUrlInput } from "@/components/slides/SlideUrlInput"
import { JobProgressBar } from "@/components/slides/JobProgressBar"
import { useImport } from "@/hooks/useImport"
import { useJobPolling } from "@/hooks/useJobPolling"

export default function ImportPage() {
  const router = useRouter()
  const [presentationId, setPresentationId] = useState<string | null>(null)
  const [jobId, setJobId] = useState<string | null>(null)

  const importMutation = useImport()
  const { data: jobData } = useJobPolling(jobId)

  const jobStatus = jobData?.job?.status as "pending" | "running" | "completed" | "failed" | undefined

  // Redirect on completion
  if (jobStatus === "completed" && jobId) {
    router.push(`/analysis/${jobId}`)
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!presentationId) return

    importMutation.mutate(presentationId, {
      onSuccess: (data) => setJobId(data.job_id),
    })
  }

  return (
    <section className="p-8">
      <header className="mb-8">
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">Import Presentation</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Paste a Google Slides URL to analyse your deck.
        </p>
      </header>

      <article className="max-w-lg rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-8">
        <form onSubmit={handleSubmit} className="space-y-6">
          <SlideUrlInput onIdChange={setPresentationId} />

          {importMutation.isError && (
            <p className="text-sm text-red-500">
              {(importMutation.error as Error)?.message ?? "Import failed"}
            </p>
          )}

          {jobId && jobStatus && (
            <JobProgressBar
              status={jobStatus}
              errorMessage={jobData?.job?.error ?? undefined}
            />
          )}

          <button
            type="submit"
            disabled={!presentationId || importMutation.isPending || !!jobId}
            className="w-full rounded-lg bg-brand-orange px-4 py-2.5 text-sm font-semibold text-white
                       transition hover:bg-brand-orange/90 disabled:cursor-not-allowed disabled:opacity-40
                       focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-orange"
          >
            {importMutation.isPending ? "Importing..." : "Analyse"}
          </button>
        </form>
      </article>
    </section>
  )
}

"use client"

import { useQuery } from "@tanstack/react-query"
import { apiFetch } from "@/lib/api"

interface PresentationSummary {
  id: string
  google_presentation_id: string
  title: string
  slide_count: number
  created_at: string
  latest_job_status: string | null
  latest_job_id: string | null
}

export function usePresentations() {
  return useQuery({
    queryKey: ["presentations"],
    queryFn: () => apiFetch<PresentationSummary[]>("/api/slides"),
    staleTime: 30_000,
  })
}

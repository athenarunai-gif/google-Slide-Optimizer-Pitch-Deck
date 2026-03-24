"use client"

import { useMutation } from "@tanstack/react-query"
import { apiFetch } from "@/lib/api"

interface ImportResult {
  presentation_id: string
  job_id: string
  title: string
  slide_count: number
}

export function useImport() {
  return useMutation({
    mutationFn: (googlePresentationId: string) =>
      apiFetch<ImportResult>("/api/slides/import", {
        method: "POST",
        body: JSON.stringify({ google_presentation_id: googlePresentationId }),
      }),
  })
}

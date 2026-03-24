"use client"

import { useQuery } from "@tanstack/react-query"
import { apiFetch } from "@/lib/api"

interface JobStatus {
  job: {
    job_id: string
    status: string
    error?: string
  }
}

export function useJobPolling(jobId: string | null) {
  return useQuery({
    queryKey: ["job", jobId],
    queryFn: () => apiFetch<JobStatus>(`/api/jobs/${jobId}`),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const status = query.state.data?.job?.status
      if (status === "completed" || status === "failed") return false
      return 2000
    },
  })
}

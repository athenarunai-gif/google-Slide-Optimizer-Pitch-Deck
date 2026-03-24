"use client"

import { useAuth } from "@/hooks/useAuth"

export function AuthInitializer({ children }: { children: React.ReactNode }) {
  const { ready } = useAuth()

  if (!ready) {
    return (
      <div className="flex h-screen items-center justify-center">
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-brand-orange border-t-transparent" />
      </div>
    )
  }

  return <>{children}</>
}

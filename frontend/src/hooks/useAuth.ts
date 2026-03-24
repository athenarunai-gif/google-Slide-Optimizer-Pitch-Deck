"use client"

import { useEffect } from "react"
import { getSession } from "next-auth/react"
import { apiFetch } from "@/lib/api"
import { useAuthStore } from "@/stores/authStore"

export function useAuth() {
  const { userId, setUserId } = useAuthStore()

  useEffect(() => {
    if (userId) return // already resolved

    async function init() {
      const session = await getSession()
      if (!session) return

      const accessToken = (session as any)?.accessToken as string | undefined
      if (!accessToken) return

      try {
        const user = await apiFetch<{ id: string; email: string }>(
          "/api/auth/token",
          {
            method: "POST",
            body: JSON.stringify({ access_token: accessToken }),
          }
        )
        setUserId(user.id)
      } catch (err) {
        console.error("Failed to exchange token:", err)
      }
    }

    init()
  }, [userId, setUserId])

  return { userId, ready: !!userId }
}

'use client'

/**
 * Staff session context.
 *
 * The session is server state, so it lives in TanStack Query rather than a global store.
 * `organizationId` is the tenant the user is currently working in; every API call takes it
 * so the backend can pick the right membership (and reject one the user does not hold).
 */

import * as React from 'react'
import { useRouter } from 'next/navigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError } from '@/lib/api/client'
import { authApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import type { Capability, Session } from '@/types/api'

const ORGANIZATION_STORAGE_KEY = 'ashflow.organization'

interface SessionContextValue {
  session: Session | null
  isLoading: boolean
  isError: boolean
  error: unknown
  organizationId: string | null
  setOrganizationId: (id: string) => void
  can: (capability: Capability) => boolean
  refresh: () => Promise<unknown>
  signOut: () => Promise<void>
  isSigningOut: boolean
}

const SessionContext = React.createContext<SessionContextValue | null>(null)

function readStoredOrganization(): string | null {
  if (typeof window === 'undefined') return null
  try {
    return window.localStorage.getItem(ORGANIZATION_STORAGE_KEY)
  } catch {
    return null
  }
}

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter()
  const queryClient = useQueryClient()
  const [organizationId, setOrganizationIdState] = React.useState<string | null>(null)

  React.useEffect(() => {
    setOrganizationIdState(readStoredOrganization())
  }, [])

  const query = useQuery({
    queryKey: [...queryKeys.session, organizationId],
    queryFn: () => authApi.session(organizationId),
    retry: false,
    staleTime: 60_000,
  })

  // Adopt the server's choice when we have not picked a tenant yet.
  React.useEffect(() => {
    const active = query.data?.active_organization_id
    if (active && active !== organizationId) {
      setOrganizationIdState(active)
      try {
        window.localStorage.setItem(ORGANIZATION_STORAGE_KEY, active)
      } catch {
        // Private browsing: the header simply falls back to the default membership.
      }
    }
  }, [query.data?.active_organization_id, organizationId])

  const setOrganizationId = React.useCallback(
    (id: string) => {
      setOrganizationIdState(id)
      try {
        window.localStorage.setItem(ORGANIZATION_STORAGE_KEY, id)
      } catch {
        // Ignored: the value is a convenience, not a source of authority.
      }
      queryClient.clear()
    },
    [queryClient],
  )

  const signOutMutation = useMutation({
    mutationFn: () => authApi.logout(),
    onSettled: () => {
      try {
        window.localStorage.removeItem(ORGANIZATION_STORAGE_KEY)
      } catch {
        // Ignored.
      }
      queryClient.clear()
      router.replace('/login')
    },
  })

  const session = query.data ?? null

  const can = React.useCallback(
    (capability: Capability) => Boolean(session?.capabilities?.[capability]),
    [session],
  )

  const value = React.useMemo<SessionContextValue>(
    () => ({
      session,
      isLoading: query.isLoading,
      isError: query.isError,
      error: query.error,
      organizationId: session?.active_organization_id ?? organizationId,
      setOrganizationId,
      can,
      refresh: () => query.refetch(),
      signOut: async () => {
        await signOutMutation.mutateAsync()
      },
      isSigningOut: signOutMutation.isPending,
    }),
    [session, query, organizationId, setOrganizationId, can, signOutMutation],
  )

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

export function useSession(): SessionContextValue {
  const context = React.useContext(SessionContext)
  if (!context) {
    throw new Error('useSession must be used inside a SessionProvider')
  }
  return context
}

/** Convenience for the many hooks that just need the active tenant id. */
export function useOrganizationId(): string | null {
  return useSession().organizationId
}

export function isAuthError(error: unknown): boolean {
  return error instanceof ApiError && error.isAuthError
}

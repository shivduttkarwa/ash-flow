'use client'

import * as React from 'react'
import { useRouter } from 'next/navigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError } from '@/lib/api/client'
import { portalApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import type { PatientProfile } from '@/types/api'

interface PortalSessionValue {
  patient: PatientProfile | null
  isLoading: boolean
  isError: boolean
  error: unknown
  signOut: () => Promise<void>
  isSigningOut: boolean
}

const PortalSessionContext = React.createContext<PortalSessionValue | null>(null)

export function PortalSessionProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter()
  const queryClient = useQueryClient()

  const query = useQuery({
    queryKey: queryKeys.portalSession,
    queryFn: () => portalApi.session(),
    retry: false,
    staleTime: 60_000,
  })

  const signOutMutation = useMutation({
    mutationFn: () => portalApi.logout(),
    onSettled: () => {
      queryClient.clear()
      router.replace('/portal/signed-out')
    },
  })

  const value = React.useMemo<PortalSessionValue>(
    () => ({
      patient: query.data?.patient ?? null,
      isLoading: query.isLoading,
      isError: query.isError,
      error: query.error,
      signOut: async () => {
        await signOutMutation.mutateAsync()
      },
      isSigningOut: signOutMutation.isPending,
    }),
    [query, signOutMutation],
  )

  return <PortalSessionContext.Provider value={value}>{children}</PortalSessionContext.Provider>
}

export function usePortalSession(): PortalSessionValue {
  const context = React.useContext(PortalSessionContext)
  if (!context) throw new Error('usePortalSession must be used inside a PortalSessionProvider')
  return context
}

export function isPortalAuthError(error: unknown): boolean {
  return error instanceof ApiError && (error.status === 401 || error.status === 403)
}

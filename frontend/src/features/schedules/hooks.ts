'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { useOrganizationId } from '@/features/auth/session'
import { scheduleApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'

export function useSchedules() {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.schedules(organizationId),
    queryFn: () => scheduleApi.list({ page_size: 100 }, organizationId),
    enabled: Boolean(organizationId),
  })
}

export function useScheduleFormOptions() {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.scheduleFormOptions(organizationId),
    queryFn: () => scheduleApi.formOptions(organizationId),
    enabled: Boolean(organizationId),
    staleTime: 60_000,
  })
}

function invalidate(queryClient: ReturnType<typeof useQueryClient>) {
  void queryClient.invalidateQueries({ queryKey: ['schedules'] })
  void queryClient.invalidateQueries({ queryKey: ['schedule'] })
  void queryClient.invalidateQueries({ queryKey: ['assignments'] })
  void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
}

export function useCreateSchedule() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: Record<string, unknown>) => scheduleApi.create(payload, organizationId),
    onSuccess: () => invalidate(queryClient),
  })
}

export function useUpdateSchedule() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Record<string, unknown> }) =>
      scheduleApi.update(id, payload, organizationId),
    onSuccess: () => invalidate(queryClient),
  })
}

export function useDeleteSchedule() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => scheduleApi.remove(id, organizationId),
    onSuccess: () => invalidate(queryClient),
  })
}

export function useRunSchedule() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => scheduleApi.runNow(id, organizationId),
    onSuccess: () => invalidate(queryClient),
  })
}

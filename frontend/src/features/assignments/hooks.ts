'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { useOrganizationId } from '@/features/auth/session'
import { assignmentApi, formApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'

export interface AssignmentFilters {
  search: string
  status: string[]
  patient?: string
  form?: string
  overdue: boolean
  openOnly: boolean
  page: number
  ordering: string
}

export const DEFAULT_ASSIGNMENT_FILTERS: AssignmentFilters = {
  search: '',
  status: [],
  overdue: false,
  openOnly: false,
  page: 1,
  ordering: '-assigned_at',
}

export function useAssignments(filters: AssignmentFilters) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.assignments(organizationId, filters),
    queryFn: () =>
      assignmentApi.list(
        {
          search: filters.search || undefined,
          status: filters.status.length ? filters.status : undefined,
          patient: filters.patient,
          form: filters.form,
          overdue: filters.overdue ? 'true' : undefined,
          open_only: filters.openOnly ? 'true' : undefined,
          page: filters.page,
          ordering: filters.ordering,
        },
        organizationId,
      ),
    enabled: Boolean(organizationId),
    placeholderData: (previous) => previous,
  })
}

export function useAssignment(id: string) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.assignment(organizationId, id),
    queryFn: () => assignmentApi.get(id, organizationId),
    enabled: Boolean(organizationId && id),
  })
}

export function useAssignableForms() {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.assignableForms(organizationId),
    queryFn: () => formApi.assignable(organizationId),
    enabled: Boolean(organizationId),
    staleTime: 60_000,
  })
}

function invalidateAssignmentViews(queryClient: ReturnType<typeof useQueryClient>) {
  void queryClient.invalidateQueries({ queryKey: ['assignments'] })
  void queryClient.invalidateQueries({ queryKey: ['assignment'] })
  void queryClient.invalidateQueries({ queryKey: ['patients'] })
  void queryClient.invalidateQueries({ queryKey: ['patient-timeline'] })
  void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
}

export function useCreateAssignments() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: Parameters<typeof assignmentApi.create>[0]) =>
      assignmentApi.create(payload, organizationId),
    onSuccess: () => invalidateAssignmentViews(queryClient),
  })
}

export function useUpdateAssignment(id: string) {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: Parameters<typeof assignmentApi.update>[1]) =>
      assignmentApi.update(id, payload, organizationId),
    onSuccess: () => invalidateAssignmentViews(queryClient),
  })
}

export function useCancelAssignment() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      assignmentApi.cancel(id, reason, organizationId),
    onSuccess: () => invalidateAssignmentViews(queryClient),
  })
}

export function useRemindAssignment() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => assignmentApi.remind(id, organizationId),
    onSuccess: () => invalidateAssignmentViews(queryClient),
  })
}

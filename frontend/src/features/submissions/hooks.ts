'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { useOrganizationId } from '@/features/auth/session'
import { submissionApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'

export interface SubmissionFilters {
  search: string
  status: string[]
  patient?: string
  form?: string
  awaitingReview: boolean
  currentOnly: boolean
  page: number
  ordering: string
}

export const DEFAULT_SUBMISSION_FILTERS: SubmissionFilters = {
  search: '',
  status: [],
  awaitingReview: false,
  currentOnly: true,
  page: 1,
  ordering: '-submitted_at',
}

export function useSubmissions(filters: SubmissionFilters) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.submissions(organizationId, filters),
    queryFn: () =>
      submissionApi.list(
        {
          search: filters.search || undefined,
          status: filters.status.length ? filters.status : undefined,
          patient: filters.patient,
          form: filters.form,
          awaiting_review: filters.awaitingReview ? 'true' : undefined,
          current_only: filters.currentOnly ? 'true' : undefined,
          page: filters.page,
          ordering: filters.ordering,
        },
        organizationId,
      ),
    enabled: Boolean(organizationId),
    placeholderData: (previous) => previous,
  })
}

export function useSubmission(id: string) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.submission(organizationId, id),
    queryFn: () => submissionApi.get(id, organizationId),
    enabled: Boolean(organizationId && id),
  })
}

export function useSubmissionComparison(ids: string[]) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.submissionCompare(organizationId, ids),
    queryFn: () => submissionApi.compare(ids, organizationId),
    enabled: Boolean(organizationId) && ids.length >= 2,
  })
}

function invalidate(queryClient: ReturnType<typeof useQueryClient>) {
  void queryClient.invalidateQueries({ queryKey: ['submissions'] })
  void queryClient.invalidateQueries({ queryKey: ['submission'] })
  void queryClient.invalidateQueries({ queryKey: ['assignments'] })
  void queryClient.invalidateQueries({ queryKey: ['patient-timeline'] })
  void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
  void queryClient.invalidateQueries({ queryKey: ['notifications-unread'] })
}

export function useReviewSubmission() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, notes }: { id: string; notes: string }) =>
      submissionApi.review(id, notes, organizationId),
    onSuccess: () => invalidate(queryClient),
  })
}

export function useReopenSubmission() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      submissionApi.reopen(id, reason, organizationId),
    onSuccess: () => invalidate(queryClient),
  })
}

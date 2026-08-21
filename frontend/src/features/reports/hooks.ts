'use client'

import { useQuery } from '@tanstack/react-query'

import { useOrganizationId } from '@/features/auth/session'
import { reportApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'

export function useDashboard(days: number) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.dashboard(organizationId, days),
    queryFn: () => reportApi.dashboard(days, organizationId),
    enabled: Boolean(organizationId),
  })
}

export function useActivityReport() {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.activityReport(organizationId),
    queryFn: () => reportApi.activity(organizationId),
    enabled: Boolean(organizationId),
  })
}

export function useSubmissionReport(days: number) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.submissionReport(organizationId, days),
    queryFn: () => reportApi.submissions(days, organizationId),
    enabled: Boolean(organizationId),
  })
}

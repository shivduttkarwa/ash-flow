'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { useOrganizationId } from '@/features/auth/session'
import { patientApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import type { Patient } from '@/types/api'

export interface PatientFilters {
  search: string
  status: string
  page: number
  ordering: string
  includeArchived: boolean
}

export const DEFAULT_PATIENT_FILTERS: PatientFilters = {
  search: '',
  status: '',
  page: 1,
  ordering: 'last_name',
  includeArchived: false,
}

export function usePatients(filters: PatientFilters) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.patients(organizationId, filters),
    queryFn: () =>
      patientApi.list(
        {
          search: filters.search || undefined,
          status: filters.status || undefined,
          page: filters.page,
          ordering: filters.ordering,
          include_archived: filters.includeArchived ? 'true' : undefined,
        },
        organizationId,
      ),
    enabled: Boolean(organizationId),
    placeholderData: (previous) => previous,
  })
}

export function usePatient(id: string) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.patient(organizationId, id),
    queryFn: () => patientApi.get(id, organizationId),
    enabled: Boolean(organizationId && id),
  })
}

export function usePatientTimeline(id: string, formId?: string) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.patientTimeline(organizationId, id, formId),
    queryFn: () => patientApi.timeline(id, { form: formId }, organizationId),
    enabled: Boolean(organizationId && id),
  })
}

export function usePatientAccess(id: string) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.patientAccess(organizationId, id),
    queryFn: () => patientApi.accessGrants(id, organizationId),
    enabled: Boolean(organizationId && id),
  })
}

export function usePatientNotes(id: string) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.patientNotes(organizationId, id),
    queryFn: () => patientApi.notes(id, organizationId),
    enabled: Boolean(organizationId && id),
  })
}

export function useCreatePatient() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: Partial<Patient>) => patientApi.create(payload, organizationId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['patients'] })
    },
  })
}

export function useUpdatePatient(id: string) {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: Partial<Patient>) => patientApi.update(id, payload, organizationId),
    onSuccess: (patient) => {
      queryClient.setQueryData(queryKeys.patient(organizationId, id), patient)
      void queryClient.invalidateQueries({ queryKey: ['patients'] })
    },
  })
}

export function useArchivePatient() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, archived }: { id: string; archived: boolean }) =>
      archived ? patientApi.restore(id, organizationId) : patientApi.archive(id, organizationId),
    onSuccess: (patient) => {
      queryClient.setQueryData(queryKeys.patient(organizationId, patient.id), patient)
      void queryClient.invalidateQueries({ queryKey: ['patients'] })
      void queryClient.invalidateQueries({ queryKey: ['assignments'] })
    },
  })
}

export function useCreatePatientAccess(id: string) {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: {
      delivery_channel?: string
      label?: string
      ttl_days?: number
      send_invitation: boolean
    }) => patientApi.createAccess(id, payload, organizationId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.patientAccess(organizationId, id) })
      void queryClient.invalidateQueries({ queryKey: ['patients'] })
    },
  })
}

export function useRevokePatientAccess(id: string) {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (accessId: string) => patientApi.revokeAccess(id, accessId, organizationId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.patientAccess(organizationId, id) })
      void queryClient.invalidateQueries({ queryKey: ['patients'] })
    },
  })
}

export function useAddPatientNote(id: string) {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: string) => patientApi.addNote(id, body, organizationId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.patientNotes(organizationId, id) })
    },
  })
}

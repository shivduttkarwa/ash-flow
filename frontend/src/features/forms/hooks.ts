'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { useOrganizationId } from '@/features/auth/session'
import { formApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import type { FormSchema } from '@/types/api'

export interface FormFilters {
  search: string
  status: string
  includeArchived: boolean
  page: number
}

export const DEFAULT_FORM_FILTERS: FormFilters = {
  search: '',
  status: '',
  includeArchived: false,
  page: 1,
}

export function useFieldTypeRegistry() {
  return useQuery({
    queryKey: queryKeys.fieldRegistry,
    queryFn: () => formApi.registry(),
    staleTime: 60 * 60_000,
  })
}

export function useForms(filters: FormFilters) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.forms(organizationId, filters),
    queryFn: () =>
      formApi.list(
        {
          search: filters.search || undefined,
          status: filters.status || undefined,
          include_archived: filters.includeArchived ? 'true' : undefined,
          page: filters.page,
        },
        organizationId,
      ),
    enabled: Boolean(organizationId),
    placeholderData: (previous) => previous,
  })
}

export function useForm(id: string) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.form(organizationId, id),
    queryFn: () => formApi.get(id, organizationId),
    enabled: Boolean(organizationId && id),
  })
}

export function useFormVersions(id: string) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.formVersions(organizationId, id),
    queryFn: () => formApi.versions(id, organizationId),
    enabled: Boolean(organizationId && id),
  })
}

export function useFormVersion(versionId: string) {
  const organizationId = useOrganizationId()
  return useQuery({
    queryKey: queryKeys.formVersion(organizationId, versionId),
    queryFn: () => formApi.version(versionId, organizationId),
    enabled: Boolean(organizationId && versionId),
  })
}

function invalidateForms(queryClient: ReturnType<typeof useQueryClient>) {
  void queryClient.invalidateQueries({ queryKey: ['forms'] })
  void queryClient.invalidateQueries({ queryKey: ['form'] })
  void queryClient.invalidateQueries({ queryKey: ['form-versions'] })
  void queryClient.invalidateQueries({ queryKey: ['form-version'] })
  void queryClient.invalidateQueries({ queryKey: ['assignable-forms'] })
}

export function useCreateForm() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: { name: string; description?: string; category?: string }) =>
      formApi.create(payload, organizationId),
    onSuccess: () => invalidateForms(queryClient),
  })
}

export function useUpdateForm(id: string) {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: { name?: string; description?: string; category?: string }) =>
      formApi.update(id, payload, organizationId),
    onSuccess: () => invalidateForms(queryClient),
  })
}

export function useSaveSchema(versionId: string) {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ schema, changeNote }: { schema: FormSchema; changeNote?: string }) =>
      formApi.saveSchema(versionId, schema, changeNote, organizationId),
    onSuccess: (version) => {
      queryClient.setQueryData(queryKeys.formVersion(organizationId, versionId), version)
      invalidateForms(queryClient)
    },
  })
}

export function usePublishVersion() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (versionId: string) => formApi.publishVersion(versionId, organizationId),
    onSuccess: () => invalidateForms(queryClient),
  })
}

export function useCreateDraft(formId: string) {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (copyFromVersionId?: string) =>
      formApi.createDraft(formId, copyFromVersionId, organizationId),
    onSuccess: () => invalidateForms(queryClient),
  })
}

export function useDuplicateForm() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, name }: { id: string; name?: string }) =>
      formApi.duplicate(id, name, organizationId),
    onSuccess: () => invalidateForms(queryClient),
  })
}

export function useArchiveForm() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => formApi.archive(id, organizationId),
    onSuccess: () => invalidateForms(queryClient),
  })
}

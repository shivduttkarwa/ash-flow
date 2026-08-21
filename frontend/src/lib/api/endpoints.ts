/**
 * Typed wrappers for every endpoint the app uses.
 *
 * Components never build URLs. That keeps route changes to one file and makes it obvious
 * which parts of the API are actually in use.
 */

import { apiRequest, type RequestOptions } from './client'
import type {
  ActivityReport,
  AccessChallenge,
  Assignment,
  AssignmentDetail,
  AssignableForm,
  AuditEntry,
  BulkAssignResult,
  DashboardReport,
  DocumentMeta,
  FieldTypeRegistry,
  FormSchedule,
  FormSchema,
  FormTemplate,
  FormVersion,
  Membership,
  Notification,
  Organization,
  Paginated,
  Patient,
  PatientAccessGrant,
  PatientListRow,
  PatientNote,
  PatientProfile,
  PortalAssignment,
  PortalAssignmentDetail,
  PortalDashboard,
  Session,
  Submission,
  SubmissionComparison,
  SubmissionDetail,
  SubmissionDraft,
  SubmissionReport,
  UploadTicket,
} from '@/types/api'

type Query = RequestOptions['query']

// ---------------------------------------------------------------------------------------
// Auth
// ---------------------------------------------------------------------------------------

export const authApi = {
  csrf: () => apiRequest<{ csrf_token: string }>('/auth/csrf/', { scope: 'public' }),

  login: (email: string, password: string) =>
    apiRequest<Session>('/auth/login/', {
      method: 'POST',
      body: { email, password },
      scope: 'public',
    }),

  logout: () => apiRequest<{ detail: string }>('/auth/logout/', { method: 'POST' }),

  session: (organizationId?: string | null) =>
    apiRequest<Session>('/auth/session/', { organizationId }),

  updateProfile: (body: { first_name?: string; last_name?: string; phone?: string }) =>
    apiRequest<Session['user']>('/auth/profile/', { method: 'PATCH', body }),

  changePassword: (current_password: string, new_password: string) =>
    apiRequest<{ detail: string }>('/auth/password/change/', {
      method: 'POST',
      body: { current_password, new_password },
    }),

  requestPasswordReset: (email: string) =>
    apiRequest<{ detail: string }>('/auth/password/reset/', {
      method: 'POST',
      body: { email },
      scope: 'public',
    }),

  confirmPasswordReset: (token: string, new_password: string) =>
    apiRequest<{ detail: string }>('/auth/password/reset/confirm/', {
      method: 'POST',
      body: { token, new_password },
      scope: 'public',
    }),
}

// ---------------------------------------------------------------------------------------
// Organization and members
// ---------------------------------------------------------------------------------------

export const organizationApi = {
  current: (organizationId?: string | null) =>
    apiRequest<Organization>('/organization/', { organizationId }),

  update: (body: Partial<Organization>, organizationId?: string | null) =>
    apiRequest<Organization>('/organization/', { method: 'PATCH', body, organizationId }),

  members: (query: Query, organizationId?: string | null) =>
    apiRequest<Paginated<Membership>>('/members/', { query, organizationId }),

  addMember: (
    body: {
      email: string
      first_name: string
      last_name: string
      phone?: string
      role: string
      title?: string
    },
    organizationId?: string | null,
  ) => apiRequest<Membership>('/members/', { method: 'POST', body, organizationId }),

  updateMember: (
    id: string,
    body: { role?: string; status?: string; title?: string },
    organizationId?: string | null,
  ) => apiRequest<Membership>(`/members/${id}/`, { method: 'PATCH', body, organizationId }),

  removeMember: (id: string, organizationId?: string | null) =>
    apiRequest<void>(`/members/${id}/`, { method: 'DELETE', organizationId }),
}

// ---------------------------------------------------------------------------------------
// Patients
// ---------------------------------------------------------------------------------------

export const patientApi = {
  list: (query: Query, organizationId?: string | null) =>
    apiRequest<Paginated<PatientListRow>>('/patients/', { query, organizationId }),

  get: (id: string, organizationId?: string | null) =>
    apiRequest<Patient>(`/patients/${id}/`, { organizationId }),

  create: (body: Partial<Patient>, organizationId?: string | null) =>
    apiRequest<Patient>('/patients/', { method: 'POST', body, organizationId }),

  update: (id: string, body: Partial<Patient>, organizationId?: string | null) =>
    apiRequest<Patient>(`/patients/${id}/`, { method: 'PATCH', body, organizationId }),

  archive: (id: string, organizationId?: string | null) =>
    apiRequest<Patient>(`/patients/${id}/archive/`, { method: 'POST', organizationId }),

  restore: (id: string, organizationId?: string | null) =>
    apiRequest<Patient>(`/patients/${id}/restore/`, { method: 'POST', organizationId }),

  timeline: (id: string, query: Query, organizationId?: string | null) =>
    apiRequest<{ assignments: Assignment[]; submissions: Submission[] }>(
      `/patients/${id}/timeline/`,
      { query, organizationId },
    ),

  accessGrants: (id: string, organizationId?: string | null) =>
    apiRequest<PatientAccessGrant[]>(`/patients/${id}/access/`, { organizationId }),

  createAccess: (
    id: string,
    body: {
      delivery_channel?: string
      label?: string
      ttl_days?: number
      send_invitation: boolean
    },
    organizationId?: string | null,
  ) =>
    apiRequest<{ access: PatientAccessGrant; access_url: string }>(
      `/patients/${id}/access/create/`,
      { method: 'POST', body, organizationId },
    ),

  revokeAccess: (id: string, accessId: string, organizationId?: string | null) =>
    apiRequest<PatientAccessGrant>(`/patients/${id}/access/${accessId}/revoke/`, {
      method: 'POST',
      organizationId,
    }),

  notes: (id: string, organizationId?: string | null) =>
    apiRequest<PatientNote[]>(`/patients/${id}/notes/`, { organizationId }),

  addNote: (id: string, body: string, organizationId?: string | null) =>
    apiRequest<PatientNote>(`/patients/${id}/notes/`, {
      method: 'POST',
      body: { body },
      organizationId,
    }),
}

// ---------------------------------------------------------------------------------------
// Forms
// ---------------------------------------------------------------------------------------

export const formApi = {
  registry: () => apiRequest<FieldTypeRegistry>('/form-field-types/', { scope: 'public' }),

  list: (query: Query, organizationId?: string | null) =>
    apiRequest<Paginated<FormTemplate>>('/forms/', { query, organizationId }),

  get: (id: string, organizationId?: string | null) =>
    apiRequest<FormTemplate>(`/forms/${id}/`, { organizationId }),

  create: (
    body: { name: string; description?: string; category?: string },
    organizationId?: string | null,
  ) => apiRequest<FormTemplate>('/forms/', { method: 'POST', body, organizationId }),

  update: (
    id: string,
    body: { name?: string; description?: string; category?: string },
    organizationId?: string | null,
  ) => apiRequest<FormTemplate>(`/forms/${id}/`, { method: 'PATCH', body, organizationId }),

  versions: (id: string, organizationId?: string | null) =>
    apiRequest<FormVersion[]>(`/forms/${id}/versions/`, { organizationId }),

  createDraft: (id: string, copyFromVersionId?: string, organizationId?: string | null) =>
    apiRequest<FormVersion>(`/forms/${id}/versions/`, {
      method: 'POST',
      body: copyFromVersionId ? { copy_from_version_id: copyFromVersionId } : {},
      organizationId,
    }),

  publish: (id: string, organizationId?: string | null) =>
    apiRequest<FormVersion>(`/forms/${id}/publish/`, { method: 'POST', organizationId }),

  duplicate: (id: string, name?: string, organizationId?: string | null) =>
    apiRequest<FormTemplate>(`/forms/${id}/duplicate/`, {
      method: 'POST',
      body: name ? { name } : {},
      organizationId,
    }),

  archive: (id: string, organizationId?: string | null) =>
    apiRequest<FormTemplate>(`/forms/${id}/archive/`, { method: 'POST', organizationId }),

  version: (versionId: string, organizationId?: string | null) =>
    apiRequest<FormVersion>(`/form-versions/${versionId}/`, { organizationId }),

  saveSchema: (
    versionId: string,
    schema: FormSchema,
    changeNote?: string,
    organizationId?: string | null,
  ) =>
    apiRequest<FormVersion>(`/form-versions/${versionId}/schema/`, {
      method: 'PUT',
      body: { schema, change_note: changeNote ?? '' },
      organizationId,
    }),

  publishVersion: (versionId: string, organizationId?: string | null) =>
    apiRequest<FormVersion>(`/form-versions/${versionId}/publish/`, {
      method: 'POST',
      organizationId,
    }),

  assignable: (organizationId?: string | null) =>
    apiRequest<AssignableForm[]>('/assignable-forms/', { organizationId }),
}

// ---------------------------------------------------------------------------------------
// Assignments
// ---------------------------------------------------------------------------------------

export const assignmentApi = {
  list: (query: Query, organizationId?: string | null) =>
    apiRequest<Paginated<Assignment>>('/assignments/', { query, organizationId }),

  get: (id: string, organizationId?: string | null) =>
    apiRequest<AssignmentDetail>(`/assignments/${id}/`, { organizationId }),

  create: (
    body: {
      patient_ids: string[]
      form_version_id: string
      due_at?: string | null
      expires_at?: string | null
      priority?: string
      instructions?: string
      allow_duplicate?: boolean
      send_notification?: boolean
    },
    organizationId?: string | null,
  ) => apiRequest<BulkAssignResult>('/assignments/', { method: 'POST', body, organizationId }),

  update: (
    id: string,
    body: {
      due_at?: string | null
      expires_at?: string | null
      priority?: string
      instructions?: string
    },
    organizationId?: string | null,
  ) => apiRequest<AssignmentDetail>(`/assignments/${id}/`, { method: 'PATCH', body, organizationId }),

  cancel: (id: string, reason: string, organizationId?: string | null) =>
    apiRequest<AssignmentDetail>(`/assignments/${id}/cancel/`, {
      method: 'POST',
      body: { reason },
      organizationId,
    }),

  remind: (id: string, organizationId?: string | null) =>
    apiRequest<{ detail: string }>(`/assignments/${id}/remind/`, {
      method: 'POST',
      organizationId,
    }),
}

// ---------------------------------------------------------------------------------------
// Submissions
// ---------------------------------------------------------------------------------------

export const submissionApi = {
  list: (query: Query, organizationId?: string | null) =>
    apiRequest<Paginated<Submission>>('/submissions/', { query, organizationId }),

  get: (id: string, organizationId?: string | null) =>
    apiRequest<SubmissionDetail>(`/submissions/${id}/`, { organizationId }),

  review: (id: string, notes: string, organizationId?: string | null) =>
    apiRequest<SubmissionDetail>(`/submissions/${id}/review/`, {
      method: 'POST',
      body: { notes },
      organizationId,
    }),

  reopen: (id: string, reason: string, organizationId?: string | null) =>
    apiRequest<SubmissionDetail>(`/submissions/${id}/reopen/`, {
      method: 'POST',
      body: { reason },
      organizationId,
    }),

  compare: (ids: string[], organizationId?: string | null) =>
    apiRequest<SubmissionComparison>('/submissions/compare/', {
      query: { ids: ids.join(',') },
      organizationId,
    }),
}

// ---------------------------------------------------------------------------------------
// Schedules
// ---------------------------------------------------------------------------------------

export const scheduleApi = {
  list: (query: Query, organizationId?: string | null) =>
    apiRequest<Paginated<FormSchedule>>('/schedules/', { query, organizationId }),

  get: (id: string, organizationId?: string | null) =>
    apiRequest<FormSchedule>(`/schedules/${id}/`, { organizationId }),

  create: (body: Record<string, unknown>, organizationId?: string | null) =>
    apiRequest<FormSchedule>('/schedules/', { method: 'POST', body, organizationId }),

  update: (id: string, body: Record<string, unknown>, organizationId?: string | null) =>
    apiRequest<FormSchedule>(`/schedules/${id}/`, { method: 'PATCH', body, organizationId }),

  remove: (id: string, organizationId?: string | null) =>
    apiRequest<void>(`/schedules/${id}/`, { method: 'DELETE', organizationId }),

  runNow: (id: string, organizationId?: string | null) =>
    apiRequest<{ created: number; skipped: number; occurrences: number; schedule: FormSchedule }>(
      `/schedules/${id}/run-now/`,
      { method: 'POST', organizationId },
    ),

  formOptions: (organizationId?: string | null) =>
    apiRequest<{ id: string; name: string; versions: { id: string; version: number }[] }[]>(
      '/schedules/form-options/',
      { organizationId },
    ),
}

// ---------------------------------------------------------------------------------------
// Reports, notifications, audit, documents
// ---------------------------------------------------------------------------------------

export const reportApi = {
  dashboard: (days: number, organizationId?: string | null) =>
    apiRequest<DashboardReport>('/reports/dashboard/', { query: { days }, organizationId }),

  activity: (organizationId?: string | null) =>
    apiRequest<ActivityReport>('/reports/activity/', { organizationId }),

  submissions: (days: number, organizationId?: string | null) =>
    apiRequest<SubmissionReport>('/reports/submissions/', { query: { days }, organizationId }),
}

export const notificationApi = {
  list: (organizationId?: string | null) =>
    apiRequest<Paginated<Notification>>('/notifications/', { organizationId }),

  unreadCount: (organizationId?: string | null) =>
    apiRequest<{ count: number }>('/notifications/unread-count/', { organizationId }),

  markRead: (id: string, organizationId?: string | null) =>
    apiRequest<Notification>(`/notifications/${id}/read/`, { method: 'POST', organizationId }),

  markAllRead: (organizationId?: string | null) =>
    apiRequest<{ updated: number }>('/notifications/read-all/', {
      method: 'POST',
      organizationId,
    }),
}

export const auditApi = {
  list: (query: Query, organizationId?: string | null) =>
    apiRequest<Paginated<AuditEntry>>('/audit-logs/', { query, organizationId }),
}

export const documentApi = {
  requestUpload: (
    body: {
      filename: string
      content_type: string
      size_bytes: number
      assignment_id?: string
      patient_id?: string
      field_key?: string
    },
    organizationId?: string | null,
  ) => apiRequest<UploadTicket>('/documents/', { method: 'POST', body, organizationId }),

  confirmUpload: (id: string, organizationId?: string | null) =>
    apiRequest<DocumentMeta>(`/documents/${id}/confirm/`, { method: 'POST', organizationId }),

  downloadUrl: (id: string, organizationId?: string | null) =>
    apiRequest<{ url: string; filename: string }>(`/documents/${id}/download/`, {
      organizationId,
    }),

  remove: (id: string, organizationId?: string | null) =>
    apiRequest<void>(`/documents/${id}/`, { method: 'DELETE', organizationId }),
}

// ---------------------------------------------------------------------------------------
// Patient portal
// ---------------------------------------------------------------------------------------

export const portalApi = {
  verifyLink: (token: string) =>
    apiRequest<AccessChallenge>('/patient/access/verify/', {
      method: 'POST',
      body: { token },
      scope: 'public',
    }),

  resumeLink: (reference: string) =>
    apiRequest<AccessChallenge>('/patient/access/resume/', {
      method: 'POST',
      body: { reference },
      scope: 'public',
    }),

  confirmCode: (challengeId: string, code: string) =>
    apiRequest<{ patient: PatientProfile }>('/patient/access/confirm/', {
      method: 'POST',
      body: { challenge_id: challengeId, code },
      scope: 'public',
    }),

  session: () => apiRequest<{ patient: PatientProfile }>('/patient/session/', { scope: 'portal' }),

  logout: () =>
    apiRequest<{ detail: string }>('/patient/logout/', { method: 'POST', scope: 'portal' }),

  dashboard: () => apiRequest<PortalDashboard>('/patient/dashboard/', { scope: 'portal' }),

  assignments: (state: 'open' | 'completed' | 'all') =>
    apiRequest<PortalAssignment[]>('/patient/assignments/', {
      query: { state },
      scope: 'portal',
    }),

  assignment: (id: string) =>
    apiRequest<PortalAssignmentDetail>(`/patient/assignments/${id}/`, { scope: 'portal' }),

  saveDraft: (id: string, answers: Record<string, unknown>, currentSection: number) =>
    apiRequest<SubmissionDraft>(`/patient/assignments/${id}/draft/`, {
      method: 'PUT',
      body: { answers, current_section: currentSection },
      scope: 'portal',
    }),

  submit: (id: string, answers: Record<string, unknown>) =>
    apiRequest<SubmissionDetail>(`/patient/assignments/${id}/submit/`, {
      method: 'POST',
      body: { answers },
      scope: 'portal',
    }),

  submissions: () => apiRequest<Submission[]>('/patient/submissions/', { scope: 'portal' }),

  submission: (id: string) =>
    apiRequest<SubmissionDetail>(`/patient/submissions/${id}/`, { scope: 'portal' }),

  profile: () => apiRequest<PatientProfile>('/patient/profile/', { scope: 'portal' }),

  updateProfile: (body: Partial<PatientProfile>) =>
    apiRequest<PatientProfile>('/patient/profile/', {
      method: 'PATCH',
      body,
      scope: 'portal',
    }),

  notifications: () =>
    apiRequest<{ results: Notification[]; unread_count: number }>('/patient/notifications/', {
      scope: 'portal',
    }),

  requestUpload: (body: {
    filename: string
    content_type: string
    size_bytes: number
    assignment_id: string
    field_key?: string
  }) => apiRequest<UploadTicket>('/patient/uploads/', { method: 'POST', body, scope: 'portal' }),

  confirmUpload: (id: string) =>
    apiRequest<DocumentMeta>(`/patient/uploads/${id}/confirm/`, {
      method: 'POST',
      scope: 'portal',
    }),

  documentUrl: (id: string) =>
    apiRequest<{ url: string; filename: string }>(`/patient/documents/${id}/download/`, {
      scope: 'portal',
    }),
}

/** Centralised TanStack Query keys so invalidation is never guesswork. */

export const queryKeys = {
  session: ['session'] as const,

  organization: (orgId?: string | null) => ['organization', orgId] as const,
  members: (orgId?: string | null, filters?: unknown) => ['members', orgId, filters] as const,

  patients: (orgId?: string | null, filters?: unknown) => ['patients', orgId, filters] as const,
  patient: (orgId: string | null | undefined, id: string) => ['patient', orgId, id] as const,
  patientTimeline: (orgId: string | null | undefined, id: string, filters?: unknown) =>
    ['patient-timeline', orgId, id, filters] as const,
  patientAccess: (orgId: string | null | undefined, id: string) =>
    ['patient-access', orgId, id] as const,
  patientNotes: (orgId: string | null | undefined, id: string) =>
    ['patient-notes', orgId, id] as const,

  forms: (orgId?: string | null, filters?: unknown) => ['forms', orgId, filters] as const,
  form: (orgId: string | null | undefined, id: string) => ['form', orgId, id] as const,
  formVersions: (orgId: string | null | undefined, id: string) =>
    ['form-versions', orgId, id] as const,
  formVersion: (orgId: string | null | undefined, id: string) =>
    ['form-version', orgId, id] as const,
  fieldRegistry: ['field-registry'] as const,
  assignableForms: (orgId?: string | null) => ['assignable-forms', orgId] as const,

  assignments: (orgId?: string | null, filters?: unknown) =>
    ['assignments', orgId, filters] as const,
  assignment: (orgId: string | null | undefined, id: string) => ['assignment', orgId, id] as const,

  submissions: (orgId?: string | null, filters?: unknown) =>
    ['submissions', orgId, filters] as const,
  submission: (orgId: string | null | undefined, id: string) => ['submission', orgId, id] as const,
  submissionCompare: (orgId: string | null | undefined, ids: string[]) =>
    ['submission-compare', orgId, ids.join(',')] as const,

  schedules: (orgId?: string | null, filters?: unknown) => ['schedules', orgId, filters] as const,
  schedule: (orgId: string | null | undefined, id: string) => ['schedule', orgId, id] as const,
  scheduleFormOptions: (orgId?: string | null) => ['schedule-form-options', orgId] as const,

  dashboard: (orgId: string | null | undefined, days: number) =>
    ['dashboard', orgId, days] as const,
  activityReport: (orgId?: string | null) => ['activity-report', orgId] as const,
  submissionReport: (orgId: string | null | undefined, days: number) =>
    ['submission-report', orgId, days] as const,

  notifications: (orgId?: string | null) => ['notifications', orgId] as const,
  unreadCount: (orgId?: string | null) => ['notifications-unread', orgId] as const,
  auditLogs: (orgId?: string | null, filters?: unknown) => ['audit-logs', orgId, filters] as const,

  portalSession: ['portal-session'] as const,
  portalDashboard: ['portal-dashboard'] as const,
  portalAssignments: (state: string) => ['portal-assignments', state] as const,
  portalAssignment: (id: string) => ['portal-assignment', id] as const,
  portalSubmissions: ['portal-submissions'] as const,
  portalSubmission: (id: string) => ['portal-submission', id] as const,
  portalProfile: ['portal-profile'] as const,
} as const

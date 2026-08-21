/**
 * API contract types.
 *
 * These mirror the DRF serializers. The form schema types in particular are the shared
 * language between the builder, the renderer and the backend validator — changing one
 * without the others is what breaks form engines, so they live in a single place.
 */

// ---------------------------------------------------------------------------------------
// Envelope
// ---------------------------------------------------------------------------------------

export interface ApiErrorBody {
  code: string
  message: string
  fields: Record<string, string[] | Record<string, string[]>>
  request_id?: string
}

export interface Paginated<T> {
  results: T[]
  pagination: {
    count: number
    page: number
    page_size: number
    total_pages: number
    has_next: boolean
    has_previous: boolean
  }
}

// ---------------------------------------------------------------------------------------
// Auth and tenancy
// ---------------------------------------------------------------------------------------

export type MembershipRole = 'OWNER' | 'ADMIN' | 'STAFF' | 'REVIEWER'
export type MembershipStatus = 'ACTIVE' | 'INVITED' | 'SUSPENDED'
export type OrganizationStatus = 'ACTIVE' | 'SUSPENDED' | 'ARCHIVED'

export interface User {
  id: string
  email: string
  first_name: string
  last_name: string
  full_name: string
  phone: string
  is_active: boolean
  last_login: string | null
  created_at: string
  updated_at: string
}

export interface OrganizationSummary {
  id: string
  name: string
  slug: string
  timezone: string
  status: OrganizationStatus
  logo_url: string | null
}

export interface Organization extends OrganizationSummary {
  email: string
  phone: string
  address: string
  member_count?: number
  created_at: string
  updated_at: string
}

export interface MembershipSummary {
  id: string
  role: MembershipRole
  status: MembershipStatus
  organization: OrganizationSummary
}

export interface Membership {
  id: string
  user: User
  role: MembershipRole
  status: MembershipStatus
  title: string
  created_at: string
  updated_at: string
}

export type Capability =
  | 'manage_organization'
  | 'manage_members'
  | 'manage_patients'
  | 'view_patients'
  | 'manage_forms'
  | 'publish_forms'
  | 'manage_assignments'
  | 'manage_schedules'
  | 'review_submissions'
  | 'view_reports'
  | 'view_audit_log'

export interface Session {
  user: User
  memberships: MembershipSummary[]
  active_organization_id: string | null
  role: MembershipRole | null
  capabilities: Record<Capability, boolean>
}

// ---------------------------------------------------------------------------------------
// Patients
// ---------------------------------------------------------------------------------------

export type PatientStatus = 'ACTIVE' | 'INACTIVE' | 'ARCHIVED'
export type Gender = 'FEMALE' | 'MALE' | 'OTHER' | 'UNDISCLOSED'
export type AccessChannel = 'EMAIL' | 'SMS'

export interface PatientListRow {
  id: string
  patient_number: string
  first_name: string
  last_name: string
  full_name: string
  date_of_birth: string | null
  gender: Gender
  phone: string
  email: string
  status: PatientStatus
  open_assignment_count: number
  last_submission_at: string | null
  next_due_at: string | null
  has_portal_access: boolean
  created_at: string
}

export interface Patient {
  id: string
  patient_number: string
  first_name: string
  last_name: string
  full_name: string
  date_of_birth: string | null
  gender: Gender
  phone: string
  email: string
  address: string
  emergency_contact_name: string
  emergency_contact_phone: string
  status: PatientStatus
  notes: string
  created_at: string
  updated_at: string
  archived_at: string | null
}

export interface PatientAccessGrant {
  id: string
  label: string
  delivery_channel: AccessChannel
  masked_destination: string
  expires_at: string
  revoked_at: string | null
  last_used_at: string | null
  use_count: number
  is_usable: boolean
  created_at: string
  created_by_name: string
}

export interface PatientNote {
  id: string
  body: string
  author_name: string
  created_at: string
}

// ---------------------------------------------------------------------------------------
// Form engine
// ---------------------------------------------------------------------------------------

export type FieldType =
  | 'text'
  | 'textarea'
  | 'number'
  | 'decimal'
  | 'date'
  | 'time'
  | 'datetime'
  | 'email'
  | 'phone'
  | 'yes_no'
  | 'radio'
  | 'checkbox'
  | 'select'
  | 'multiselect'
  | 'file'
  | 'rating'
  | 'heading'
  | 'description'

export type ConditionOperator =
  | 'equals'
  | 'not_equals'
  | 'is_empty'
  | 'is_not_empty'
  | 'gt'
  | 'gte'
  | 'lt'
  | 'lte'
  | 'before'
  | 'after'
  | 'contains'
  | 'not_contains'
  | 'in'
  | 'not_in'

export interface FieldOption {
  value: string
  label: string
}

export interface FieldValidation {
  min?: number
  max?: number
  min_length?: number
  max_length?: number
  pattern?: string
  decimal_places?: number
  min_date?: string
  max_date?: string
  min_selected?: number
  max_selected?: number
  max_files?: number
  max_file_size_mb?: number
  allowed_file_types?: string[]
  max_rating?: number
}

export interface VisibilityCondition {
  field: string
  operator: ConditionOperator
  value?: unknown
}

export interface VisibilityRule {
  match: 'all' | 'any'
  conditions: VisibilityCondition[]
}

export interface FormField {
  key: string
  type: FieldType
  label: string
  help_text: string
  placeholder: string
  unit: string
  required: boolean
  options: FieldOption[]
  validation: FieldValidation
  visibility: VisibilityRule | null
  default?: unknown
  content?: string
  rows?: number
}

export interface FormSection {
  key: string
  title: string
  description: string
  visibility: VisibilityRule | null
  fields: FormField[]
}

export interface FormSchema {
  sections: FormSection[]
}

export interface FieldTypeDescriptor {
  type: FieldType
  label: string
  captures_value: boolean
  requires_options: boolean
  multi_value: boolean
  validation_keys: string[]
  condition_operators: ConditionOperator[]
}

export interface FieldTypeRegistry {
  field_types: FieldTypeDescriptor[]
  operators: ConditionOperator[]
  operators_without_value: ConditionOperator[]
}

export type FormStatus = 'DRAFT' | 'PUBLISHED' | 'ARCHIVED'

export interface FormVersionSummary {
  id: string
  version: number
  status: FormStatus
  summary: { sections: number; fields: number; questions: number; required: number }
  published_at: string | null
  created_at: string
}

export interface FormVersion extends FormVersionSummary {
  template: string
  template_name: string
  schema: FormSchema
  change_note: string
  is_editable: boolean
  published_by_name: string | null
  created_by_name: string | null
  updated_at: string
}

export interface FormTemplate {
  id: string
  name: string
  slug: string
  description: string
  category: string
  status: FormStatus
  current_version: FormVersionSummary | null
  draft_version: FormVersionSummary | null
  assignment_count: number
  version_count: number
  created_by_name: string | null
  created_at: string
  updated_at: string
  archived_at: string | null
}

export interface AssignableForm {
  form_template_id: string
  form_name: string
  form_version_id: string
  version: number
  summary: FormVersionSummary['summary']
}

// ---------------------------------------------------------------------------------------
// Assignments
// ---------------------------------------------------------------------------------------

export type AssignmentStatus =
  | 'PENDING'
  | 'IN_PROGRESS'
  | 'SUBMITTED'
  | 'UNDER_REVIEW'
  | 'REVIEWED'
  | 'OVERDUE'
  | 'EXPIRED'
  | 'CANCELLED'
  | 'REOPENED'

export type AssignmentPriority = 'LOW' | 'NORMAL' | 'HIGH'

export interface Assignment {
  id: string
  patient: string
  patient_name: string
  patient_number: string
  form_template: string
  form_name: string
  form_version: string
  form_version_number: number
  status: AssignmentStatus
  priority: AssignmentPriority
  assigned_at: string
  due_at: string | null
  expires_at: string | null
  submitted_at: string | null
  completed_at: string | null
  is_overdue: boolean
  assigned_by_name: string
  schedule: string | null
  schedule_name: string | null
  reopen_count: number
}

export interface AssignmentDetail extends Assignment {
  instructions: string
  cancellation_reason: string
  started_at: string | null
  cancelled_at: string | null
  form_schema: FormSchema
  has_draft: boolean
  current_submission_id: string | null
  created_at: string
  updated_at: string
}

export interface BulkAssignResult {
  created: Assignment[]
  created_count: number
  skipped: { patient_id: string; patient_name: string; reason: string }[]
  skipped_count: number
}

// ---------------------------------------------------------------------------------------
// Submissions
// ---------------------------------------------------------------------------------------

export type SubmissionStatus = 'SUBMITTED' | 'UNDER_REVIEW' | 'REVIEWED' | 'SUPERSEDED'

export type AnswerValue = string | number | boolean | string[] | null
export type AnswerMap = Record<string, AnswerValue>

export interface Submission {
  id: string
  patient: string
  patient_name: string
  patient_number: string
  assignment: string
  form_version: string
  form_name: string
  form_version_number: number
  revision: number
  is_current: boolean
  status: SubmissionStatus
  submitted_at: string
  reviewed_at: string | null
  reviewed_by_name: string | null
  answered_field_count: number
}

export interface SubmissionAttachment {
  id: string
  filename: string
  content_type: string
  size_bytes: number
  field_key: string
}

export interface SubmissionDetail extends Submission {
  answers: AnswerMap
  form_schema: FormSchema
  attachments: SubmissionAttachment[]
  review_notes: string
  reopened_at: string | null
  reopen_reason: string
  submitted_by: string
  created_at: string
  updated_at: string
}

export interface SubmissionComparison {
  submissions: {
    id: string
    submitted_at: string
    form_version: number
    status: SubmissionStatus
  }[]
  fields: {
    key: string
    label: string
    type: FieldType
    unit: string
    section: string
    values: AnswerValue[]
  }[]
}

export interface SubmissionDraft {
  answers: AnswerMap
  current_section: number
  last_saved_at: string
  save_count: number
}

// ---------------------------------------------------------------------------------------
// Schedules
// ---------------------------------------------------------------------------------------

export type ScheduleFrequency = 'WEEKLY' | 'BIWEEKLY' | 'MONTHLY' | 'CUSTOM'
export type PatientSelection = 'ALL_ACTIVE' | 'SPECIFIC'
export type VersionPolicy = 'LATEST_PUBLISHED' | 'PINNED'

export interface FormSchedule {
  id: string
  name: string
  form_template: string
  form_name: string
  version_policy: VersionPolicy
  pinned_version: string | null
  timezone: string
  effective_timezone: string
  frequency: ScheduleFrequency
  cadence: string
  weekday: number | null
  day_of_month: number | null
  interval_days: number | null
  start_date: string
  end_date: string | null
  due_time: string
  lead_time_days: number
  expires_after_days: number | null
  send_reminders: boolean
  reminder_hours_before: number
  notify_on_assign: boolean
  patient_selection: PatientSelection
  patient_ids: string[]
  patient_count: number
  instructions: string
  is_active: boolean
  last_run_at: string | null
  last_generated_count: number
  next_occurrences: string[]
  created_by_name: string | null
  created_at: string
  updated_at: string
}

// ---------------------------------------------------------------------------------------
// Notifications, documents, audit, reports
// ---------------------------------------------------------------------------------------

export interface Notification {
  id: string
  notification_type: string
  channel: 'IN_APP' | 'EMAIL' | 'SMS'
  subject: string
  body: string
  action_url: string
  status: string
  context: Record<string, string>
  created_at: string
  read_at: string | null
  is_read: boolean
}

export interface DocumentMeta {
  id: string
  original_filename: string
  content_type: string
  size_bytes: number
  status: 'PENDING' | 'AVAILABLE' | 'DELETED'
  field_key: string
  created_at: string
  uploaded_at: string | null
}

export interface UploadTicket {
  document: DocumentMeta
  upload: { url: string; method: string; headers: Record<string, string>; expires_in: number }
}

export interface AuditEntry {
  id: string
  action: string
  actor_type: 'USER' | 'PATIENT' | 'SYSTEM'
  actor_name: string
  resource_type: string
  resource_id: string
  metadata: Record<string, unknown>
  ip_address: string | null
  request_id: string
  created_at: string
}

export interface DashboardReport {
  range: { start: string; end: string }
  patients: { total: number; active: number; archived: number }
  assignments: { pending: number; overdue: number; completed: number; total: number }
  submissions: { today: number; awaiting_review: number; total: number }
  completion_rate: number
  series: {
    submissions: { date: string; count: number }[]
    assignments: { date: string; assigned: number; completed: number }[]
  }
  by_form: {
    form_name: string
    assigned: number
    completed: number
    overdue: number
    completion_rate: number
  }[]
  recent_submissions: Submission[]
}

export interface ActivityReport {
  results: {
    patient_id: string
    patient_number: string
    name: string
    status: PatientStatus
    assigned: number
    completed: number
    overdue: number
    submissions: number
    completion_rate: number
  }[]
}

export interface SubmissionReport {
  range: { start: string; end: string }
  total: number
  reviewed: number
  by_form: { form_name: string; count: number }[]
  average_review_hours: number | null
}

// ---------------------------------------------------------------------------------------
// Patient portal
// ---------------------------------------------------------------------------------------

export interface PatientProfile {
  id: string
  patient_number: string
  first_name: string
  last_name: string
  full_name: string
  date_of_birth: string | null
  phone: string
  email: string
  address: string
  emergency_contact_name: string
  emergency_contact_phone: string
  organization_name: string
}

export interface PortalAssignment {
  id: string
  form_name: string
  form_description: string
  status: AssignmentStatus
  priority: AssignmentPriority
  instructions: string
  assigned_at: string
  due_at: string | null
  expires_at: string | null
  submitted_at: string | null
  is_overdue: boolean
}

export interface PortalDashboard {
  patient: PatientProfile
  counts: { pending: number; due_today: number; overdue: number; in_progress: number }
  pending: PortalAssignment[]
  recent_submissions: Submission[]
}

export interface PortalAssignmentDetail {
  assignment: PortalAssignment
  form: {
    id: string
    name: string
    description: string
    version: number
    schema: FormSchema
  }
  draft: SubmissionDraft | null
  can_submit: boolean
  last_submission: SubmissionDetail | null
  reopen_reason: string
}

export interface AccessChallenge {
  id: string
  channel: AccessChannel
  destination_hint: string
  expires_at: string
  debug_code: string | null
}

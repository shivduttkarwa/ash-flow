import { Badge, type BadgeProps } from '@/components/ui/badge'
import type {
  AssignmentPriority,
  AssignmentStatus,
  FormStatus,
  PatientStatus,
  SubmissionStatus,
} from '@/types/api'

type Variant = NonNullable<BadgeProps['variant']>

const ASSIGNMENT: Record<AssignmentStatus, { label: string; variant: Variant }> = {
  PENDING: { label: 'Pending', variant: 'muted' },
  IN_PROGRESS: { label: 'In progress', variant: 'info' },
  SUBMITTED: { label: 'Submitted', variant: 'primary' },
  UNDER_REVIEW: { label: 'Under review', variant: 'info' },
  REVIEWED: { label: 'Reviewed', variant: 'success' },
  OVERDUE: { label: 'Overdue', variant: 'danger' },
  EXPIRED: { label: 'Expired', variant: 'muted' },
  CANCELLED: { label: 'Cancelled', variant: 'muted' },
  REOPENED: { label: 'Reopened', variant: 'warning' },
}

const SUBMISSION: Record<SubmissionStatus, { label: string; variant: Variant }> = {
  SUBMITTED: { label: 'Awaiting review', variant: 'primary' },
  UNDER_REVIEW: { label: 'Under review', variant: 'info' },
  REVIEWED: { label: 'Reviewed', variant: 'success' },
  SUPERSEDED: { label: 'Superseded', variant: 'muted' },
}

const PATIENT: Record<PatientStatus, { label: string; variant: Variant }> = {
  ACTIVE: { label: 'Active', variant: 'success' },
  INACTIVE: { label: 'Inactive', variant: 'muted' },
  ARCHIVED: { label: 'Archived', variant: 'muted' },
}

const FORM: Record<FormStatus, { label: string; variant: Variant }> = {
  DRAFT: { label: 'Draft', variant: 'warning' },
  PUBLISHED: { label: 'Published', variant: 'success' },
  ARCHIVED: { label: 'Archived', variant: 'muted' },
}

const PRIORITY: Record<AssignmentPriority, { label: string; variant: Variant }> = {
  LOW: { label: 'Low', variant: 'muted' },
  NORMAL: { label: 'Normal', variant: 'outline' },
  HIGH: { label: 'High', variant: 'danger' },
}

export function AssignmentStatusBadge({ status }: { status: AssignmentStatus }) {
  const entry = ASSIGNMENT[status] ?? { label: status, variant: 'muted' as Variant }
  return <Badge variant={entry.variant}>{entry.label}</Badge>
}

export function SubmissionStatusBadge({ status }: { status: SubmissionStatus }) {
  const entry = SUBMISSION[status] ?? { label: status, variant: 'muted' as Variant }
  return <Badge variant={entry.variant}>{entry.label}</Badge>
}

export function PatientStatusBadge({ status }: { status: PatientStatus }) {
  const entry = PATIENT[status] ?? { label: status, variant: 'muted' as Variant }
  return <Badge variant={entry.variant}>{entry.label}</Badge>
}

export function FormStatusBadge({ status }: { status: FormStatus }) {
  const entry = FORM[status] ?? { label: status, variant: 'muted' as Variant }
  return <Badge variant={entry.variant}>{entry.label}</Badge>
}

export function PriorityBadge({ priority }: { priority: AssignmentPriority }) {
  const entry = PRIORITY[priority] ?? { label: priority, variant: 'muted' as Variant }
  if (priority === 'NORMAL') return null
  return <Badge variant={entry.variant}>{entry.label}</Badge>
}

export const ASSIGNMENT_STATUS_OPTIONS = (
  Object.entries(ASSIGNMENT) as [AssignmentStatus, { label: string }][]
).map(([value, { label }]) => ({ value, label }))

export const SUBMISSION_STATUS_OPTIONS = (
  Object.entries(SUBMISSION) as [SubmissionStatus, { label: string }][]
).map(([value, { label }]) => ({ value, label }))

import { format, formatDistanceToNowStrict, isToday, isTomorrow, isYesterday } from 'date-fns'

import type { AnswerValue, FormField } from '@/types/api'

export function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? null : parsed
}

export function formatDate(value: string | null | undefined, fallback = '—'): string {
  const date = parseDate(value)
  return date ? format(date, 'd MMM yyyy') : fallback
}

export function formatDateTime(value: string | null | undefined, fallback = '—'): string {
  const date = parseDate(value)
  return date ? format(date, "d MMM yyyy 'at' h:mm a") : fallback
}

export function formatTime(value: string | null | undefined, fallback = '—'): string {
  const date = parseDate(value)
  return date ? format(date, 'h:mm a') : fallback
}

/** "Today at 6:00 pm", "Overdue by 3 days", "in 2 days" — the phrasing a human would use. */
export function formatDueDate(value: string | null | undefined): string {
  const date = parseDate(value)
  if (!date) return 'No due date'
  if (isToday(date)) return `Today at ${format(date, 'h:mm a')}`
  if (isTomorrow(date)) return `Tomorrow at ${format(date, 'h:mm a')}`
  if (isYesterday(date)) return `Yesterday at ${format(date, 'h:mm a')}`
  return format(date, "d MMM 'at' h:mm a")
}

export function formatRelative(value: string | null | undefined, fallback = '—'): string {
  const date = parseDate(value)
  if (!date) return fallback
  const distance = formatDistanceToNowStrict(date)
  return date.getTime() > Date.now() ? `in ${distance}` : `${distance} ago`
}

export function formatOverdue(value: string | null | undefined): string {
  const date = parseDate(value)
  if (!date) return ''
  return `Overdue by ${formatDistanceToNowStrict(date)}`
}

export function toDateTimeLocalValue(value: string | null | undefined): string {
  const date = parseDate(value)
  if (!date) return ''
  const offset = date.getTimezoneOffset() * 60000
  return new Date(date.getTime() - offset).toISOString().slice(0, 16)
}

export function fromDateTimeLocalValue(value: string): string | null {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date.toISOString()
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return `${Math.round(value * 10) / 10}%`
}

const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export function weekdayName(index: number | null | undefined): string {
  if (index === null || index === undefined) return '—'
  return WEEKDAYS[index] ?? '—'
}

export const WEEKDAY_OPTIONS = WEEKDAYS.map((label, value) => ({ value, label }))

/**
 * Renders a stored answer the way the question asked for it. Used by the submission
 * viewer, the comparison table and the read-only summary in the portal, so a value is
 * never shown as a raw JSON blob.
 */
export function formatAnswer(field: FormField, value: AnswerValue): string {
  if (value === null || value === undefined || value === '') return '—'

  switch (field.type) {
    case 'yes_no':
      return value === true ? 'Yes' : 'No'
    case 'checkbox':
      return value === true ? 'Checked' : 'Not checked'
    case 'radio':
    case 'select': {
      const option = field.options.find((entry) => entry.value === String(value))
      return option?.label ?? String(value)
    }
    case 'multiselect': {
      const values = Array.isArray(value) ? value : [String(value)]
      if (values.length === 0) return '—'
      return values
        .map((entry) => field.options.find((option) => option.value === entry)?.label ?? entry)
        .join(', ')
    }
    case 'date':
      return formatDate(String(value))
    case 'datetime':
      return formatDateTime(String(value))
    case 'time':
      return String(value)
    case 'rating': {
      const max = field.validation.max_rating ?? 5
      return `${value} of ${max}`
    }
    case 'file': {
      const files = Array.isArray(value) ? value : [String(value)]
      return `${files.length} file${files.length === 1 ? '' : 's'}`
    }
    case 'number':
    case 'decimal':
      return field.unit ? `${value} ${field.unit}` : String(value)
    default:
      return String(value)
  }
}

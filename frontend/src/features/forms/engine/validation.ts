/**
 * Client-side answer validation.
 *
 * The same rules the server enforces, run locally for immediate feedback. Nothing here is
 * trusted — a submit that passes this can still be rejected by the backend, and the UI is
 * built to surface those server errors on the right fields.
 */

import type { AnswerMap, AnswerValue, FormField, FormSchema } from '@/types/api'

import { visibleFieldKeys } from './conditions'

export type FieldErrors = Record<string, string>

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const PHONE_RE = /^\+?[0-9 ()\-]{6,32}$/

export function isValueEmpty(value: AnswerValue): boolean {
  if (value === null || value === undefined) return true
  if (typeof value === 'string') return value.trim() === ''
  if (Array.isArray(value)) return value.length === 0
  return false
}

function pretty(value: number): string {
  return Number.isInteger(value) ? String(value) : String(value)
}

export function validateField(field: FormField, raw: AnswerValue): string | null {
  const rules = field.validation ?? {}

  if (isValueEmpty(raw)) {
    return field.required ? 'This field is required.' : null
  }

  switch (field.type) {
    case 'number':
    case 'decimal':
    case 'rating': {
      const value = Number(raw)
      if (Number.isNaN(value)) return 'Enter a number.'
      if (field.type === 'number' && !Number.isInteger(value)) return 'Enter a whole number.'
      if (rules.min !== undefined && value < rules.min) {
        return `Must be ${pretty(rules.min)} or more.`
      }
      if (rules.max !== undefined && value > rules.max) {
        return `Must be ${pretty(rules.max)} or less.`
      }
      if (field.type === 'rating') {
        const ceiling = rules.max_rating ?? 5
        if (value < 1 || value > ceiling) return `Choose a rating between 1 and ${ceiling}.`
      }
      if (field.type === 'decimal' && rules.decimal_places !== undefined) {
        const factor = 10 ** rules.decimal_places
        if (Math.round(value * factor) / factor !== value) {
          return `Use at most ${rules.decimal_places} decimal place(s).`
        }
      }
      return null
    }

    case 'email':
      return EMAIL_RE.test(String(raw)) ? null : 'Enter a valid email address.'

    case 'phone':
      return PHONE_RE.test(String(raw)) ? null : 'Enter a valid phone number.'

    case 'radio':
    case 'select':
      return field.options.some((option) => option.value === String(raw))
        ? null
        : 'Choose one of the available options.'

    case 'multiselect': {
      const values = Array.isArray(raw) ? raw : [String(raw)]
      const allowed = new Set(field.options.map((option) => option.value))
      if (values.some((value) => !allowed.has(value))) {
        return 'One or more selections are not available options.'
      }
      if (rules.min_selected !== undefined && values.length < rules.min_selected) {
        return `Choose at least ${rules.min_selected} option(s).`
      }
      if (rules.max_selected !== undefined && values.length > rules.max_selected) {
        return `Choose at most ${rules.max_selected} option(s).`
      }
      return null
    }

    case 'file': {
      const values = Array.isArray(raw) ? raw : [String(raw)]
      const max = rules.max_files ?? 3
      return values.length > max ? `Attach at most ${max} file(s).` : null
    }

    case 'date':
    case 'datetime': {
      const value = String(raw).slice(0, 10)
      if (rules.min_date && value < rules.min_date) {
        return `Must be on or after ${rules.min_date}.`
      }
      if (rules.max_date && value > rules.max_date) {
        return `Must be on or before ${rules.max_date}.`
      }
      return null
    }

    case 'text':
    case 'textarea': {
      const value = String(raw)
      if (rules.min_length !== undefined && value.length < rules.min_length) {
        return `Enter at least ${rules.min_length} characters.`
      }
      if (rules.max_length !== undefined && value.length > rules.max_length) {
        return `Enter at most ${rules.max_length} characters.`
      }
      if (rules.pattern) {
        try {
          if (!new RegExp(rules.pattern).test(value)) {
            return 'This value is not in the expected format.'
          }
        } catch {
          // A pattern that does not compile in the browser is left to the server.
        }
      }
      return null
    }

    default:
      return null
  }
}

/** Validates every currently visible field. Hidden fields are never required. */
export function validateAnswers(schema: FormSchema, answers: AnswerMap): FieldErrors {
  const visible = visibleFieldKeys(schema, answers)
  const errors: FieldErrors = {}

  for (const section of schema.sections) {
    for (const field of section.fields) {
      if (!capturesValue(field)) continue
      if (!visible.has(field.key)) continue
      const message = validateField(field, answers[field.key] ?? null)
      if (message) errors[field.key] = message
    }
  }
  return errors
}

/** Validates just one section, for "next" navigation in a multi-section form. */
export function validateSection(
  schema: FormSchema,
  sectionIndex: number,
  answers: AnswerMap,
): FieldErrors {
  const section = schema.sections[sectionIndex]
  if (!section) return {}
  const visible = visibleFieldKeys(schema, answers)
  const errors: FieldErrors = {}
  for (const field of section.fields) {
    if (!capturesValue(field) || !visible.has(field.key)) continue
    const message = validateField(field, answers[field.key] ?? null)
    if (message) errors[field.key] = message
  }
  return errors
}

const DISPLAY_ONLY = new Set(['heading', 'description'])

export function capturesValue(field: FormField): boolean {
  return !DISPLAY_ONLY.has(field.type)
}

export interface Progress {
  answered: number
  total: number
  percent: number
}

/** Progress counts only questions the patient can actually see right now. */
export function computeProgress(schema: FormSchema, answers: AnswerMap): Progress {
  const visible = visibleFieldKeys(schema, answers)
  let total = 0
  let answered = 0

  for (const section of schema.sections) {
    for (const field of section.fields) {
      if (!capturesValue(field) || !visible.has(field.key)) continue
      total += 1
      if (!isValueEmpty(answers[field.key] ?? null)) answered += 1
    }
  }
  return { answered, total, percent: total === 0 ? 0 : Math.round((answered / total) * 100) }
}

export function defaultAnswers(schema: FormSchema): AnswerMap {
  const answers: AnswerMap = {}
  for (const section of schema.sections) {
    for (const field of section.fields) {
      if (!capturesValue(field)) continue
      if (field.default !== undefined && field.default !== null) {
        answers[field.key] = field.default as AnswerValue
      }
    }
  }
  return answers
}

export function firstErrorSection(schema: FormSchema, errors: FieldErrors): number {
  const keys = new Set(Object.keys(errors))
  return schema.sections.findIndex((section) => section.fields.some((field) => keys.has(field.key)))
}

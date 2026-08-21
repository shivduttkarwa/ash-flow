/**
 * Conditional visibility — the browser half of the rule engine.
 *
 * This mirrors `apps/forms/conditions.py` exactly. The server is still the authority; this
 * copy exists so the patient sees a field appear the moment they answer the question above
 * it, rather than after a round trip.
 */

import type { AnswerMap, AnswerValue, FormSchema, VisibilityCondition, VisibilityRule } from '@/types/api'

function isEmpty(value: unknown): boolean {
  if (value === null || value === undefined) return true
  if (typeof value === 'string') return value.trim() === ''
  if (Array.isArray(value)) return value.length === 0
  if (typeof value === 'object') return Object.keys(value as object).length === 0
  return false
}

function normalise(value: unknown): unknown {
  if (typeof value === 'boolean') return value
  if (typeof value === 'number') return value
  if (typeof value === 'string') {
    const lowered = value.trim().toLowerCase()
    if (lowered === 'true') return true
    if (lowered === 'false') return false
    const asNumber = Number(value)
    if (value.trim() !== '' && !Number.isNaN(asNumber)) return asNumber
    return value.trim()
  }
  return value
}

function numeric(value: unknown): number | null {
  if (typeof value === 'boolean') return null
  const parsed = Number(value)
  return Number.isNaN(parsed) ? null : parsed
}

function compareNumeric(left: unknown, right: unknown, op: (a: number, b: number) => boolean): boolean {
  const a = numeric(left)
  const b = numeric(right)
  if (a === null || b === null) return compareText(left, right, op as never)
  return op(a, b)
}

function compareText(left: unknown, right: unknown, op: (a: string, b: string) => boolean): boolean {
  if (left === null || left === undefined || right === null || right === undefined) return false
  return op(String(left), String(right))
}

function asList(value: unknown): unknown[] {
  if (Array.isArray(value)) return value
  if (value === null || value === undefined) return []
  return [value]
}

const OPERATORS: Record<string, (left: unknown, right: unknown) => boolean> = {
  equals: (left, right) => normalise(left) === normalise(right),
  not_equals: (left, right) => normalise(left) !== normalise(right),
  is_empty: (left) => isEmpty(left),
  is_not_empty: (left) => !isEmpty(left),
  gt: (left, right) => compareNumeric(left, right, (a, b) => a > b),
  gte: (left, right) => compareNumeric(left, right, (a, b) => a >= b),
  lt: (left, right) => compareNumeric(left, right, (a, b) => a < b),
  lte: (left, right) => compareNumeric(left, right, (a, b) => a <= b),
  before: (left, right) => compareText(left, right, (a, b) => a < b),
  after: (left, right) => compareText(left, right, (a, b) => a > b),
  contains: (left, right) =>
    Array.isArray(left)
      ? left.some((item) => normalise(item) === normalise(right))
      : String(left ?? '')
          .toLowerCase()
          .includes(String(right ?? '').toLowerCase()),
  not_contains: (left, right) => !OPERATORS.contains(left, right),
  in: (left, right) => asList(right).some((item) => normalise(left) === normalise(item)),
  not_in: (left, right) => !asList(right).some((item) => normalise(left) === normalise(item)),
}

export function evaluateCondition(condition: VisibilityCondition, answers: AnswerMap): boolean {
  const handler = OPERATORS[condition.operator]
  if (!handler) return true
  return Boolean(handler(answers[condition.field], condition.value))
}

export function evaluateRule(rule: VisibilityRule | null | undefined, answers: AnswerMap): boolean {
  if (!rule || !rule.conditions || rule.conditions.length === 0) return true
  const results = rule.conditions.map((condition) => evaluateCondition(condition, answers))
  return rule.match === 'any' ? results.some(Boolean) : results.every(Boolean)
}

/** Keys of every field currently visible, following chained dependencies. */
export function visibleFieldKeys(schema: FormSchema, answers: AnswerMap): Set<string> {
  const byKey = new Map(
    schema.sections.flatMap((section) => section.fields.map((field) => [field.key, field] as const)),
  )
  const visible = new Set<string>()

  const resolve = (key: string, seen: Set<string>): boolean => {
    const field = byKey.get(key)
    if (!field || seen.has(key)) return false
    if (!evaluateRule(field.visibility, answers)) return false
    for (const condition of field.visibility?.conditions ?? []) {
      if (byKey.has(condition.field) && !resolve(condition.field, new Set([...seen, key]))) {
        return false
      }
    }
    return true
  }

  for (const section of schema.sections) {
    const sectionVisible = evaluateRule(section.visibility, answers)
    for (const field of section.fields) {
      if (sectionVisible && resolve(field.key, new Set())) visible.add(field.key)
    }
  }
  return visible
}

export function visibleSectionKeys(schema: FormSchema, answers: AnswerMap): Set<string> {
  return new Set(
    schema.sections
      .filter((section) => evaluateRule(section.visibility, answers))
      .map((section) => section.key),
  )
}

/** Strips answers for fields the patient cannot currently see, mirroring the server. */
export function pruneHiddenAnswers(schema: FormSchema, answers: AnswerMap): AnswerMap {
  const visible = visibleFieldKeys(schema, answers)
  const pruned: AnswerMap = {}
  for (const [key, value] of Object.entries(answers)) {
    if (visible.has(key)) pruned[key] = value as AnswerValue
  }
  return pruned
}

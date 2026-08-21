import { describe, expect, it } from 'vitest'

import type { FormField, FormSchema } from '@/types/api'

import { evaluateRule, pruneHiddenAnswers, visibleFieldKeys } from './conditions'

function field(key: string, overrides: Partial<FormField> = {}): FormField {
  return {
    key,
    type: 'text',
    label: key,
    help_text: '',
    placeholder: '',
    unit: '',
    required: false,
    options: [],
    validation: {},
    visibility: null,
    ...overrides,
  }
}

function schema(...fields: FormField[]): FormSchema {
  return {
    sections: [{ key: 'main', title: 'Main', description: '', visibility: null, fields }],
  }
}

describe('evaluateRule', () => {
  it('treats a missing rule as always visible', () => {
    expect(evaluateRule(null, {})).toBe(true)
    expect(evaluateRule({ match: 'all', conditions: [] }, {})).toBe(true)
  })

  it('matches booleans however they are stored', () => {
    const rule = {
      match: 'all' as const,
      conditions: [{ field: 'flag', operator: 'equals' as const, value: true }],
    }
    expect(evaluateRule(rule, { flag: true })).toBe(true)
    expect(evaluateRule(rule, { flag: 'true' })).toBe(true)
    expect(evaluateRule(rule, { flag: false })).toBe(false)
    expect(evaluateRule(rule, {})).toBe(false)
  })

  it('compares numbers numerically, not as strings', () => {
    const rule = {
      match: 'all' as const,
      conditions: [{ field: 'weight', operator: 'gt' as const, value: 9 }],
    }
    expect(evaluateRule(rule, { weight: 10 })).toBe(true)
    expect(evaluateRule(rule, { weight: '10' })).toBe(true)
    expect(evaluateRule(rule, { weight: 8 })).toBe(false)
  })

  it('supports any-match', () => {
    const rule = {
      match: 'any' as const,
      conditions: [
        { field: 'a', operator: 'equals' as const, value: 'x' },
        { field: 'b', operator: 'equals' as const, value: 'y' },
      ],
    }
    expect(evaluateRule(rule, { a: 'x', b: 'z' })).toBe(true)
    expect(evaluateRule(rule, { a: 'z', b: 'z' })).toBe(false)
  })

  it('handles contains on a multiselect and on text', () => {
    const rule = {
      match: 'all' as const,
      conditions: [{ field: 'symptoms', operator: 'contains' as const, value: 'fatigue' }],
    }
    expect(evaluateRule(rule, { symptoms: ['fatigue', 'dizziness'] })).toBe(true)
    expect(evaluateRule(rule, { symptoms: ['dizziness'] })).toBe(false)
    expect(evaluateRule(rule, { symptoms: 'severe fatigue' })).toBe(true)
  })

  it('handles emptiness operators', () => {
    const empty = {
      match: 'all' as const,
      conditions: [{ field: 'note', operator: 'is_empty' as const }],
    }
    expect(evaluateRule(empty, { note: '' })).toBe(true)
    expect(evaluateRule(empty, { note: '  ' })).toBe(true)
    expect(evaluateRule(empty, { note: 'something' })).toBe(false)
  })
})

describe('visibleFieldKeys', () => {
  const definition = schema(
    field('taking_medication', { type: 'yes_no' }),
    field('medication_name', {
      visibility: {
        match: 'all',
        conditions: [{ field: 'taking_medication', operator: 'equals', value: true }],
      },
    }),
    field('dose_changed', {
      type: 'yes_no',
      visibility: {
        match: 'all',
        conditions: [{ field: 'medication_name', operator: 'is_not_empty' }],
      },
    }),
  )

  it('hides a conditional field until its condition is met', () => {
    expect(visibleFieldKeys(definition, {})).toEqual(new Set(['taking_medication']))
  })

  it('reveals the field once the condition passes', () => {
    const visible = visibleFieldKeys(definition, { taking_medication: true })
    expect(visible.has('medication_name')).toBe(true)
  })

  it('hides a grandchild when its parent is hidden, even if it has a value', () => {
    const visible = visibleFieldKeys(definition, {
      taking_medication: false,
      medication_name: 'Perindopril',
    })
    expect(visible.has('medication_name')).toBe(false)
    expect(visible.has('dose_changed')).toBe(false)
  })

  it('shows a whole chain when every step passes', () => {
    const visible = visibleFieldKeys(definition, {
      taking_medication: true,
      medication_name: 'Perindopril',
    })
    expect(visible).toEqual(new Set(['taking_medication', 'medication_name', 'dose_changed']))
  })
})

describe('pruneHiddenAnswers', () => {
  it('drops answers for fields the patient cannot see', () => {
    const definition = schema(
      field('taking_medication', { type: 'yes_no' }),
      field('medication_name', {
        visibility: {
          match: 'all',
          conditions: [{ field: 'taking_medication', operator: 'equals', value: true }],
        },
      }),
    )

    const pruned = pruneHiddenAnswers(definition, {
      taking_medication: false,
      medication_name: 'Should not survive',
    })

    expect(pruned).toEqual({ taking_medication: false })
  })
})

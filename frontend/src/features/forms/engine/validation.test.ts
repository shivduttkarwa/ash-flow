import { describe, expect, it } from 'vitest'

import type { FormField, FormSchema } from '@/types/api'

import { computeProgress, validateAnswers, validateField, validateSection } from './validation'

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

const schema: FormSchema = {
  sections: [
    {
      key: 'vitals',
      title: 'Vitals',
      description: '',
      visibility: null,
      fields: [
        field('weight', {
          type: 'decimal',
          required: true,
          validation: { min: 20, max: 300 },
        }),
        field('blood_pressure', {
          required: true,
          validation: { pattern: '^\\d{2,3}/\\d{2,3}$' },
        }),
      ],
    },
    {
      key: 'medication',
      title: 'Medication',
      description: '',
      visibility: null,
      fields: [
        field('taking_medication', { type: 'yes_no', required: true }),
        field('medication_name', {
          required: true,
          visibility: {
            match: 'all',
            conditions: [{ field: 'taking_medication', operator: 'equals', value: true }],
          },
        }),
      ],
    },
  ],
}

describe('validateField', () => {
  it('requires a value only when the field is required', () => {
    expect(validateField(field('a', { required: true }), '')).toBe('This field is required.')
    expect(validateField(field('a'), '')).toBeNull()
  })

  it('enforces numeric bounds', () => {
    const weight = field('weight', { type: 'decimal', validation: { min: 20, max: 300 } })
    expect(validateField(weight, 10)).toMatch(/20 or more/)
    expect(validateField(weight, 500)).toMatch(/300 or less/)
    expect(validateField(weight, 72.5)).toBeNull()
  })

  it('requires whole numbers for the number type', () => {
    const count = field('count', { type: 'number' })
    expect(validateField(count, 1.5)).toMatch(/whole number/)
    expect(validateField(count, 2)).toBeNull()
  })

  it('enforces a regular expression pattern', () => {
    const bp = field('bp', { validation: { pattern: '^\\d{2,3}/\\d{2,3}$' } })
    expect(validateField(bp, 'high')).toMatch(/expected format/)
    expect(validateField(bp, '130/85')).toBeNull()
  })

  it('validates email and phone shapes', () => {
    expect(validateField(field('e', { type: 'email' }), 'nope')).toMatch(/valid email/)
    expect(validateField(field('e', { type: 'email' }), 'a@b.co')).toBeNull()
    expect(validateField(field('p', { type: 'phone' }), 'abc')).toMatch(/valid phone/)
    expect(validateField(field('p', { type: 'phone' }), '+61 400 000 000')).toBeNull()
  })

  it('restricts a choice to the available options', () => {
    const choice = field('c', {
      type: 'radio',
      options: [
        { value: 'good', label: 'Good' },
        { value: 'poor', label: 'Poor' },
      ],
    })
    expect(validateField(choice, 'amazing')).toMatch(/available options/)
    expect(validateField(choice, 'good')).toBeNull()
  })

  it('enforces multiselect bounds', () => {
    const symptoms = field('s', {
      type: 'multiselect',
      options: [
        { value: 'a', label: 'A' },
        { value: 'b', label: 'B' },
        { value: 'c', label: 'C' },
      ],
      validation: { min_selected: 2, max_selected: 2 },
    })
    expect(validateField(symptoms, ['a'])).toMatch(/at least 2/)
    expect(validateField(symptoms, ['a', 'b', 'c'])).toMatch(/at most 2/)
    expect(validateField(symptoms, ['a', 'b'])).toBeNull()
  })

  it('enforces rating bounds', () => {
    const rating = field('r', { type: 'rating', validation: { max_rating: 5 } })
    expect(validateField(rating, 9)).toMatch(/between 1 and 5/)
    expect(validateField(rating, 4)).toBeNull()
  })

  it('enforces text length limits', () => {
    const note = field('n', { validation: { min_length: 3, max_length: 5 } })
    expect(validateField(note, 'ab')).toMatch(/at least 3/)
    expect(validateField(note, 'abcdef')).toMatch(/at most 5/)
    expect(validateField(note, 'abcd')).toBeNull()
  })
})

describe('validateAnswers', () => {
  const complete = {
    weight: 72.5,
    blood_pressure: '130/85',
    taking_medication: true,
    medication_name: 'Perindopril',
  }

  it('accepts a complete set of answers', () => {
    expect(validateAnswers(schema, complete)).toEqual({})
  })

  it('reports every missing required field', () => {
    const errors = validateAnswers(schema, {})
    expect(Object.keys(errors).sort()).toEqual([
      'blood_pressure',
      'taking_medication',
      'weight',
    ])
  })

  it('does not require a hidden conditional field', () => {
    const errors = validateAnswers(schema, {
      weight: 72.5,
      blood_pressure: '130/85',
      taking_medication: false,
    })
    expect(errors).toEqual({})
  })

  it('requires a conditional field once it becomes visible', () => {
    const errors = validateAnswers(schema, {
      weight: 72.5,
      blood_pressure: '130/85',
      taking_medication: true,
    })
    expect(errors).toHaveProperty('medication_name')
  })
})

describe('validateSection', () => {
  it('checks only the given section', () => {
    const errors = validateSection(schema, 0, {})
    expect(Object.keys(errors).sort()).toEqual(['blood_pressure', 'weight'])
    expect(errors).not.toHaveProperty('taking_medication')
  })
})

describe('computeProgress', () => {
  it('counts only questions that are currently visible', () => {
    const hidden = computeProgress(schema, { taking_medication: false })
    expect(hidden.total).toBe(3)
    expect(hidden.answered).toBe(1)

    const shown = computeProgress(schema, { taking_medication: true })
    expect(shown.total).toBe(4)
  })

  it('reports a percentage', () => {
    const progress = computeProgress(schema, {
      weight: 70,
      blood_pressure: '120/80',
      taking_medication: false,
    })
    expect(progress.percent).toBe(100)
  })
})

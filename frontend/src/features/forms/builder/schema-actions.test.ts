import { describe, expect, it } from 'vitest'

import type { FormSchema } from '@/types/api'

import {
  addField,
  addSection,
  allFieldKeys,
  countQuestions,
  duplicateField,
  moveField,
  moveSection,
  precedingFields,
  removeField,
  removeSection,
  renameFieldKey,
  transferField,
  updateField,
} from './schema-actions'

function base(): FormSchema {
  return {
    sections: [
      {
        key: 'section_1',
        title: 'Section 1',
        description: '',
        visibility: null,
        fields: [],
      },
    ],
  }
}

function withThreeFields(): FormSchema {
  let schema = base()
  schema = addField(schema, 0, 'yes_no', 'Taking medication').schema
  schema = addField(schema, 0, 'text', 'Medication name').schema
  schema = addField(schema, 0, 'decimal', 'Weight').schema
  return schema
}

describe('addField', () => {
  it('creates a unique key derived from the label', () => {
    const { schema, fieldKey } = addField(base(), 0, 'text', 'Blood pressure')
    expect(fieldKey).toBe('blood_pressure')
    expect(schema.sections[0].fields[0].label).toBe('Blood pressure')
  })

  it('does not reuse a key that already exists', () => {
    let schema = base()
    schema = addField(schema, 0, 'text', 'Weight').schema
    const second = addField(schema, 0, 'text', 'Weight')
    expect(second.fieldKey).toBe('weight_2')
  })

  it('seeds options for choice fields so they are publishable straight away', () => {
    const { schema } = addField(base(), 0, 'radio', 'How do you feel?')
    expect(schema.sections[0].fields[0].options.length).toBeGreaterThan(0)
  })

  it('seeds sensible file and rating defaults', () => {
    const file = addField(base(), 0, 'file', 'Upload').schema.sections[0].fields[0]
    expect(file.validation.max_files).toBe(3)
    expect(file.validation.max_file_size_mb).toBe(10)

    const rating = addField(base(), 0, 'rating', 'Score').schema.sections[0].fields[0]
    expect(rating.validation.max_rating).toBe(5)
  })
})

describe('moveField', () => {
  it('reorders within a section', () => {
    const schema = moveField(withThreeFields(), 0, 0, 2)
    expect(schema.sections[0].fields.map((f) => f.key)).toEqual([
      'medication_name',
      'weight',
      'taking_medication',
    ])
  })

  it('ignores an out-of-range move', () => {
    const schema = withThreeFields()
    const before = schema.sections[0].fields.map((f) => f.key)
    expect(moveField(schema, 0, 0, 9).sections[0].fields.map((f) => f.key)).toEqual(before)
  })
})

describe('transferField', () => {
  it('moves a field into another section', () => {
    let schema = withThreeFields()
    schema = addSection(schema)
    schema = transferField(schema, { section: 0, field: 2 }, { section: 1, field: 0 })

    expect(schema.sections[0].fields).toHaveLength(2)
    expect(schema.sections[1].fields.map((f) => f.key)).toEqual(['weight'])
  })
})

describe('duplicateField', () => {
  it('inserts a copy directly after the original with a fresh key', () => {
    const schema = withThreeFields()
    const { schema: next, fieldKey } = duplicateField(schema, 0, 0)

    expect(next.sections[0].fields.map((f) => f.key)).toEqual([
      'taking_medication',
      fieldKey,
      'medication_name',
      'weight',
    ])
    expect(fieldKey).not.toBe('taking_medication')
    expect(next.sections[0].fields[1].label).toContain('copy')
  })
})

describe('conditions', () => {
  function withCondition(): FormSchema {
    let schema = withThreeFields()
    schema = updateField(schema, 0, 1, {
      visibility: {
        match: 'all',
        conditions: [{ field: 'taking_medication', operator: 'equals', value: true }],
      },
    })
    return schema
  }

  it('only offers earlier questions as condition sources', () => {
    const schema = withThreeFields()
    expect(precedingFields(schema, 0, 0)).toHaveLength(0)
    expect(precedingFields(schema, 0, 2).map((f) => f.key)).toEqual([
      'taking_medication',
      'medication_name',
    ])
  })

  it('drops conditions that point at a deleted field', () => {
    const schema = removeField(withCondition(), 0, 0)
    expect(schema.sections[0].fields[0].visibility).toBeNull()
  })

  it('drops conditions when a whole section is deleted', () => {
    let schema = withCondition()
    schema = addSection(schema)
    schema = addField(schema, 1, 'text', 'Notes').schema
    schema = updateField(schema, 1, 0, {
      visibility: {
        match: 'all',
        conditions: [{ field: 'weight', operator: 'gt', value: 100 }],
      },
    })

    const pruned = removeSection(schema, 0)
    expect(pruned.sections[0].fields[0].visibility).toBeNull()
  })

  it('rewrites conditions when a field key is renamed', () => {
    const schema = renameFieldKey(withCondition(), 'taking_medication', 'on_medication')
    expect(schema.sections[0].fields[0].key).toBe('on_medication')
    expect(schema.sections[0].fields[1].visibility?.conditions[0].field).toBe('on_medication')
  })
})

describe('sections', () => {
  it('adds sections with unique keys', () => {
    const schema = addSection(addSection(base()))
    expect(new Set(schema.sections.map((s) => s.key)).size).toBe(3)
  })

  it('reorders sections', () => {
    let schema = addSection(base())
    schema = moveSection(schema, 0, 1)
    expect(schema.sections[0].key).not.toBe('section_1')
  })
})

describe('helpers', () => {
  it('counts only questions that capture a value', () => {
    let schema = withThreeFields()
    schema = addField(schema, 0, 'heading', 'A heading').schema
    expect(countQuestions(schema)).toBe(3)
  })

  it('collects every field key across sections', () => {
    let schema = withThreeFields()
    schema = addSection(schema)
    schema = addField(schema, 1, 'text', 'Notes').schema
    expect(allFieldKeys(schema)).toEqual(
      new Set(['taking_medication', 'medication_name', 'weight', 'notes']),
    )
  })
})

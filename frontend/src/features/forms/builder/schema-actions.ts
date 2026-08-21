/**
 * Pure schema edits used by the builder.
 *
 * Keeping these as plain functions (rather than component state juggling) means the
 * builder's behaviour — reordering, duplicating, key uniqueness, condition cleanup — is
 * testable without rendering anything.
 */

import { moveItem, toFieldKey } from '@/lib/utils'
import type { FieldType, FormField, FormSchema, FormSection } from '@/types/api'

export const DISPLAY_ONLY_TYPES: FieldType[] = ['heading', 'description']

export function capturesValue(type: FieldType): boolean {
  return !DISPLAY_ONLY_TYPES.includes(type)
}

export function allFieldKeys(schema: FormSchema): Set<string> {
  return new Set(schema.sections.flatMap((section) => section.fields.map((field) => field.key)))
}

export function allSectionKeys(schema: FormSchema): Set<string> {
  return new Set(schema.sections.map((section) => section.key))
}

/** Fields that appear before the given field, i.e. the only valid condition sources. */
export function precedingFields(
  schema: FormSchema,
  sectionIndex: number,
  fieldIndex: number,
): FormField[] {
  const preceding: FormField[] = []
  schema.sections.forEach((section, sIndex) => {
    section.fields.forEach((field, fIndex) => {
      if (sIndex < sectionIndex || (sIndex === sectionIndex && fIndex < fieldIndex)) {
        if (capturesValue(field.type)) preceding.push(field)
      }
    })
  })
  return preceding
}

export function makeField(type: FieldType, label: string, existingKeys: Set<string>): FormField {
  const base: FormField = {
    key: toFieldKey(label, existingKeys),
    type,
    label,
    help_text: '',
    placeholder: '',
    unit: '',
    required: false,
    options: [],
    validation: {},
    visibility: null,
  }

  if (type === 'radio' || type === 'select' || type === 'multiselect') {
    base.options = [
      { value: 'option_1', label: 'Option 1' },
      { value: 'option_2', label: 'Option 2' },
    ]
  }
  if (type === 'rating') base.validation = { max_rating: 5 }
  if (type === 'file') base.validation = { max_files: 3, max_file_size_mb: 10 }
  if (type === 'textarea') base.rows = 4
  if (DISPLAY_ONLY_TYPES.includes(type)) base.content = ''

  return base
}

export function makeSection(existingKeys: Set<string>, index: number): FormSection {
  const title = `Section ${index + 1}`
  return {
    key: toFieldKey(title, existingKeys),
    title,
    description: '',
    visibility: null,
    fields: [],
  }
}

export function addSection(schema: FormSchema): FormSchema {
  return {
    sections: [...schema.sections, makeSection(allSectionKeys(schema), schema.sections.length)],
  }
}

export function removeSection(schema: FormSchema, index: number): FormSchema {
  const removed = schema.sections[index]
  if (!removed) return schema
  const removedKeys = new Set(removed.fields.map((field) => field.key))
  const next = { sections: schema.sections.filter((_, i) => i !== index) }
  return dropConditionsReferencing(next, removedKeys)
}

export function moveSection(schema: FormSchema, from: number, to: number): FormSchema {
  return { sections: moveItem(schema.sections, from, to) }
}

export function updateSection(
  schema: FormSchema,
  index: number,
  patch: Partial<FormSection>,
): FormSchema {
  return {
    sections: schema.sections.map((section, i) => (i === index ? { ...section, ...patch } : section)),
  }
}

export function addField(
  schema: FormSchema,
  sectionIndex: number,
  type: FieldType,
  label?: string,
): { schema: FormSchema; fieldKey: string } {
  const field = makeField(type, label ?? defaultLabelFor(type), allFieldKeys(schema))
  return {
    fieldKey: field.key,
    schema: {
      sections: schema.sections.map((section, i) =>
        i === sectionIndex ? { ...section, fields: [...section.fields, field] } : section,
      ),
    },
  }
}

export function updateField(
  schema: FormSchema,
  sectionIndex: number,
  fieldIndex: number,
  patch: Partial<FormField>,
): FormSchema {
  return {
    sections: schema.sections.map((section, i) =>
      i === sectionIndex
        ? {
            ...section,
            fields: section.fields.map((field, j) =>
              j === fieldIndex ? { ...field, ...patch } : field,
            ),
          }
        : section,
    ),
  }
}

export function removeField(
  schema: FormSchema,
  sectionIndex: number,
  fieldIndex: number,
): FormSchema {
  const removed = schema.sections[sectionIndex]?.fields[fieldIndex]
  if (!removed) return schema
  const next = {
    sections: schema.sections.map((section, i) =>
      i === sectionIndex
        ? { ...section, fields: section.fields.filter((_, j) => j !== fieldIndex) }
        : section,
    ),
  }
  return dropConditionsReferencing(next, new Set([removed.key]))
}

export function duplicateField(
  schema: FormSchema,
  sectionIndex: number,
  fieldIndex: number,
): { schema: FormSchema; fieldKey: string } {
  const source = schema.sections[sectionIndex]?.fields[fieldIndex]
  if (!source) return { schema, fieldKey: '' }

  const copy: FormField = {
    ...structuredClone(source),
    key: toFieldKey(`${source.label} copy`, allFieldKeys(schema)),
    label: `${source.label} (copy)`,
  }

  return {
    fieldKey: copy.key,
    schema: {
      sections: schema.sections.map((section, i) =>
        i === sectionIndex
          ? {
              ...section,
              fields: [
                ...section.fields.slice(0, fieldIndex + 1),
                copy,
                ...section.fields.slice(fieldIndex + 1),
              ],
            }
          : section,
      ),
    },
  }
}

export function moveField(
  schema: FormSchema,
  sectionIndex: number,
  from: number,
  to: number,
): FormSchema {
  return {
    sections: schema.sections.map((section, i) =>
      i === sectionIndex ? { ...section, fields: moveItem(section.fields, from, to) } : section,
    ),
  }
}

/** Moves a field between sections, used by drag and drop across section boundaries. */
export function transferField(
  schema: FormSchema,
  from: { section: number; field: number },
  to: { section: number; field: number },
): FormSchema {
  if (from.section === to.section) return moveField(schema, from.section, from.field, to.field)

  const moving = schema.sections[from.section]?.fields[from.field]
  if (!moving) return schema

  const sections = schema.sections.map((section, index) => {
    if (index === from.section) {
      return { ...section, fields: section.fields.filter((_, j) => j !== from.field) }
    }
    return section
  })

  const target = sections[to.section]
  if (!target) return schema
  const insertAt = Math.max(0, Math.min(to.field, target.fields.length))
  sections[to.section] = {
    ...target,
    fields: [...target.fields.slice(0, insertAt), moving, ...target.fields.slice(insertAt)],
  }

  return { sections }
}

/** Renaming a field key rewrites any condition that referenced the old one. */
export function renameFieldKey(schema: FormSchema, oldKey: string, newKey: string): FormSchema {
  return {
    sections: schema.sections.map((section) => ({
      ...section,
      visibility: rewriteRule(section.visibility, oldKey, newKey),
      fields: section.fields.map((field) => ({
        ...field,
        key: field.key === oldKey ? newKey : field.key,
        visibility: rewriteRule(field.visibility, oldKey, newKey),
      })),
    })),
  }
}

function rewriteRule(
  rule: FormField['visibility'],
  oldKey: string,
  newKey: string,
): FormField['visibility'] {
  if (!rule) return rule
  return {
    ...rule,
    conditions: rule.conditions.map((condition) =>
      condition.field === oldKey ? { ...condition, field: newKey } : condition,
    ),
  }
}

/** Deleting a field must not leave a condition pointing at something that is gone. */
export function dropConditionsReferencing(schema: FormSchema, keys: Set<string>): FormSchema {
  const prune = (rule: FormField['visibility']): FormField['visibility'] => {
    if (!rule) return null
    const conditions = rule.conditions.filter((condition) => !keys.has(condition.field))
    return conditions.length > 0 ? { ...rule, conditions } : null
  }

  return {
    sections: schema.sections.map((section) => ({
      ...section,
      visibility: prune(section.visibility),
      fields: section.fields.map((field) => ({ ...field, visibility: prune(field.visibility) })),
    })),
  }
}

export function countQuestions(schema: FormSchema): number {
  return schema.sections.reduce(
    (total, section) => total + section.fields.filter((field) => capturesValue(field.type)).length,
    0,
  )
}

export function defaultLabelFor(type: FieldType): string {
  const labels: Partial<Record<FieldType, string>> = {
    text: 'Short answer',
    textarea: 'Long answer',
    number: 'Number',
    decimal: 'Measurement',
    date: 'Date',
    time: 'Time',
    datetime: 'Date and time',
    email: 'Email address',
    phone: 'Phone number',
    yes_no: 'Yes or no',
    radio: 'Choose one',
    checkbox: 'Confirmation',
    select: 'Choose from a list',
    multiselect: 'Choose any that apply',
    file: 'Upload a file',
    rating: 'Rating',
    heading: 'Heading',
    description: 'Information',
  }
  return labels[type] ?? 'Question'
}

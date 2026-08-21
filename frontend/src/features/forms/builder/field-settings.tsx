'use client'

/** Right-hand settings panel for the selected question. */

import * as React from 'react'
import { Plus, Trash2 } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Separator } from '@/components/ui/separator'
import { Textarea } from '@/components/ui/textarea'
import { toFieldKey } from '@/lib/utils'
import type {
  ConditionOperator,
  FieldTypeDescriptor,
  FormField,
  FormSchema,
  VisibilityRule,
} from '@/types/api'

import { capturesValue, precedingFields } from './schema-actions'

const OPERATOR_LABELS: Record<string, string> = {
  equals: 'is',
  not_equals: 'is not',
  is_empty: 'is empty',
  is_not_empty: 'is answered',
  gt: 'is greater than',
  gte: 'is at least',
  lt: 'is less than',
  lte: 'is at most',
  before: 'is before',
  after: 'is after',
  contains: 'contains',
  not_contains: 'does not contain',
  in: 'is one of',
  not_in: 'is not one of',
}

const NO_VALUE_OPERATORS = new Set(['is_empty', 'is_not_empty'])

export interface FieldSettingsProps {
  schema: FormSchema
  sectionIndex: number
  fieldIndex: number
  descriptors: FieldTypeDescriptor[]
  onChange: (patch: Partial<FormField>) => void
  onRenameKey: (nextKey: string) => void
  onDelete: () => void
  onDuplicate: () => void
}

export function FieldSettings({
  schema,
  sectionIndex,
  fieldIndex,
  descriptors,
  onChange,
  onRenameKey,
  onDelete,
  onDuplicate,
}: FieldSettingsProps) {
  const field = schema.sections[sectionIndex]?.fields[fieldIndex]
  const descriptor = descriptors.find((entry) => entry.type === field?.type)

  if (!field) {
    return (
      <p className="p-4 text-sm text-muted-foreground">
        Select a question on the left to edit its settings.
      </p>
    )
  }

  const validationKeys = new Set(descriptor?.validation_keys ?? [])
  const sources = precedingFields(schema, sectionIndex, fieldIndex)
  const isDisplayOnly = !capturesValue(field.type)

  return (
    <div className="space-y-5 p-4">
      <div className="space-y-1.5">
        <Label htmlFor="setting-label">Question text</Label>
        <Textarea
          id="setting-label"
          rows={2}
          value={field.label}
          onChange={(event) => onChange({ label: event.target.value })}
        />
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="setting-key">Field key</Label>
        <Input
          id="setting-key"
          value={field.key}
          onChange={(event) => onRenameKey(toFieldKey(event.target.value, new Set()))}
          className="font-mono text-xs"
        />
        <p className="text-xs text-muted-foreground">
          Used in exports and conditions. Changing it updates any rule that refers to it.
        </p>
      </div>

      {isDisplayOnly ? (
        <div className="space-y-1.5">
          <Label htmlFor="setting-content">Text shown to the patient</Label>
          <Textarea
            id="setting-content"
            rows={4}
            value={field.content ?? ''}
            onChange={(event) => onChange({ content: event.target.value })}
          />
        </div>
      ) : (
        <>
          <div className="space-y-1.5">
            <Label htmlFor="setting-help">Help text</Label>
            <Textarea
              id="setting-help"
              rows={2}
              value={field.help_text}
              onChange={(event) => onChange({ help_text: event.target.value })}
              placeholder="Explain how to answer, if it is not obvious."
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="setting-placeholder">Placeholder</Label>
              <Input
                id="setting-placeholder"
                value={field.placeholder}
                onChange={(event) => onChange({ placeholder: event.target.value })}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="setting-unit">Unit</Label>
              <Input
                id="setting-unit"
                value={field.unit}
                onChange={(event) => onChange({ unit: event.target.value })}
                placeholder="kg, bpm…"
              />
            </div>
          </div>

          <label className="flex items-center gap-2.5 text-sm">
            <Checkbox
              checked={field.required}
              onCheckedChange={(next) => onChange({ required: next === true })}
            />
            Required
          </label>
        </>
      )}

      {descriptor?.requires_options ? (
        <>
          <Separator />
          <OptionEditor field={field} onChange={onChange} />
        </>
      ) : null}

      {validationKeys.size > 0 ? (
        <>
          <Separator />
          <ValidationEditor field={field} keys={validationKeys} onChange={onChange} />
        </>
      ) : null}

      {!isDisplayOnly ? (
        <>
          <Separator />
          <ConditionEditor
            field={field}
            sources={sources}
            descriptors={descriptors}
            onChange={onChange}
          />
        </>
      ) : null}

      <Separator />

      <div className="flex flex-wrap gap-2">
        <Button variant="outline" size="sm" onClick={onDuplicate}>
          Duplicate
        </Button>
        <Button variant="outline" size="sm" onClick={onDelete} className="text-destructive">
          <Trash2 />
          Delete
        </Button>
      </div>
    </div>
  )
}

function OptionEditor({
  field,
  onChange,
}: {
  field: FormField
  onChange: (patch: Partial<FormField>) => void
}) {
  const update = (index: number, label: string) => {
    const options = field.options.map((option, i) =>
      i === index
        ? { value: option.value, label }
        : option,
    )
    onChange({ options })
  }

  const add = () => {
    const used = new Set(field.options.map((option) => option.value))
    const value = toFieldKey(`option ${field.options.length + 1}`, used)
    onChange({
      options: [...field.options, { value, label: `Option ${field.options.length + 1}` }],
    })
  }

  return (
    <div className="space-y-2">
      <Label>Options</Label>
      <ul className="space-y-2">
        {field.options.map((option, index) => (
          <li key={option.value} className="flex items-center gap-2">
            <Input
              value={option.label}
              onChange={(event) => update(index, event.target.value)}
              aria-label={`Option ${index + 1}`}
            />
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={`Remove option ${index + 1}`}
              disabled={field.options.length <= 1}
              onClick={() =>
                onChange({ options: field.options.filter((_, i) => i !== index) })
              }
            >
              <Trash2 />
            </Button>
          </li>
        ))}
      </ul>
      <Button variant="outline" size="sm" onClick={add}>
        <Plus />
        Add option
      </Button>
    </div>
  )
}

const VALIDATION_LABELS: Record<string, string> = {
  min: 'Minimum value',
  max: 'Maximum value',
  min_length: 'Minimum length',
  max_length: 'Maximum length',
  pattern: 'Pattern (regular expression)',
  decimal_places: 'Decimal places',
  min_date: 'Earliest date',
  max_date: 'Latest date',
  min_selected: 'Minimum selections',
  max_selected: 'Maximum selections',
  max_files: 'Maximum files',
  max_file_size_mb: 'Maximum file size (MB)',
  max_rating: 'Highest rating',
  allowed_file_types: 'Accepted file types',
}

function ValidationEditor({
  field,
  keys,
  onChange,
}: {
  field: FormField
  keys: Set<string>
  onChange: (patch: Partial<FormField>) => void
}) {
  const set = (key: string, value: unknown) => {
    const validation = { ...field.validation } as Record<string, unknown>
    if (value === '' || value === null || value === undefined) delete validation[key]
    else validation[key] = value
    onChange({ validation: validation as FormField['validation'] })
  }

  return (
    <div className="space-y-3">
      <Label>Validation</Label>
      {Array.from(keys).map((key) => {
        const current = (field.validation as Record<string, unknown>)[key]
        const id = `validation-${key}`

        if (key === 'allowed_file_types') {
          return (
            <div key={key} className="space-y-1.5">
              <Label htmlFor={id} className="text-xs font-normal text-muted-foreground">
                {VALIDATION_LABELS[key]}
              </Label>
              <Input
                id={id}
                value={Array.isArray(current) ? current.join(', ') : ''}
                placeholder="application/pdf, image/jpeg"
                onChange={(event) =>
                  set(
                    key,
                    event.target.value
                      .split(',')
                      .map((entry) => entry.trim())
                      .filter(Boolean),
                  )
                }
              />
            </div>
          )
        }

        const isDate = key === 'min_date' || key === 'max_date'
        const isText = key === 'pattern'

        return (
          <div key={key} className="space-y-1.5">
            <Label htmlFor={id} className="text-xs font-normal text-muted-foreground">
              {VALIDATION_LABELS[key] ?? key}
            </Label>
            <Input
              id={id}
              type={isDate ? 'date' : isText ? 'text' : 'number'}
              value={current === undefined || current === null ? '' : String(current)}
              onChange={(event) => {
                const raw = event.target.value
                if (isDate || isText) {
                  set(key, raw)
                  return
                }
                set(key, raw === '' ? '' : Number(raw))
              }}
            />
          </div>
        )
      })}
    </div>
  )
}

function ConditionEditor({
  field,
  sources,
  descriptors,
  onChange,
}: {
  field: FormField
  sources: FormField[]
  descriptors: FieldTypeDescriptor[]
  onChange: (patch: Partial<FormField>) => void
}) {
  const rule = field.visibility
  const enabled = Boolean(rule && rule.conditions.length > 0)

  if (sources.length === 0) {
    return (
      <div className="space-y-1.5">
        <Label>Show this question when…</Label>
        <p className="text-xs text-muted-foreground">
          Add a question before this one to make it conditional.
        </p>
      </div>
    )
  }

  const setRule = (next: VisibilityRule | null) => onChange({ visibility: next })

  const toggle = (checked: boolean) => {
    if (!checked) {
      setRule(null)
      return
    }
    const first = sources[0]
    setRule({
      match: 'all',
      conditions: [{ field: first.key, operator: 'equals', value: defaultValueFor(first) }],
    })
  }

  return (
    <div className="space-y-3">
      <label className="flex items-center gap-2.5 text-sm">
        <Checkbox checked={enabled} onCheckedChange={(next) => toggle(next === true)} />
        Only show this question sometimes
      </label>

      {enabled && rule ? (
        <div className="space-y-3 rounded-md border border-border p-3">
          {rule.conditions.length > 1 ? (
            <div className="space-y-1.5">
              <Label className="text-xs font-normal text-muted-foreground">Match</Label>
              <Select
                value={rule.match}
                onValueChange={(value) => setRule({ ...rule, match: value as 'all' | 'any' })}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All of these</SelectItem>
                  <SelectItem value="any">Any of these</SelectItem>
                </SelectContent>
              </Select>
            </div>
          ) : null}

          {rule.conditions.map((condition, index) => {
            const source = sources.find((entry) => entry.key === condition.field) ?? sources[0]
            const descriptor = descriptors.find((entry) => entry.type === source.type)
            const operators = descriptor?.condition_operators ?? ['equals']

            const patchCondition = (patch: Partial<typeof condition>) =>
              setRule({
                ...rule,
                conditions: rule.conditions.map((entry, i) =>
                  i === index ? { ...entry, ...patch } : entry,
                ),
              })

            return (
              <div key={index} className="space-y-2 border-t border-border pt-3 first:border-0 first:pt-0">
                <Select
                  value={condition.field}
                  onValueChange={(value) => {
                    const nextSource = sources.find((entry) => entry.key === value)
                    patchCondition({
                      field: value,
                      operator: 'equals',
                      value: nextSource ? defaultValueFor(nextSource) : '',
                    })
                  }}
                >
                  <SelectTrigger aria-label="Condition question">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {sources.map((entry) => (
                      <SelectItem key={entry.key} value={entry.key}>
                        {entry.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>

                <Select
                  value={condition.operator}
                  onValueChange={(value) =>
                    patchCondition({ operator: value as ConditionOperator })
                  }
                >
                  <SelectTrigger aria-label="Condition operator">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {operators.map((operator) => (
                      <SelectItem key={operator} value={operator}>
                        {OPERATOR_LABELS[operator] ?? operator}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>

                {!NO_VALUE_OPERATORS.has(condition.operator) ? (
                  <ConditionValueInput
                    source={source}
                    value={condition.value}
                    onChange={(value) => patchCondition({ value })}
                  />
                ) : null}

                {rule.conditions.length > 1 ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    className="text-destructive"
                    onClick={() =>
                      setRule({
                        ...rule,
                        conditions: rule.conditions.filter((_, i) => i !== index),
                      })
                    }
                  >
                    <Trash2 />
                    Remove condition
                  </Button>
                ) : null}
              </div>
            )
          })}

          <Button
            variant="outline"
            size="sm"
            onClick={() =>
              setRule({
                ...rule,
                conditions: [
                  ...rule.conditions,
                  { field: sources[0].key, operator: 'equals', value: defaultValueFor(sources[0]) },
                ],
              })
            }
          >
            <Plus />
            Add condition
          </Button>
        </div>
      ) : null}
    </div>
  )
}

function ConditionValueInput({
  source,
  value,
  onChange,
}: {
  source: FormField
  value: unknown
  onChange: (value: unknown) => void
}) {
  if (source.type === 'yes_no' || source.type === 'checkbox') {
    return (
      <Select
        value={value === true ? 'true' : 'false'}
        onValueChange={(next) => onChange(next === 'true')}
      >
        <SelectTrigger aria-label="Condition value">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="true">Yes</SelectItem>
          <SelectItem value="false">No</SelectItem>
        </SelectContent>
      </Select>
    )
  }

  if (source.options.length > 0) {
    return (
      <Select value={String(value ?? '')} onValueChange={(next) => onChange(next)}>
        <SelectTrigger aria-label="Condition value">
          <SelectValue placeholder="Choose a value" />
        </SelectTrigger>
        <SelectContent>
          {source.options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    )
  }

  const numeric = source.type === 'number' || source.type === 'decimal' || source.type === 'rating'

  return (
    <Input
      aria-label="Condition value"
      type={numeric ? 'number' : source.type === 'date' ? 'date' : 'text'}
      value={value === null || value === undefined ? '' : String(value)}
      onChange={(event) =>
        onChange(numeric ? (event.target.value === '' ? '' : Number(event.target.value)) : event.target.value)
      }
    />
  )
}

function defaultValueFor(field: FormField): unknown {
  if (field.type === 'yes_no' || field.type === 'checkbox') return true
  if (field.options.length > 0) return field.options[0].value
  if (field.type === 'number' || field.type === 'decimal' || field.type === 'rating') return 0
  return ''
}

'use client'

/**
 * Form builder: palette on the left, canvas in the middle, settings on the right.
 *
 * Questions can be added with a button or by dragging from the palette, and reordered by
 * dragging or with the keyboard-accessible move buttons — drag and drop is never the only
 * way to do something.
 */

import * as React from 'react'
import {
  ChevronDown,
  ChevronUp,
  Copy,
  Eye,
  GripVertical,
  Plus,
  Save,
  Send,
  Settings2,
  Trash2,
} from 'lucide-react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Sheet, SheetContent, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { cn } from '@/lib/utils'
import type { FieldType, FieldTypeDescriptor, FormSchema } from '@/types/api'

import {
  addField,
  addSection,
  capturesValue,
  countQuestions,
  duplicateField,
  moveField,
  moveSection,
  removeField,
  removeSection,
  renameFieldKey,
  transferField,
  updateField,
  updateSection,
} from './schema-actions'
import { FieldSettings } from './field-settings'

const PALETTE_GROUPS: { label: string; types: FieldType[] }[] = [
  { label: 'Text', types: ['text', 'textarea', 'email', 'phone'] },
  { label: 'Numbers', types: ['number', 'decimal', 'rating'] },
  { label: 'Choice', types: ['yes_no', 'radio', 'select', 'multiselect', 'checkbox'] },
  { label: 'Date and time', types: ['date', 'time', 'datetime'] },
  { label: 'Other', types: ['file', 'heading', 'description'] },
]

export interface BuilderProps {
  schema: FormSchema
  onChange: (schema: FormSchema) => void
  descriptors: FieldTypeDescriptor[]
  readOnly?: boolean
  onSave?: () => void
  onPreview?: () => void
  onPublish?: () => void
  saving?: boolean
  publishing?: boolean
  dirty?: boolean
  savedAt?: string | null
  name: string
  onNameChange?: (name: string) => void
  canPublish?: boolean
  errors?: Record<string, string[]>
}

type Selection = { section: number; field: number } | null

export function FormBuilder({
  schema,
  onChange,
  descriptors,
  readOnly = false,
  onSave,
  onPreview,
  onPublish,
  saving = false,
  publishing = false,
  dirty = false,
  savedAt,
  name,
  onNameChange,
  canPublish = false,
  errors,
}: BuilderProps) {
  const [selected, setSelected] = React.useState<Selection>(null)
  const [dragging, setDragging] = React.useState<{ section: number; field: number } | null>(null)
  const [settingsOpen, setSettingsOpen] = React.useState(false)

  const questionCount = countQuestions(schema)
  const errorEntries = Object.entries(errors ?? {})

  const select = (section: number, field: number) => {
    setSelected({ section, field })
    setSettingsOpen(true)
  }

  const handleAdd = (sectionIndex: number, type: FieldType) => {
    if (readOnly) return
    const result = addField(schema, sectionIndex, type)
    onChange(result.schema)
    const target = result.schema.sections[sectionIndex]
    select(sectionIndex, target.fields.length - 1)
  }

  const handleDrop = (sectionIndex: number, fieldIndex: number) => {
    if (!dragging || readOnly) return
    onChange(transferField(schema, dragging, { section: sectionIndex, field: fieldIndex }))
    setDragging(null)
    setSelected(null)
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="surface flex flex-col gap-3 p-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-0 flex-1">
          <Label htmlFor="form-name" className="sr-only">
            Form name
          </Label>
          <Input
            id="form-name"
            value={name}
            disabled={readOnly || !onNameChange}
            onChange={(event) => onNameChange?.(event.target.value)}
            className="h-9 max-w-md border-transparent bg-transparent px-0 text-base font-semibold shadow-none focus-visible:border-input focus-visible:px-3"
          />
          <p className="mt-0.5 text-xs text-muted-foreground">
            {questionCount} question{questionCount === 1 ? '' : 's'} ·{' '}
            {schema.sections.length} section{schema.sections.length === 1 ? '' : 's'}
            {savedAt ? ` · saved ${savedAt}` : ''}
            {dirty ? ' · unsaved changes' : ''}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {onPreview ? (
            <Button variant="outline" onClick={onPreview}>
              <Eye />
              Preview
            </Button>
          ) : null}
          {onSave && !readOnly ? (
            <Button variant="outline" onClick={onSave} loading={saving} disabled={!dirty}>
              <Save />
              Save draft
            </Button>
          ) : null}
          {onPublish && !readOnly ? (
            <Button onClick={onPublish} loading={publishing} disabled={!canPublish}>
              <Send />
              Publish
            </Button>
          ) : null}
        </div>
      </div>

      {readOnly ? (
        <Alert variant="info">
          <AlertDescription>
            This version is published and cannot be edited. Create a new version to make changes —
            existing submissions will keep using the version they were answered against.
          </AlertDescription>
        </Alert>
      ) : null}

      {errorEntries.length > 0 ? (
        <Alert variant="destructive">
          <AlertDescription>
            <p className="font-medium text-foreground">Please correct the form definition</p>
            <ul className="mt-1 list-inside list-disc space-y-0.5">
              {errorEntries.slice(0, 6).map(([path, messages]) => (
                <li key={path}>
                  <span className="font-mono text-xs">{path}</span>: {messages[0]}
                </li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[210px_minmax(0,1fr)] xl:grid-cols-[210px_minmax(0,1fr)_320px]">
        {!readOnly ? (
          <Palette
            onAdd={(type) => handleAdd(Math.max(schema.sections.length - 1, 0), type)}
            onDragStart={() => setDragging(null)}
          />
        ) : (
          <div className="hidden lg:block" />
        )}

        <div className="space-y-4">
          {schema.sections.map((section, sectionIndex) => (
            <section key={section.key} className="surface overflow-hidden">
              <div className="flex flex-wrap items-start gap-2 border-b border-border bg-muted/40 px-4 py-3">
                <div className="min-w-0 flex-1 space-y-1.5">
                  <Input
                    value={section.title}
                    disabled={readOnly}
                    aria-label={`Section ${sectionIndex + 1} title`}
                    onChange={(event) =>
                      onChange(updateSection(schema, sectionIndex, { title: event.target.value }))
                    }
                    className="h-8 border-transparent bg-transparent px-0 text-sm font-semibold shadow-none focus-visible:border-input focus-visible:px-2"
                  />
                  <Textarea
                    value={section.description}
                    disabled={readOnly}
                    aria-label={`Section ${sectionIndex + 1} description`}
                    placeholder="Add a short description (optional)"
                    rows={1}
                    onChange={(event) =>
                      onChange(
                        updateSection(schema, sectionIndex, { description: event.target.value }),
                      )
                    }
                    className="min-h-0 resize-none border-transparent bg-transparent px-0 py-0 text-xs text-muted-foreground shadow-none focus-visible:border-input focus-visible:px-2 focus-visible:py-1"
                  />
                </div>

                {!readOnly ? (
                  <div className="flex items-center gap-0.5">
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label="Move section up"
                      disabled={sectionIndex === 0}
                      onClick={() => onChange(moveSection(schema, sectionIndex, sectionIndex - 1))}
                    >
                      <ChevronUp />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label="Move section down"
                      disabled={sectionIndex === schema.sections.length - 1}
                      onClick={() => onChange(moveSection(schema, sectionIndex, sectionIndex + 1))}
                    >
                      <ChevronDown />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label="Delete section"
                      className="text-destructive"
                      disabled={schema.sections.length <= 1}
                      onClick={() => {
                        onChange(removeSection(schema, sectionIndex))
                        setSelected(null)
                      }}
                    >
                      <Trash2 />
                    </Button>
                  </div>
                ) : null}
              </div>

              <ul className="divide-y divide-border">
                {section.fields.map((field, fieldIndex) => {
                  const isSelected =
                    selected?.section === sectionIndex && selected?.field === fieldIndex
                  return (
                    <li
                      key={field.key}
                      draggable={!readOnly}
                      onDragStart={() => setDragging({ section: sectionIndex, field: fieldIndex })}
                      onDragOver={(event) => event.preventDefault()}
                      onDrop={() => handleDrop(sectionIndex, fieldIndex)}
                      className={cn(
                        'flex items-start gap-2 px-3 py-2.5 transition-colors',
                        isSelected ? 'bg-primary-muted/60' : 'hover:bg-muted/50',
                      )}
                    >
                      {!readOnly ? (
                        <span
                          className="mt-1 cursor-grab text-muted-foreground active:cursor-grabbing"
                          aria-hidden="true"
                        >
                          <GripVertical className="size-4" />
                        </span>
                      ) : null}

                      <button
                        type="button"
                        onClick={() => select(sectionIndex, fieldIndex)}
                        className="min-w-0 flex-1 rounded text-left"
                      >
                        <span className="flex flex-wrap items-center gap-1.5">
                          <span className="truncate text-sm font-medium">
                            {field.label || 'Untitled question'}
                          </span>
                          {field.required ? (
                            <span className="text-destructive" aria-label="required">
                              *
                            </span>
                          ) : null}
                          {field.visibility ? <Badge variant="info">Conditional</Badge> : null}
                          {!capturesValue(field.type) ? (
                            <Badge variant="muted">Display only</Badge>
                          ) : null}
                        </span>
                        <span className="mt-0.5 block truncate font-mono text-2xs text-muted-foreground">
                          {field.type} · {field.key}
                        </span>
                      </button>

                      {!readOnly ? (
                        <div className="flex items-center gap-0.5">
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label="Move question up"
                            disabled={fieldIndex === 0}
                            onClick={() =>
                              onChange(moveField(schema, sectionIndex, fieldIndex, fieldIndex - 1))
                            }
                          >
                            <ChevronUp />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label="Move question down"
                            disabled={fieldIndex === section.fields.length - 1}
                            onClick={() =>
                              onChange(moveField(schema, sectionIndex, fieldIndex, fieldIndex + 1))
                            }
                          >
                            <ChevronDown />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label="Duplicate question"
                            onClick={() => {
                              const result = duplicateField(schema, sectionIndex, fieldIndex)
                              onChange(result.schema)
                            }}
                          >
                            <Copy />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label="Edit question settings"
                            className="xl:hidden"
                            onClick={() => select(sectionIndex, fieldIndex)}
                          >
                            <Settings2 />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label="Delete question"
                            className="text-destructive"
                            onClick={() => {
                              onChange(removeField(schema, sectionIndex, fieldIndex))
                              setSelected(null)
                            }}
                          >
                            <Trash2 />
                          </Button>
                        </div>
                      ) : null}
                    </li>
                  )
                })}

                {section.fields.length === 0 ? (
                  <li
                    onDragOver={(event) => event.preventDefault()}
                    onDrop={() => handleDrop(sectionIndex, 0)}
                    className="px-4 py-6 text-center text-sm text-muted-foreground"
                  >
                    No questions yet. Add one below, or drag a field type here.
                  </li>
                ) : null}
              </ul>

              {!readOnly ? (
                <div className="flex flex-wrap gap-2 border-t border-border px-3 py-2.5">
                  <Button variant="outline" size="sm" onClick={() => handleAdd(sectionIndex, 'text')}>
                    <Plus />
                    Add question
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => handleAdd(sectionIndex, 'heading')}
                  >
                    Add heading
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => handleAdd(sectionIndex, 'description')}
                  >
                    Add information text
                  </Button>
                </div>
              ) : null}
            </section>
          ))}

          {!readOnly ? (
            <Button variant="outline" onClick={() => onChange(addSection(schema))}>
              <Plus />
              Add section
            </Button>
          ) : null}
        </div>

        {/* Settings: docked on wide screens, a drawer on smaller ones. */}
        <aside className="hidden xl:block">
          <div className="surface sticky top-20 max-h-[calc(100vh-6rem)] overflow-y-auto">
            <div className="border-b border-border px-4 py-3">
              <h2 className="text-sm font-semibold">Question settings</h2>
            </div>
            {selected ? (
              <FieldSettings
                schema={schema}
                sectionIndex={selected.section}
                fieldIndex={selected.field}
                descriptors={descriptors}
                onChange={(patch) =>
                  onChange(updateField(schema, selected.section, selected.field, patch))
                }
                onRenameKey={(nextKey) => {
                  const current = schema.sections[selected.section]?.fields[selected.field]
                  if (current && nextKey && nextKey !== current.key) {
                    onChange(renameFieldKey(schema, current.key, nextKey))
                  }
                }}
                onDelete={() => {
                  onChange(removeField(schema, selected.section, selected.field))
                  setSelected(null)
                }}
                onDuplicate={() => {
                  const result = duplicateField(schema, selected.section, selected.field)
                  onChange(result.schema)
                }}
              />
            ) : (
              <p className="p-4 text-sm text-muted-foreground">
                Select a question to edit its label, validation and conditions.
              </p>
            )}
          </div>
        </aside>
      </div>

      <Sheet open={settingsOpen && Boolean(selected)} onOpenChange={setSettingsOpen}>
        <SheetContent side="right" className="w-full overflow-y-auto p-0 sm:max-w-md xl:hidden">
          <SheetHeader className="border-b border-border p-4">
            <SheetTitle>Question settings</SheetTitle>
          </SheetHeader>
          {selected ? (
            <FieldSettings
              schema={schema}
              sectionIndex={selected.section}
              fieldIndex={selected.field}
              descriptors={descriptors}
              onChange={(patch) =>
                onChange(updateField(schema, selected.section, selected.field, patch))
              }
              onRenameKey={(nextKey) => {
                const current = schema.sections[selected.section]?.fields[selected.field]
                if (current && nextKey && nextKey !== current.key) {
                  onChange(renameFieldKey(schema, current.key, nextKey))
                }
              }}
              onDelete={() => {
                onChange(removeField(schema, selected.section, selected.field))
                setSelected(null)
                setSettingsOpen(false)
              }}
              onDuplicate={() => {
                const result = duplicateField(schema, selected.section, selected.field)
                onChange(result.schema)
              }}
            />
          ) : null}
        </SheetContent>
      </Sheet>
    </div>
  )
}

function Palette({
  onAdd,
  onDragStart,
}: {
  onAdd: (type: FieldType) => void
  onDragStart: () => void
}) {
  return (
    <aside className="surface h-fit lg:sticky lg:top-20">
      <div className="border-b border-border px-3 py-2.5">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          Field types
        </h2>
      </div>
      <div className="space-y-3 p-3">
        {PALETTE_GROUPS.map((group) => (
          <div key={group.label}>
            <p className="pb-1 text-2xs font-semibold uppercase tracking-wider text-muted-foreground">
              {group.label}
            </p>
            <ul className="space-y-1">
              {group.types.map((type) => (
                <li key={type}>
                  <button
                    type="button"
                    draggable
                    onDragStart={onDragStart}
                    onClick={() => onAdd(type)}
                    className="w-full rounded-md border border-transparent px-2 py-1.5 text-left text-sm hover:border-border hover:bg-accent"
                  >
                    {PALETTE_LABELS[type]}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </aside>
  )
}

const PALETTE_LABELS: Record<FieldType, string> = {
  text: 'Short text',
  textarea: 'Long text',
  number: 'Whole number',
  decimal: 'Decimal',
  date: 'Date',
  time: 'Time',
  datetime: 'Date and time',
  email: 'Email',
  phone: 'Phone',
  yes_no: 'Yes / No',
  radio: 'Single choice',
  checkbox: 'Checkbox',
  select: 'Dropdown',
  multiselect: 'Multiple choice',
  file: 'File upload',
  rating: 'Rating',
  heading: 'Heading',
  description: 'Information',
}

'use client'

/**
 * The one form renderer.
 *
 * The patient portal and the builder preview both mount this component with the same
 * schema, so a preview is the real thing rather than a lookalike. The only difference is
 * what the host does with `onSubmit` and whether autosave is wired up.
 */

import * as React from 'react'
import { AlertCircle, ChevronLeft, ChevronRight, Send } from 'lucide-react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Progress } from '@/components/ui/progress'
import { cn } from '@/lib/utils'
import type { AnswerMap, AnswerValue, FormField, FormSchema } from '@/types/api'

import { visibleFieldKeys, visibleSectionKeys } from './conditions'
import { type FileUploader, getFieldControl } from './field-controls'
import {
  capturesValue,
  computeProgress,
  type FieldErrors,
  firstErrorSection,
  validateAnswers,
  validateSection,
} from './validation'

export interface FormRendererProps {
  schema: FormSchema
  answers: AnswerMap
  onChange: (answers: AnswerMap) => void
  onSubmit?: (answers: AnswerMap) => void | Promise<void>
  serverErrors?: FieldErrors
  disabled?: boolean
  submitting?: boolean
  submitLabel?: string
  uploader?: FileUploader
  /** Section-by-section paging. Long forms are far easier to complete this way on a phone. */
  paginated?: boolean
  sectionIndex?: number
  onSectionChange?: (index: number) => void
  header?: React.ReactNode
  footerNote?: React.ReactNode
}

export function FormRenderer({
  schema,
  answers,
  onChange,
  onSubmit,
  serverErrors,
  disabled = false,
  submitting = false,
  submitLabel = 'Submit',
  uploader,
  paginated = true,
  sectionIndex,
  onSectionChange,
  header,
  footerNote,
}: FormRendererProps) {
  const [internalSection, setInternalSection] = React.useState(0)
  const [touched, setTouched] = React.useState<Record<string, boolean>>({})
  const [showAllErrors, setShowAllErrors] = React.useState(false)
  const summaryRef = React.useRef<HTMLDivElement>(null)

  const activeSection = sectionIndex ?? internalSection
  const setActiveSection = React.useCallback(
    (index: number) => {
      setInternalSection(index)
      onSectionChange?.(index)
    },
    [onSectionChange],
  )

  const visibleSections = React.useMemo(
    () => schema.sections.filter((section) => visibleSectionKeys(schema, answers).has(section.key)),
    [schema, answers],
  )
  const visibleFields = React.useMemo(() => visibleFieldKeys(schema, answers), [schema, answers])
  const progress = React.useMemo(() => computeProgress(schema, answers), [schema, answers])

  const clientErrors = React.useMemo(() => validateAnswers(schema, answers), [schema, answers])
  const errors: FieldErrors = React.useMemo(
    () => ({ ...clientErrors, ...(serverErrors ?? {}) }),
    [clientErrors, serverErrors],
  )

  // Server-side errors always surface, even on fields the patient has not touched.
  React.useEffect(() => {
    if (serverErrors && Object.keys(serverErrors).length > 0) {
      setShowAllErrors(true)
      const target = firstErrorSection(schema, serverErrors)
      if (target >= 0) setActiveSection(target)
      summaryRef.current?.focus()
    }
  }, [serverErrors, schema, setActiveSection])

  const shownSections = paginated
    ? visibleSections.slice(activeSection, activeSection + 1)
    : visibleSections

  const errorFor = (key: string): string | undefined => {
    if (!errors[key]) return undefined
    if (showAllErrors || touched[key]) return errors[key]
    return undefined
  }

  const setAnswer = (key: string, value: AnswerValue) => {
    onChange({ ...answers, [key]: value })
  }

  const markTouched = (key: string) => setTouched((prev) => ({ ...prev, [key]: true }))

  const handleNext = () => {
    const sectionErrors = validateSection(schema, activeSection, answers)
    if (Object.keys(sectionErrors).length > 0) {
      setTouched((prev) => ({
        ...prev,
        ...Object.fromEntries(Object.keys(sectionErrors).map((key) => [key, true])),
      }))
      summaryRef.current?.focus()
      return
    }
    setActiveSection(Math.min(activeSection + 1, visibleSections.length - 1))
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const handleBack = () => {
    setActiveSection(Math.max(activeSection - 1, 0))
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!onSubmit) return

    const allErrors = validateAnswers(schema, answers)
    if (Object.keys(allErrors).length > 0) {
      setShowAllErrors(true)
      const target = firstErrorSection(schema, allErrors)
      if (paginated && target >= 0) setActiveSection(target)
      summaryRef.current?.focus()
      return
    }
    await onSubmit(answers)
  }

  const visibleErrorEntries = Object.entries(errors).filter(([key]) => visibleFields.has(key))
  const isLastSection = activeSection >= visibleSections.length - 1
  const showErrorSummary = showAllErrors && visibleErrorEntries.length > 0

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-5">
      {header}

      {paginated && visibleSections.length > 1 ? (
        <div className="space-y-2">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>
              Section {activeSection + 1} of {visibleSections.length}
            </span>
            <span className="tabular">
              {progress.answered} of {progress.total} answered
            </span>
          </div>
          <Progress value={progress.percent} aria-label="Form progress" />
          <SectionStepper
            sections={visibleSections.map((section) => section.title)}
            active={activeSection}
            onSelect={setActiveSection}
          />
        </div>
      ) : progress.total > 0 ? (
        <div className="space-y-2">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Progress</span>
            <span className="tabular">
              {progress.answered} of {progress.total} answered
            </span>
          </div>
          <Progress value={progress.percent} aria-label="Form progress" />
        </div>
      ) : null}

      <div
        ref={summaryRef}
        tabIndex={-1}
        aria-live="polite"
        className={cn(showErrorSummary ? 'block' : 'sr-only')}
      >
        {showErrorSummary ? (
          <Alert variant="destructive">
            <AlertCircle />
            <AlertDescription>
              <p className="font-medium text-foreground">
                Please check {visibleErrorEntries.length}{' '}
                {visibleErrorEntries.length === 1 ? 'answer' : 'answers'} before continuing.
              </p>
              <ul className="mt-1.5 list-inside list-disc space-y-0.5">
                {visibleErrorEntries.slice(0, 5).map(([key, message]) => (
                  <li key={key}>
                    <button
                      type="button"
                      className="rounded underline underline-offset-2 hover:text-foreground"
                      onClick={() => {
                        const element = document.getElementById(`field-${key}`)
                        element?.scrollIntoView({ behavior: 'smooth', block: 'center' })
                        element?.focus()
                      }}
                    >
                      {labelFor(schema, key)}: {message}
                    </button>
                  </li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        ) : null}
      </div>

      {shownSections.map((section) => (
        <section
          key={section.key}
          aria-labelledby={`section-${section.key}`}
          className="surface overflow-hidden"
        >
          <div className="border-b border-border bg-muted/40 px-4 py-3 sm:px-5">
            <h2 id={`section-${section.key}`} className="text-sm font-semibold text-foreground">
              {section.title}
            </h2>
            {section.description ? (
              <p className="mt-0.5 text-sm text-muted-foreground">{section.description}</p>
            ) : null}
          </div>

          <div className="space-y-5 p-4 sm:p-5">
            {section.fields
              .filter((field) => !capturesValue(field) || visibleFields.has(field.key))
              .map((field) => (
                <FieldRow
                  key={field.key}
                  field={field}
                  value={answers[field.key] ?? null}
                  error={errorFor(field.key)}
                  disabled={disabled}
                  uploader={uploader}
                  onChange={(value) => setAnswer(field.key, value)}
                  onBlur={() => markTouched(field.key)}
                />
              ))}
          </div>
        </section>
      ))}

      {footerNote}

      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          {paginated && activeSection > 0 ? (
            <Button type="button" variant="outline" onClick={handleBack} disabled={submitting}>
              <ChevronLeft />
              Back
            </Button>
          ) : null}
        </div>

        <div className="flex flex-col-reverse gap-2 sm:flex-row">
          {paginated && !isLastSection ? (
            <Button type="button" onClick={handleNext} disabled={disabled}>
              Next
              <ChevronRight />
            </Button>
          ) : onSubmit ? (
            <Button type="submit" loading={submitting} disabled={disabled}>
              <Send />
              {submitLabel}
            </Button>
          ) : null}
        </div>
      </div>
    </form>
  )
}

function SectionStepper({
  sections,
  active,
  onSelect,
}: {
  sections: string[]
  active: number
  onSelect: (index: number) => void
}) {
  return (
    <ol className="scrollbar-thin flex gap-1 overflow-x-auto pb-1">
      {sections.map((title, index) => (
        <li key={title + index} className="shrink-0">
          <button
            type="button"
            onClick={() => onSelect(index)}
            aria-current={index === active ? 'step' : undefined}
            className={cn(
              'rounded-md px-2.5 py-1 text-xs font-medium transition-colors',
              index === active
                ? 'bg-primary text-primary-foreground'
                : index < active
                  ? 'bg-primary-muted text-primary'
                  : 'bg-muted text-muted-foreground hover:bg-accent',
            )}
          >
            {index + 1}. {title}
          </button>
        </li>
      ))}
    </ol>
  )
}

function FieldRow({
  field,
  value,
  error,
  disabled,
  uploader,
  onChange,
  onBlur,
}: {
  field: FormField
  value: AnswerValue
  error?: string
  disabled?: boolean
  uploader?: FileUploader
  onChange: (value: AnswerValue) => void
  onBlur: () => void
}) {
  const Control = getFieldControl(field.type)
  const inputId = `field-${field.key}`
  const helpId = field.help_text ? `${inputId}-help` : undefined
  const errorId = error ? `${inputId}-error` : undefined
  const describedBy = [helpId, errorId].filter(Boolean).join(' ') || undefined

  if (!capturesValue(field)) {
    return (
      <Control
        field={field}
        value={null}
        onChange={() => undefined}
        inputId={inputId}
        disabled={disabled}
      />
    )
  }

  return (
    <div className="space-y-1.5">
      <Label htmlFor={inputId} className="flex flex-wrap items-baseline gap-1.5">
        <span>{field.label}</span>
        {field.required ? (
          <span className="text-destructive" aria-hidden="true">
            *
          </span>
        ) : (
          <span className="text-xs font-normal text-muted-foreground">(optional)</span>
        )}
        {field.required ? <span className="sr-only">required</span> : null}
      </Label>

      {field.help_text ? (
        <p id={helpId} className="text-sm text-muted-foreground">
          {field.help_text}
        </p>
      ) : null}

      <Control
        field={field}
        value={value}
        onChange={onChange}
        onBlur={onBlur}
        error={error}
        disabled={disabled}
        inputId={inputId}
        describedBy={describedBy}
        uploader={uploader}
      />

      {error ? (
        <p id={errorId} className="field-error">
          {error}
        </p>
      ) : null}
    </div>
  )
}

function labelFor(schema: FormSchema, key: string): string {
  for (const section of schema.sections) {
    for (const field of section.fields) {
      if (field.key === key) return field.label
    }
  }
  return key
}

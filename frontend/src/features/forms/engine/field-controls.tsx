'use client'

/**
 * Field control registry.
 *
 * One entry per field type. The renderer looks up a control here and knows nothing about
 * the individual types, so supporting a new one is a single addition to `FIELD_CONTROLS`.
 */

import * as React from 'react'
import { Loader2, Paperclip, Star, Trash2, Upload } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { cn, formatBytes } from '@/lib/utils'
import type { AnswerValue, FieldType, FormField } from '@/types/api'

export interface UploadedFile {
  id: string
  filename: string
  size: number
}

export interface FileUploader {
  upload: (file: File, field: FormField) => Promise<UploadedFile>
  /** Filenames for ids that were already stored (resumed drafts, reopened forms). */
  describe?: (ids: string[]) => Record<string, UploadedFile | undefined>
}

export interface FieldControlProps {
  field: FormField
  value: AnswerValue
  onChange: (value: AnswerValue) => void
  onBlur?: () => void
  error?: string
  disabled?: boolean
  inputId: string
  describedBy?: string
  uploader?: FileUploader
}

type FieldControl = React.ComponentType<FieldControlProps>

const invalidProps = (error?: string) => ({
  'aria-invalid': error ? true : undefined,
})

function TextControl({ field, value, onChange, onBlur, error, disabled, inputId, describedBy }: FieldControlProps) {
  const inputType =
    field.type === 'email' ? 'email' : field.type === 'phone' ? 'tel' : 'text'
  return (
    <div className="flex items-center gap-2">
      <Input
        id={inputId}
        type={inputType}
        inputMode={field.type === 'phone' ? 'tel' : undefined}
        autoComplete={field.type === 'email' ? 'email' : field.type === 'phone' ? 'tel' : 'off'}
        value={(value as string) ?? ''}
        placeholder={field.placeholder || undefined}
        maxLength={field.validation.max_length}
        disabled={disabled}
        aria-describedby={describedBy}
        onChange={(event) => onChange(event.target.value)}
        onBlur={onBlur}
        {...invalidProps(error)}
      />
      {field.unit ? (
        <span className="shrink-0 text-sm text-muted-foreground">{field.unit}</span>
      ) : null}
    </div>
  )
}

function TextareaControl({ field, value, onChange, onBlur, error, disabled, inputId, describedBy }: FieldControlProps) {
  return (
    <Textarea
      id={inputId}
      rows={field.rows ?? 4}
      value={(value as string) ?? ''}
      placeholder={field.placeholder || undefined}
      maxLength={field.validation.max_length}
      disabled={disabled}
      aria-describedby={describedBy}
      onChange={(event) => onChange(event.target.value)}
      onBlur={onBlur}
      {...invalidProps(error)}
    />
  )
}

function NumberControl({ field, value, onChange, onBlur, error, disabled, inputId, describedBy }: FieldControlProps) {
  const step = field.type === 'decimal' ? (field.validation.decimal_places ? 10 ** -field.validation.decimal_places : 0.1) : 1
  return (
    <div className="flex items-center gap-2">
      <Input
        id={inputId}
        type="number"
        inputMode={field.type === 'decimal' ? 'decimal' : 'numeric'}
        step={step}
        min={field.validation.min}
        max={field.validation.max}
        value={value === null || value === undefined ? '' : String(value)}
        placeholder={field.placeholder || undefined}
        disabled={disabled}
        aria-describedby={describedBy}
        onChange={(event) => {
          const raw = event.target.value
          if (raw === '') {
            onChange(null)
            return
          }
          const parsed = Number(raw)
          onChange(Number.isNaN(parsed) ? raw : parsed)
        }}
        onBlur={onBlur}
        {...invalidProps(error)}
      />
      {field.unit ? (
        <span className="shrink-0 text-sm text-muted-foreground">{field.unit}</span>
      ) : null}
    </div>
  )
}

function DateControl({ field, value, onChange, onBlur, error, disabled, inputId, describedBy }: FieldControlProps) {
  const inputType: Record<string, string> = {
    date: 'date',
    time: 'time',
    datetime: 'datetime-local',
  }
  return (
    <Input
      id={inputId}
      type={inputType[field.type] ?? 'date'}
      value={(value as string) ?? ''}
      min={field.validation.min_date}
      max={field.validation.max_date}
      disabled={disabled}
      aria-describedby={describedBy}
      onChange={(event) => onChange(event.target.value || null)}
      onBlur={onBlur}
      className="max-w-xs"
      {...invalidProps(error)}
    />
  )
}

function YesNoControl({ value, onChange, error, disabled, inputId, describedBy }: FieldControlProps) {
  const current = value === true ? 'yes' : value === false ? 'no' : ''
  return (
    <RadioGroup
      value={current}
      onValueChange={(next) => onChange(next === 'yes')}
      disabled={disabled}
      aria-describedby={describedBy}
      aria-invalid={error ? true : undefined}
      className="flex gap-2"
      id={inputId}
    >
      {[
        { value: 'yes', label: 'Yes' },
        { value: 'no', label: 'No' },
      ].map((option) => (
        <label
          key={option.value}
          className={cn(
            'flex flex-1 cursor-pointer items-center gap-2.5 rounded-md border px-3 py-2.5 text-sm transition-colors sm:flex-none sm:min-w-28',
            current === option.value
              ? 'border-primary bg-primary-muted font-medium text-primary'
              : 'border-input bg-card hover:bg-accent',
            disabled && 'cursor-not-allowed opacity-60',
          )}
        >
          <RadioGroupItem value={option.value} />
          {option.label}
        </label>
      ))}
    </RadioGroup>
  )
}

function CheckboxControl({ field, value, onChange, error, disabled, inputId, describedBy }: FieldControlProps) {
  return (
    <label className="flex cursor-pointer items-start gap-2.5 text-sm">
      <Checkbox
        id={inputId}
        checked={value === true}
        disabled={disabled}
        aria-describedby={describedBy}
        aria-invalid={error ? true : undefined}
        onCheckedChange={(checked) => onChange(checked === true)}
        className="mt-0.5"
      />
      <span>{field.placeholder || 'Yes'}</span>
    </label>
  )
}

function RadioControl({ field, value, onChange, error, disabled, inputId, describedBy }: FieldControlProps) {
  return (
    <RadioGroup
      value={(value as string) ?? ''}
      onValueChange={(next) => onChange(next)}
      disabled={disabled}
      aria-describedby={describedBy}
      aria-invalid={error ? true : undefined}
      id={inputId}
      className="gap-2"
    >
      {field.options.map((option) => {
        const selected = value === option.value
        return (
          <label
            key={option.value}
            className={cn(
              'flex cursor-pointer items-center gap-2.5 rounded-md border px-3 py-2.5 text-sm transition-colors',
              selected
                ? 'border-primary bg-primary-muted font-medium text-primary'
                : 'border-input bg-card hover:bg-accent',
              disabled && 'cursor-not-allowed opacity-60',
            )}
          >
            <RadioGroupItem value={option.value} />
            {option.label}
          </label>
        )
      })}
    </RadioGroup>
  )
}

function SelectControl({ field, value, onChange, error, disabled, inputId, describedBy }: FieldControlProps) {
  return (
    <Select
      value={(value as string) ?? ''}
      onValueChange={(next) => onChange(next)}
      disabled={disabled}
    >
      <SelectTrigger
        id={inputId}
        className="max-w-md"
        aria-describedby={describedBy}
        aria-invalid={error ? true : undefined}
      >
        <SelectValue placeholder={field.placeholder || 'Choose an option'} />
      </SelectTrigger>
      <SelectContent>
        {field.options.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

function MultiselectControl({ field, value, onChange, disabled, describedBy }: FieldControlProps) {
  const selected = React.useMemo(
    () => new Set(Array.isArray(value) ? value : []),
    [value],
  )

  const toggle = (optionValue: string, checked: boolean) => {
    const next = new Set(selected)
    if (checked) next.add(optionValue)
    else next.delete(optionValue)
    onChange(field.options.filter((option) => next.has(option.value)).map((option) => option.value))
  }

  return (
    <div role="group" aria-describedby={describedBy} className="space-y-2">
      {field.options.map((option) => {
        const checked = selected.has(option.value)
        return (
          <label
            key={option.value}
            className={cn(
              'flex cursor-pointer items-center gap-2.5 rounded-md border px-3 py-2.5 text-sm transition-colors',
              checked
                ? 'border-primary bg-primary-muted font-medium text-primary'
                : 'border-input bg-card hover:bg-accent',
              disabled && 'cursor-not-allowed opacity-60',
            )}
          >
            <Checkbox
              checked={checked}
              disabled={disabled}
              onCheckedChange={(next) => toggle(option.value, next === true)}
            />
            {option.label}
          </label>
        )
      })}
    </div>
  )
}

function RatingControl({ field, value, onChange, error, disabled, inputId, describedBy }: FieldControlProps) {
  const max = field.validation.max_rating ?? 5
  const current = typeof value === 'number' ? value : 0

  return (
    <div
      role="radiogroup"
      id={inputId}
      aria-describedby={describedBy}
      aria-invalid={error ? true : undefined}
      className="flex flex-wrap items-center gap-1.5"
    >
      {Array.from({ length: max }, (_, index) => index + 1).map((score) => {
        const active = score <= current
        return (
          <button
            key={score}
            type="button"
            role="radio"
            aria-checked={current === score}
            aria-label={`${score} of ${max}`}
            disabled={disabled}
            onClick={() => onChange(current === score ? null : score)}
            className={cn(
              'flex size-11 items-center justify-center rounded-md border transition-colors',
              active ? 'border-primary bg-primary-muted text-primary' : 'border-input bg-card hover:bg-accent',
              disabled && 'cursor-not-allowed opacity-60',
            )}
          >
            <Star className={cn('size-5', active && 'fill-current')} />
          </button>
        )
      })}
      {current > 0 ? (
        <span className="ml-2 text-sm text-muted-foreground tabular">
          {current} of {max}
        </span>
      ) : null}
    </div>
  )
}

function FileControl({
  field,
  value,
  onChange,
  error,
  disabled,
  inputId,
  describedBy,
  uploader,
}: FieldControlProps) {
  const [busy, setBusy] = React.useState(false)
  const [uploadError, setUploadError] = React.useState<string | null>(null)
  const [known, setKnown] = React.useState<Record<string, UploadedFile>>({})
  const inputRef = React.useRef<HTMLInputElement>(null)

  const ids = React.useMemo(() => (Array.isArray(value) ? value : []), [value])
  const maxFiles = field.validation.max_files ?? 3
  const maxSize = (field.validation.max_file_size_mb ?? 10) * 1024 * 1024
  const accept = field.validation.allowed_file_types?.join(',')

  React.useEffect(() => {
    if (!uploader?.describe || ids.length === 0) return
    const described = uploader.describe(ids)
    setKnown((prev) => {
      const next = { ...prev }
      for (const [id, meta] of Object.entries(described)) {
        if (meta) next[id] = meta
      }
      return next
    })
  }, [uploader, ids])

  const handleFiles = async (files: FileList | null) => {
    if (!files || files.length === 0 || !uploader) return
    setUploadError(null)

    const remaining = maxFiles - ids.length
    if (remaining <= 0) {
      setUploadError(`You can attach at most ${maxFiles} file(s).`)
      return
    }

    setBusy(true)
    const accepted: string[] = []
    try {
      for (const file of Array.from(files).slice(0, remaining)) {
        if (file.size > maxSize) {
          setUploadError(`Each file must be ${field.validation.max_file_size_mb ?? 10}MB or smaller.`)
          continue
        }
        const uploaded = await uploader.upload(file, field)
        setKnown((prev) => ({ ...prev, [uploaded.id]: uploaded }))
        accepted.push(uploaded.id)
      }
      if (accepted.length > 0) onChange([...ids, ...accepted])
    } catch (uploadFailure) {
      setUploadError(
        uploadFailure instanceof Error
          ? uploadFailure.message
          : 'The file could not be uploaded. Please try again.',
      )
    } finally {
      setBusy(false)
      if (inputRef.current) inputRef.current.value = ''
    }
  }

  return (
    <div className="space-y-2" aria-describedby={describedBy}>
      <input
        ref={inputRef}
        id={inputId}
        type="file"
        className="sr-only"
        multiple={maxFiles > 1}
        accept={accept}
        disabled={disabled || busy || !uploader}
        onChange={(event) => void handleFiles(event.target.files)}
      />

      <Button
        type="button"
        variant="outline"
        disabled={disabled || busy || !uploader || ids.length >= maxFiles}
        onClick={() => inputRef.current?.click()}
        aria-invalid={error ? true : undefined}
      >
        {busy ? <Loader2 className="animate-spin" /> : <Upload />}
        {busy ? 'Uploading…' : 'Choose file'}
      </Button>

      <p className="text-xs text-muted-foreground">
        Up to {maxFiles} file{maxFiles === 1 ? '' : 's'}, {field.validation.max_file_size_mb ?? 10}MB
        each.
      </p>

      {uploadError ? <p className="field-error">{uploadError}</p> : null}

      {ids.length > 0 ? (
        <ul className="space-y-1.5">
          {ids.map((id) => {
            const meta = known[id]
            return (
              <li
                key={id}
                className="flex items-center justify-between gap-2 rounded-md border border-border bg-card px-3 py-2 text-sm"
              >
                <span className="flex min-w-0 items-center gap-2">
                  <Paperclip className="size-4 shrink-0 text-muted-foreground" />
                  <span className="truncate">{meta?.filename ?? 'Attached file'}</span>
                  {meta?.size ? (
                    <span className="shrink-0 text-xs text-muted-foreground">
                      {formatBytes(meta.size)}
                    </span>
                  ) : null}
                </span>
                {!disabled ? (
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Remove ${meta?.filename ?? 'file'}`}
                    onClick={() => onChange(ids.filter((entry) => entry !== id))}
                  >
                    <Trash2 />
                  </Button>
                ) : null}
              </li>
            )
          })}
        </ul>
      ) : null}
    </div>
  )
}

function HeadingControl({ field }: FieldControlProps) {
  return (
    <div className="pt-2">
      <h3 className="text-base font-semibold text-foreground">{field.label}</h3>
      {field.content ? (
        <p className="mt-1 text-sm text-muted-foreground">{field.content}</p>
      ) : null}
    </div>
  )
}

function DescriptionControl({ field }: FieldControlProps) {
  return (
    <div className="rounded-md border border-info/25 bg-info/5 px-3.5 py-3">
      {field.label ? <p className="text-sm font-medium text-foreground">{field.label}</p> : null}
      {field.content ? (
        <p className="mt-1 whitespace-pre-line text-sm text-muted-foreground">{field.content}</p>
      ) : null}
    </div>
  )
}

export const FIELD_CONTROLS: Record<FieldType, FieldControl> = {
  text: TextControl,
  textarea: TextareaControl,
  number: NumberControl,
  decimal: NumberControl,
  email: TextControl,
  phone: TextControl,
  date: DateControl,
  time: DateControl,
  datetime: DateControl,
  yes_no: YesNoControl,
  checkbox: CheckboxControl,
  radio: RadioControl,
  select: SelectControl,
  multiselect: MultiselectControl,
  rating: RatingControl,
  file: FileControl,
  heading: HeadingControl,
  description: DescriptionControl,
}

export const DISPLAY_ONLY_TYPES: FieldType[] = ['heading', 'description']

export function getFieldControl(type: FieldType): FieldControl {
  return FIELD_CONTROLS[type] ?? TextControl
}

export { Label }

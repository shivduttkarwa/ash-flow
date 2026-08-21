'use client'

import * as React from 'react'
import { useQuery } from '@tanstack/react-query'
import { AlertCircle, Search } from 'lucide-react'

import { errorMessage } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { toast } from '@/components/ui/toaster'
import { useOrganizationId } from '@/features/auth/session'
import {
  useCreateSchedule,
  useScheduleFormOptions,
  useUpdateSchedule,
} from '@/features/schedules/hooks'
import { ApiError } from '@/lib/api/client'
import { patientApi } from '@/lib/api/endpoints'
import { WEEKDAY_OPTIONS } from '@/lib/format'
import { cn, debounce } from '@/lib/utils'
import type { FormSchedule } from '@/types/api'

interface State {
  name: string
  form_template: string
  version_policy: 'LATEST_PUBLISHED' | 'PINNED'
  pinned_version: string
  frequency: 'WEEKLY' | 'BIWEEKLY' | 'MONTHLY' | 'CUSTOM'
  weekday: string
  day_of_month: string
  interval_days: string
  start_date: string
  end_date: string
  due_time: string
  lead_time_days: string
  expires_after_days: string
  send_reminders: boolean
  reminder_hours_before: string
  notify_on_assign: boolean
  patient_selection: 'ALL_ACTIVE' | 'SPECIFIC'
  patient_ids: string[]
  instructions: string
  is_active: boolean
}

function initialState(schedule?: FormSchedule | null): State {
  return {
    name: schedule?.name ?? '',
    form_template: schedule?.form_template ?? '',
    version_policy: schedule?.version_policy ?? 'LATEST_PUBLISHED',
    pinned_version: schedule?.pinned_version ?? '',
    frequency: schedule?.frequency ?? 'WEEKLY',
    weekday: schedule?.weekday !== null && schedule?.weekday !== undefined ? String(schedule.weekday) : '0',
    day_of_month: schedule?.day_of_month ? String(schedule.day_of_month) : '1',
    interval_days: schedule?.interval_days ? String(schedule.interval_days) : '14',
    start_date: schedule?.start_date ?? new Date().toISOString().slice(0, 10),
    end_date: schedule?.end_date ?? '',
    due_time: (schedule?.due_time ?? '18:00').slice(0, 5),
    lead_time_days: String(schedule?.lead_time_days ?? 2),
    expires_after_days: schedule?.expires_after_days ? String(schedule.expires_after_days) : '',
    send_reminders: schedule?.send_reminders ?? true,
    reminder_hours_before: String(schedule?.reminder_hours_before ?? 24),
    notify_on_assign: schedule?.notify_on_assign ?? true,
    patient_selection: schedule?.patient_selection ?? 'SPECIFIC',
    patient_ids: schedule?.patient_ids ?? [],
    instructions: schedule?.instructions ?? '',
    is_active: schedule?.is_active ?? true,
  }
}

export function ScheduleDialog({
  open,
  onOpenChange,
  schedule,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  schedule?: FormSchedule | null
}) {
  const organizationId = useOrganizationId()
  const forms = useScheduleFormOptions()
  const createSchedule = useCreateSchedule()
  const updateSchedule = useUpdateSchedule()

  const [state, setState] = React.useState<State>(initialState(schedule))
  const [errors, setErrors] = React.useState<Record<string, string>>({})
  const [formError, setFormError] = React.useState<string | null>(null)
  const [search, setSearch] = React.useState('')
  const [debouncedSearch, setDebouncedSearch] = React.useState('')

  const pushSearch = React.useMemo(
    () => debounce((value: string) => setDebouncedSearch(value), 300),
    [],
  )

  React.useEffect(() => {
    if (open) {
      setState(initialState(schedule))
      setErrors({})
      setFormError(null)
      setSearch('')
      setDebouncedSearch('')
    }
  }, [open, schedule])

  const patients = useQuery({
    queryKey: ['schedule-patient-picker', organizationId, debouncedSearch],
    queryFn: () =>
      patientApi.list(
        { search: debouncedSearch || undefined, status: 'ACTIVE', page_size: 50 },
        organizationId,
      ),
    enabled: open && state.patient_selection === 'SPECIFIC' && Boolean(organizationId),
  })

  const set = <K extends keyof State>(key: K, value: State[K]) =>
    setState((prev) => ({ ...prev, [key]: value }))

  const selectedForm = forms.data?.find((form) => form.id === state.form_template)

  const submit = async () => {
    setErrors({})
    setFormError(null)

    const payload: Record<string, unknown> = {
      name: state.name.trim(),
      form_template: state.form_template,
      version_policy: state.version_policy,
      pinned_version: state.version_policy === 'PINNED' ? state.pinned_version || null : null,
      frequency: state.frequency,
      weekday:
        state.frequency === 'WEEKLY' || state.frequency === 'BIWEEKLY'
          ? Number(state.weekday)
          : null,
      day_of_month: state.frequency === 'MONTHLY' ? Number(state.day_of_month) : null,
      interval_days: state.frequency === 'CUSTOM' ? Number(state.interval_days) : null,
      start_date: state.start_date,
      end_date: state.end_date || null,
      due_time: state.due_time,
      lead_time_days: Number(state.lead_time_days),
      expires_after_days: state.expires_after_days ? Number(state.expires_after_days) : null,
      send_reminders: state.send_reminders,
      reminder_hours_before: Number(state.reminder_hours_before),
      notify_on_assign: state.notify_on_assign,
      patient_selection: state.patient_selection,
      patient_ids: state.patient_selection === 'SPECIFIC' ? state.patient_ids : [],
      instructions: state.instructions,
      is_active: state.is_active,
    }

    if (!payload.name) {
      setErrors({ name: 'Give the schedule a name.' })
      return
    }
    if (!payload.form_template) {
      setErrors({ form_template: 'Choose which form to send.' })
      return
    }

    try {
      if (schedule) {
        await updateSchedule.mutateAsync({ id: schedule.id, payload })
        toast.success('Schedule updated')
      } else {
        await createSchedule.mutateAsync(payload)
        toast.success('Schedule created')
      }
      onOpenChange(false)
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fieldErrors())
        setFormError(error.message)
        return
      }
      setFormError(errorMessage(error))
    }
  }

  const rows = patients.data?.results ?? []
  const pending = createSchedule.isPending || updateSchedule.isPending

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="lg" className="max-h-[92vh]">
        <DialogHeader>
          <DialogTitle>{schedule ? 'Edit schedule' : 'New schedule'}</DialogTitle>
          <DialogDescription>
            Assignments are created automatically ahead of each due date, in your clinic&apos;s
            timezone.
          </DialogDescription>
        </DialogHeader>

        {formError ? (
          <Alert variant="destructive">
            <AlertCircle />
            <AlertDescription>{formError}</AlertDescription>
          </Alert>
        ) : null}

        <div className="scrollbar-thin -mx-1 space-y-4 overflow-y-auto px-1">
          <Field label="Schedule name" id="schedule-name" error={errors.name} required>
            <Input
              id="schedule-name"
              value={state.name}
              onChange={(event) => set('name', event.target.value)}
              placeholder="Weekly health check (Mondays)"
            />
          </Field>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Form" id="schedule-form" error={errors.form_template} required>
              <Select
                value={state.form_template}
                onValueChange={(value) => {
                  set('form_template', value)
                  set('pinned_version', '')
                }}
              >
                <SelectTrigger id="schedule-form">
                  <SelectValue placeholder="Choose a published form" />
                </SelectTrigger>
                <SelectContent>
                  {(forms.data ?? []).map((form) => (
                    <SelectItem key={form.id} value={form.id}>
                      {form.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>

            <Field label="Version to use" id="schedule-version">
              <Select
                value={state.version_policy}
                onValueChange={(value) => set('version_policy', value as State['version_policy'])}
              >
                <SelectTrigger id="schedule-version">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="LATEST_PUBLISHED">Always the latest published</SelectItem>
                  <SelectItem value="PINNED">Pin one version</SelectItem>
                </SelectContent>
              </Select>
            </Field>
          </div>

          {state.version_policy === 'PINNED' ? (
            <Field label="Pinned version" id="schedule-pinned" error={errors.pinned_version}>
              <Select value={state.pinned_version} onValueChange={(value) => set('pinned_version', value)}>
                <SelectTrigger id="schedule-pinned">
                  <SelectValue placeholder="Choose a version" />
                </SelectTrigger>
                <SelectContent>
                  {(selectedForm?.versions ?? []).map((version) => (
                    <SelectItem key={version.id} value={version.id}>
                      Version {version.version}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Repeats" id="schedule-frequency">
              <Select
                value={state.frequency}
                onValueChange={(value) => set('frequency', value as State['frequency'])}
              >
                <SelectTrigger id="schedule-frequency">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="WEEKLY">Weekly</SelectItem>
                  <SelectItem value="BIWEEKLY">Every two weeks</SelectItem>
                  <SelectItem value="MONTHLY">Monthly</SelectItem>
                  <SelectItem value="CUSTOM">Custom interval</SelectItem>
                </SelectContent>
              </Select>
            </Field>

            {state.frequency === 'WEEKLY' || state.frequency === 'BIWEEKLY' ? (
              <Field label="On" id="schedule-weekday" error={errors.weekday}>
                <Select value={state.weekday} onValueChange={(value) => set('weekday', value)}>
                  <SelectTrigger id="schedule-weekday">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {WEEKDAY_OPTIONS.map((option) => (
                      <SelectItem key={option.value} value={String(option.value)}>
                        {option.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
            ) : state.frequency === 'MONTHLY' ? (
              <Field label="Day of month" id="schedule-dom" error={errors.day_of_month}>
                <Input
                  id="schedule-dom"
                  type="number"
                  min={1}
                  max={31}
                  value={state.day_of_month}
                  onChange={(event) => set('day_of_month', event.target.value)}
                />
              </Field>
            ) : (
              <Field label="Every (days)" id="schedule-interval" error={errors.interval_days}>
                <Input
                  id="schedule-interval"
                  type="number"
                  min={1}
                  max={365}
                  value={state.interval_days}
                  onChange={(event) => set('interval_days', event.target.value)}
                />
              </Field>
            )}
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Starts" id="schedule-start" error={errors.start_date}>
              <Input
                id="schedule-start"
                type="date"
                value={state.start_date}
                onChange={(event) => set('start_date', event.target.value)}
              />
            </Field>
            <Field label="Ends (optional)" id="schedule-end" error={errors.end_date}>
              <Input
                id="schedule-end"
                type="date"
                value={state.end_date}
                onChange={(event) => set('end_date', event.target.value)}
              />
            </Field>
            <Field label="Due at" id="schedule-time">
              <Input
                id="schedule-time"
                type="time"
                value={state.due_time}
                onChange={(event) => set('due_time', event.target.value)}
              />
            </Field>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <Field
              label="Create ahead (days)"
              id="schedule-lead"
              hint="How early the patient sees it."
            >
              <Input
                id="schedule-lead"
                type="number"
                min={0}
                max={30}
                value={state.lead_time_days}
                onChange={(event) => set('lead_time_days', event.target.value)}
              />
            </Field>
            <Field
              label="Closes after (days)"
              id="schedule-expiry"
              hint="Leave blank to stay open."
            >
              <Input
                id="schedule-expiry"
                type="number"
                min={1}
                max={365}
                value={state.expires_after_days}
                onChange={(event) => set('expires_after_days', event.target.value)}
              />
            </Field>
            <Field label="Remind (hours before)" id="schedule-reminder">
              <Input
                id="schedule-reminder"
                type="number"
                min={1}
                max={720}
                disabled={!state.send_reminders}
                value={state.reminder_hours_before}
                onChange={(event) => set('reminder_hours_before', event.target.value)}
              />
            </Field>
          </div>

          <div className="space-y-2 rounded-md border border-border p-3">
            <label className="flex items-center gap-2.5 text-sm">
              <Checkbox
                checked={state.send_reminders}
                onCheckedChange={(next) => set('send_reminders', next === true)}
              />
              Send a reminder before the due date
            </label>
            <label className="flex items-center gap-2.5 text-sm">
              <Checkbox
                checked={state.notify_on_assign}
                onCheckedChange={(next) => set('notify_on_assign', next === true)}
              />
              Notify the patient when each form is created
            </label>
            <label className="flex items-center gap-2.5 text-sm">
              <Checkbox
                checked={state.is_active}
                onCheckedChange={(next) => set('is_active', next === true)}
              />
              Schedule is active
            </label>
          </div>

          <Field label="Who receives it" id="schedule-selection">
            <Select
              value={state.patient_selection}
              onValueChange={(value) => set('patient_selection', value as State['patient_selection'])}
            >
              <SelectTrigger id="schedule-selection">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="SPECIFIC">Selected patients</SelectItem>
                <SelectItem value="ALL_ACTIVE">All active patients</SelectItem>
              </SelectContent>
            </Select>
          </Field>

          {state.patient_selection === 'SPECIFIC' ? (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="schedule-patient-search">Patients</Label>
                <span className="text-xs text-muted-foreground tabular">
                  {state.patient_ids.length} selected
                </span>
              </div>
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  id="schedule-patient-search"
                  className="pl-8"
                  placeholder="Search active patients"
                  value={search}
                  onChange={(event) => {
                    setSearch(event.target.value)
                    pushSearch(event.target.value)
                  }}
                />
              </div>
              <div className="scrollbar-thin max-h-48 overflow-y-auto rounded-md border border-border">
                {patients.isLoading ? (
                  <p className="px-3 py-6 text-center text-sm text-muted-foreground">Loading…</p>
                ) : rows.length === 0 ? (
                  <p className="px-3 py-6 text-center text-sm text-muted-foreground">
                    No active patients found.
                  </p>
                ) : (
                  <ul className="divide-y divide-border">
                    {rows.map((patient) => {
                      const checked = state.patient_ids.includes(patient.id)
                      return (
                        <li key={patient.id}>
                          <label
                            className={cn(
                              'flex cursor-pointer items-center gap-3 px-3 py-2 text-sm hover:bg-muted/50',
                              checked && 'bg-primary-muted/50',
                            )}
                          >
                            <Checkbox
                              checked={checked}
                              onCheckedChange={(next) =>
                                set(
                                  'patient_ids',
                                  next === true
                                    ? [...state.patient_ids, patient.id]
                                    : state.patient_ids.filter((id) => id !== patient.id),
                                )
                              }
                            />
                            <span className="min-w-0 flex-1 truncate">
                              {patient.full_name}
                              <span className="ml-2 text-xs text-muted-foreground tabular">
                                {patient.patient_number}
                              </span>
                            </span>
                          </label>
                        </li>
                      )
                    })}
                  </ul>
                )}
              </div>
            </div>
          ) : null}

          <Field label="Instructions for the patient (optional)" id="schedule-instructions">
            <Textarea
              id="schedule-instructions"
              rows={2}
              value={state.instructions}
              onChange={(event) => set('instructions', event.target.value)}
            />
          </Field>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button onClick={submit} loading={pending}>
            {schedule ? 'Save schedule' : 'Create schedule'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function Field({
  label,
  id,
  error,
  hint,
  required,
  children,
}: {
  label: string
  id: string
  error?: string
  hint?: string
  required?: boolean
  children: React.ReactNode
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        {label}
        {required ? <span className="ml-0.5 text-destructive">*</span> : null}
      </Label>
      {children}
      {hint && !error ? <p className="text-xs text-muted-foreground">{hint}</p> : null}
      {error ? <p className="field-error">{error}</p> : null}
    </div>
  )
}

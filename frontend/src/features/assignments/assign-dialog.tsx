'use client'

import * as React from 'react'
import { useQuery } from '@tanstack/react-query'
import { AlertCircle, Check, Search } from 'lucide-react'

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
import { errorMessage } from '@/components/common/states'
import { useOrganizationId } from '@/features/auth/session'
import { useAssignableForms, useCreateAssignments } from '@/features/assignments/hooks'
import { patientApi } from '@/lib/api/endpoints'
import { fromDateTimeLocalValue, toDateTimeLocalValue } from '@/lib/format'
import { cn, debounce } from '@/lib/utils'

interface AssignDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Pre-selected patient, used when opening from a patient's own page. */
  patientId?: string
  patientName?: string
  onAssigned?: () => void
}

function defaultDueAt(): string {
  const date = new Date()
  date.setDate(date.getDate() + 7)
  date.setHours(18, 0, 0, 0)
  return toDateTimeLocalValue(date.toISOString())
}

export function AssignFormDialog({
  open,
  onOpenChange,
  patientId,
  patientName,
  onAssigned,
}: AssignDialogProps) {
  const organizationId = useOrganizationId()
  const forms = useAssignableForms()
  const createAssignments = useCreateAssignments()

  const [formVersionId, setFormVersionId] = React.useState('')
  const [selected, setSelected] = React.useState<string[]>(patientId ? [patientId] : [])
  const [dueAt, setDueAt] = React.useState(defaultDueAt())
  const [expiresAt, setExpiresAt] = React.useState('')
  const [priority, setPriority] = React.useState('NORMAL')
  const [instructions, setInstructions] = React.useState('')
  const [allowDuplicate, setAllowDuplicate] = React.useState(false)
  const [notify, setNotify] = React.useState(true)
  const [search, setSearch] = React.useState('')
  const [debouncedSearch, setDebouncedSearch] = React.useState('')
  const [formError, setFormError] = React.useState<string | null>(null)
  const [skipped, setSkipped] = React.useState<{ patient_name: string; reason: string }[]>([])

  const pushSearch = React.useMemo(
    () => debounce((value: string) => setDebouncedSearch(value), 300),
    [],
  )

  React.useEffect(() => {
    if (open) {
      setSelected(patientId ? [patientId] : [])
      setFormVersionId('')
      setDueAt(defaultDueAt())
      setExpiresAt('')
      setPriority('NORMAL')
      setInstructions('')
      setAllowDuplicate(false)
      setNotify(true)
      setSearch('')
      setDebouncedSearch('')
      setFormError(null)
      setSkipped([])
    }
  }, [open, patientId])

  const patients = useQuery({
    queryKey: ['assign-patient-picker', organizationId, debouncedSearch],
    queryFn: () =>
      patientApi.list(
        { search: debouncedSearch || undefined, status: 'ACTIVE', page_size: 50 },
        organizationId,
      ),
    enabled: open && !patientId && Boolean(organizationId),
  })

  const submit = async () => {
    setFormError(null)
    setSkipped([])

    if (!formVersionId) {
      setFormError('Choose which form to assign.')
      return
    }
    if (selected.length === 0) {
      setFormError('Choose at least one patient.')
      return
    }

    try {
      const result = await createAssignments.mutateAsync({
        patient_ids: selected,
        form_version_id: formVersionId,
        due_at: fromDateTimeLocalValue(dueAt),
        expires_at: fromDateTimeLocalValue(expiresAt),
        priority,
        instructions,
        allow_duplicate: allowDuplicate,
        send_notification: notify,
      })

      if (result.created_count > 0) {
        toast.success(
          `Assigned to ${result.created_count} patient${result.created_count === 1 ? '' : 's'}`,
        )
      }
      if (result.skipped_count > 0) {
        setSkipped(result.skipped)
        if (result.created_count === 0) {
          setFormError('No assignments were created.')
          return
        }
      }
      onAssigned?.()
      onOpenChange(false)
    } catch (error) {
      setFormError(errorMessage(error))
    }
  }

  const rows = patients.data?.results ?? []

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="lg">
        <DialogHeader>
          <DialogTitle>Assign a form</DialogTitle>
          <DialogDescription>
            {patientName
              ? `Send a published form to ${patientName}.`
              : 'Send a published form to one or more patients.'}
          </DialogDescription>
        </DialogHeader>

        {formError ? (
          <Alert variant="destructive">
            <AlertCircle />
            <AlertDescription>{formError}</AlertDescription>
          </Alert>
        ) : null}

        {skipped.length > 0 ? (
          <Alert variant="warning">
            <AlertCircle />
            <AlertDescription>
              <p className="font-medium text-foreground">
                {skipped.length} patient{skipped.length === 1 ? ' was' : 's were'} skipped
              </p>
              <ul className="mt-1 list-inside list-disc">
                {skipped.slice(0, 4).map((entry, index) => (
                  <li key={index}>
                    {entry.patient_name || 'Patient'}: {entry.reason}
                  </li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        ) : null}

        <div className="scrollbar-thin -mx-1 max-h-[60vh] space-y-4 overflow-y-auto px-1">
          <div className="space-y-1.5">
            <Label htmlFor="assign-form">Form</Label>
            {forms.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading forms…</p>
            ) : (forms.data?.length ?? 0) === 0 ? (
              <Alert variant="info">
                <AlertCircle />
                <AlertDescription>
                  No published forms yet. Publish a form before assigning it.
                </AlertDescription>
              </Alert>
            ) : (
              <Select value={formVersionId} onValueChange={setFormVersionId}>
                <SelectTrigger id="assign-form">
                  <SelectValue placeholder="Choose a published form" />
                </SelectTrigger>
                <SelectContent>
                  {forms.data?.map((form) => (
                    <SelectItem key={form.form_version_id} value={form.form_version_id}>
                      {form.form_name} (v{form.version})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
          </div>

          {!patientId ? (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="assign-search">Patients</Label>
                <span className="text-xs text-muted-foreground tabular">
                  {selected.length} selected
                </span>
              </div>
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  id="assign-search"
                  className="pl-8"
                  placeholder="Search active patients"
                  value={search}
                  onChange={(event) => {
                    setSearch(event.target.value)
                    pushSearch(event.target.value)
                  }}
                />
              </div>
              <div className="scrollbar-thin max-h-56 overflow-y-auto rounded-md border border-border">
                {patients.isLoading ? (
                  <p className="px-3 py-6 text-center text-sm text-muted-foreground">Loading…</p>
                ) : rows.length === 0 ? (
                  <p className="px-3 py-6 text-center text-sm text-muted-foreground">
                    No active patients found.
                  </p>
                ) : (
                  <ul className="divide-y divide-border">
                    {rows.map((patient) => {
                      const checked = selected.includes(patient.id)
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
                                setSelected((prev) =>
                                  next === true
                                    ? [...prev, patient.id]
                                    : prev.filter((id) => id !== patient.id),
                                )
                              }
                            />
                            <span className="min-w-0 flex-1">
                              <span className="block truncate font-medium">{patient.full_name}</span>
                              <span className="block truncate text-xs text-muted-foreground tabular">
                                {patient.patient_number}
                                {patient.open_assignment_count > 0
                                  ? ` · ${patient.open_assignment_count} open`
                                  : ''}
                              </span>
                            </span>
                            {checked ? <Check className="size-4 text-primary" /> : null}
                          </label>
                        </li>
                      )
                    })}
                  </ul>
                )}
              </div>
            </div>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="assign-due">Due</Label>
              <Input
                id="assign-due"
                type="datetime-local"
                value={dueAt}
                onChange={(event) => setDueAt(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="assign-expires">Closes (optional)</Label>
              <Input
                id="assign-expires"
                type="datetime-local"
                value={expiresAt}
                onChange={(event) => setExpiresAt(event.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                After this the patient can no longer submit.
              </p>
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="assign-priority">Priority</Label>
            <Select value={priority} onValueChange={setPriority}>
              <SelectTrigger id="assign-priority" className="sm:w-48">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="LOW">Low</SelectItem>
                <SelectItem value="NORMAL">Normal</SelectItem>
                <SelectItem value="HIGH">High</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="assign-instructions">Instructions for the patient (optional)</Label>
            <Textarea
              id="assign-instructions"
              rows={2}
              value={instructions}
              onChange={(event) => setInstructions(event.target.value)}
              placeholder="For example: please complete this before your Friday call."
            />
          </div>

          <div className="space-y-2 rounded-md border border-border p-3">
            <label className="flex items-start gap-2.5 text-sm">
              <Checkbox
                checked={notify}
                onCheckedChange={(next) => setNotify(next === true)}
                className="mt-0.5"
              />
              <span>
                Notify the patient now
                <span className="block text-xs text-muted-foreground">
                  Sends a secure link to their portal.
                </span>
              </span>
            </label>
            <label className="flex items-start gap-2.5 text-sm">
              <Checkbox
                checked={allowDuplicate}
                onCheckedChange={(next) => setAllowDuplicate(next === true)}
                className="mt-0.5"
              />
              <span>
                Allow a second copy
                <span className="block text-xs text-muted-foreground">
                  By default a patient cannot have two open copies of the same form.
                </span>
              </span>
            </label>
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button onClick={submit} loading={createAssignments.isPending}>
            Assign form
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

'use client'

import * as React from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

import { toast } from '@/components/ui/toaster'
import { Button } from '@/components/ui/button'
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
import { Alert, AlertDescription } from '@/components/ui/alert'
import { errorMessage } from '@/components/common/states'
import { useCreatePatient, useUpdatePatient } from '@/features/patients/hooks'
import { ApiError } from '@/lib/api/client'
import type { Patient } from '@/types/api'

const schema = z
  .object({
    first_name: z.string().trim().min(1, 'Enter a first name').max(80),
    last_name: z.string().trim().min(1, 'Enter a last name').max(80),
    patient_number: z.string().trim().max(32).optional(),
    date_of_birth: z.string().optional(),
    gender: z.enum(['FEMALE', 'MALE', 'OTHER', 'UNDISCLOSED']),
    email: z.string().trim().email('Enter a valid email address').or(z.literal('')),
    phone: z.string().trim().max(32),
    address: z.string().max(500),
    emergency_contact_name: z.string().trim().max(160),
    emergency_contact_phone: z.string().trim().max(32),
    notes: z.string().max(2000),
  })
  .refine((values) => Boolean(values.email || values.phone), {
    path: ['email'],
    message: 'Provide an email address or a phone number so the patient can be sent their forms.',
  })

type Values = z.infer<typeof schema>

const GENDERS = [
  { value: 'FEMALE', label: 'Female' },
  { value: 'MALE', label: 'Male' },
  { value: 'OTHER', label: 'Other' },
  { value: 'UNDISCLOSED', label: 'Prefer not to say' },
] as const

function toValues(patient?: Patient | null): Values {
  return {
    first_name: patient?.first_name ?? '',
    last_name: patient?.last_name ?? '',
    patient_number: patient?.patient_number ?? '',
    date_of_birth: patient?.date_of_birth ?? '',
    gender: (patient?.gender as Values['gender']) ?? 'UNDISCLOSED',
    email: patient?.email ?? '',
    phone: patient?.phone ?? '',
    address: patient?.address ?? '',
    emergency_contact_name: patient?.emergency_contact_name ?? '',
    emergency_contact_phone: patient?.emergency_contact_phone ?? '',
    notes: patient?.notes ?? '',
  }
}

export function PatientFormDialog({
  open,
  onOpenChange,
  patient,
  onSaved,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  patient?: Patient | null
  onSaved?: (patient: Patient) => void
}) {
  const isEdit = Boolean(patient)
  const [formError, setFormError] = React.useState<string | null>(null)

  const create = useCreatePatient()
  const update = useUpdatePatient(patient?.id ?? '')

  const {
    register,
    handleSubmit,
    reset,
    setValue,
    watch,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: toValues(patient) })

  React.useEffect(() => {
    if (open) {
      reset(toValues(patient))
      setFormError(null)
    }
  }, [open, patient, reset])

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null)
    const payload: Partial<Patient> = {
      ...values,
      date_of_birth: values.date_of_birth || null,
      patient_number: isEdit ? values.patient_number : values.patient_number || undefined,
    }
    if (!isEdit && !payload.patient_number) delete payload.patient_number

    try {
      const saved = isEdit
        ? await update.mutateAsync(payload)
        : await create.mutateAsync(payload)
      toast.success(isEdit ? 'Patient updated' : `${saved.full_name} added`)
      onSaved?.(saved)
      onOpenChange(false)
    } catch (error) {
      if (error instanceof ApiError) {
        const fields = error.fieldErrors()
        let matched = false
        for (const [field, message] of Object.entries(fields)) {
          if (field in toValues(null)) {
            setError(field as keyof Values, { message })
            matched = true
          }
        }
        if (!matched) setFormError(error.message)
        return
      }
      setFormError(errorMessage(error))
    }
  })

  const gender = watch('gender')

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="lg" className="max-h-[92vh]">
        <DialogHeader>
          <DialogTitle>{isEdit ? 'Edit patient' : 'Add a patient'}</DialogTitle>
          <DialogDescription>
            {isEdit
              ? 'Update the details held for this patient.'
              : 'A patient number is generated automatically unless you set one.'}
          </DialogDescription>
        </DialogHeader>

        {formError ? (
          <Alert variant="destructive">
            <AlertDescription>{formError}</AlertDescription>
          </Alert>
        ) : null}

        <form onSubmit={onSubmit} className="scrollbar-thin -mx-1 space-y-4 overflow-y-auto px-1" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="First name" error={errors.first_name?.message} id="first_name" required>
              <Input id="first_name" autoFocus {...register('first_name')} aria-invalid={Boolean(errors.first_name)} />
            </Field>
            <Field label="Last name" error={errors.last_name?.message} id="last_name" required>
              <Input id="last_name" {...register('last_name')} aria-invalid={Boolean(errors.last_name)} />
            </Field>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <Field
              label="Patient number"
              error={errors.patient_number?.message}
              id="patient_number"
              hint={isEdit ? undefined : 'Leave blank to generate'}
            >
              <Input id="patient_number" {...register('patient_number')} />
            </Field>
            <Field label="Date of birth" error={errors.date_of_birth?.message} id="date_of_birth">
              <Input id="date_of_birth" type="date" {...register('date_of_birth')} />
            </Field>
            <Field label="Gender" id="gender">
              <Select value={gender} onValueChange={(value) => setValue('gender', value as Values['gender'])}>
                <SelectTrigger id="gender">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {GENDERS.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Email address" error={errors.email?.message} id="email">
              <Input id="email" type="email" {...register('email')} aria-invalid={Boolean(errors.email)} />
            </Field>
            <Field label="Phone number" error={errors.phone?.message} id="phone">
              <Input id="phone" type="tel" {...register('phone')} aria-invalid={Boolean(errors.phone)} />
            </Field>
          </div>

          <Field label="Address" error={errors.address?.message} id="address">
            <Textarea id="address" rows={2} {...register('address')} />
          </Field>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label="Emergency contact"
              error={errors.emergency_contact_name?.message}
              id="emergency_contact_name"
            >
              <Input id="emergency_contact_name" {...register('emergency_contact_name')} />
            </Field>
            <Field
              label="Emergency contact phone"
              error={errors.emergency_contact_phone?.message}
              id="emergency_contact_phone"
            >
              <Input id="emergency_contact_phone" type="tel" {...register('emergency_contact_phone')} />
            </Field>
          </div>

          <Field label="Internal notes" id="notes" hint="Not shown to the patient.">
            <Textarea id="notes" rows={3} {...register('notes')} />
          </Field>

          <DialogFooter className="sticky bottom-0 -mx-1 bg-card px-1 pt-2">
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={isSubmitting || create.isPending || update.isPending}>
              {isEdit ? 'Save changes' : 'Add patient'}
            </Button>
          </DialogFooter>
        </form>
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

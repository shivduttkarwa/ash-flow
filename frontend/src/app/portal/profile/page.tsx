'use client'

import * as React from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ErrorState, errorMessage } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { toast } from '@/components/ui/toaster'
import { PortalShell } from '@/features/portal/portal-shell'
import { ApiError } from '@/lib/api/client'
import { portalApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import { formatDate } from '@/lib/format'

export default function PortalProfilePage() {
  return (
    <PortalShell>
      <ProfileContent />
    </PortalShell>
  )
}

function ProfileContent() {
  const queryClient = useQueryClient()

  const query = useQuery({
    queryKey: queryKeys.portalProfile,
    queryFn: () => portalApi.profile(),
  })

  const [form, setForm] = React.useState({
    phone: '',
    email: '',
    address: '',
    emergency_contact_name: '',
    emergency_contact_phone: '',
  })
  const [errors, setErrors] = React.useState<Record<string, string>>({})

  React.useEffect(() => {
    if (query.data) {
      setForm({
        phone: query.data.phone,
        email: query.data.email,
        address: query.data.address,
        emergency_contact_name: query.data.emergency_contact_name,
        emergency_contact_phone: query.data.emergency_contact_phone,
      })
    }
  }, [query.data])

  const save = useMutation({
    mutationFn: () => portalApi.updateProfile(form),
    onSuccess: () => {
      toast.success('Your details are up to date')
      setErrors({})
      void queryClient.invalidateQueries({ queryKey: queryKeys.portalProfile })
      void queryClient.invalidateQueries({ queryKey: queryKeys.portalSession })
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        setErrors(error.fieldErrors())
        return
      }
      toast.error(errorMessage(error))
    },
  })

  if (query.isLoading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <span className="sr-only">Loading</span>
        <Skeleton className="h-6 w-40" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }

  if (query.isError) {
    return (
      <div className="surface">
        <ErrorState
          title="We could not load your details"
          error={query.error}
          onRetry={() => void query.refetch()}
        />
      </div>
    )
  }

  const profile = query.data
  if (!profile) return null

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Your details</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Keep these up to date so your clinic can reach you.
        </p>
      </div>

      <div className="surface space-y-1 p-4">
        <p className="text-sm font-medium">{profile.full_name}</p>
        <p className="text-sm text-muted-foreground tabular">
          Patient number {profile.patient_number}
        </p>
        {profile.date_of_birth ? (
          <p className="text-sm text-muted-foreground">
            Born {formatDate(profile.date_of_birth)}
          </p>
        ) : null}
        <p className="pt-2 text-xs text-muted-foreground">
          Your name and date of birth are held by the clinic. Contact them if either is wrong.
        </p>
      </div>

      <form
        className="surface space-y-4 p-4"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate()
        }}
        noValidate
      >
        <div className="space-y-1.5">
          <Label htmlFor="profile-phone">Phone number</Label>
          <Input
            id="profile-phone"
            type="tel"
            inputMode="tel"
            className="h-11"
            value={form.phone}
            onChange={(event) => setForm((prev) => ({ ...prev, phone: event.target.value }))}
            aria-invalid={Boolean(errors.phone)}
          />
          {errors.phone ? <p className="field-error">{errors.phone}</p> : null}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="profile-email">Email address</Label>
          <Input
            id="profile-email"
            type="email"
            inputMode="email"
            className="h-11"
            value={form.email}
            onChange={(event) => setForm((prev) => ({ ...prev, email: event.target.value }))}
            aria-invalid={Boolean(errors.email)}
          />
          {errors.email ? <p className="field-error">{errors.email}</p> : null}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="profile-address">Address</Label>
          <Textarea
            id="profile-address"
            rows={3}
            value={form.address}
            onChange={(event) => setForm((prev) => ({ ...prev, address: event.target.value }))}
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="profile-emergency-name">Emergency contact</Label>
          <Input
            id="profile-emergency-name"
            className="h-11"
            value={form.emergency_contact_name}
            onChange={(event) =>
              setForm((prev) => ({ ...prev, emergency_contact_name: event.target.value }))
            }
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="profile-emergency-phone">Emergency contact phone</Label>
          <Input
            id="profile-emergency-phone"
            type="tel"
            inputMode="tel"
            className="h-11"
            value={form.emergency_contact_phone}
            onChange={(event) =>
              setForm((prev) => ({ ...prev, emergency_contact_phone: event.target.value }))
            }
            aria-invalid={Boolean(errors.emergency_contact_phone)}
          />
          {errors.emergency_contact_phone ? (
            <p className="field-error">{errors.emergency_contact_phone}</p>
          ) : null}
        </div>

        {Object.keys(errors).length > 0 ? (
          <Alert variant="destructive">
            <AlertDescription>Please check the highlighted details.</AlertDescription>
          </Alert>
        ) : null}

        <Button type="submit" className="h-11 w-full" loading={save.isPending}>
          Save my details
        </Button>
      </form>
    </div>
  )
}

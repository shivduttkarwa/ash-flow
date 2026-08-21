'use client'

import * as React from 'react'
import { Copy, KeyRound, Link2, ShieldOff } from 'lucide-react'

import { ConfirmDialog } from '@/components/common/confirm-dialog'
import { EmptyState, ErrorState, errorMessage } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Switch } from '@/components/ui/switch'
import { toast } from '@/components/ui/toaster'
import {
  useCreatePatientAccess,
  usePatientAccess,
  useRevokePatientAccess,
} from '@/features/patients/hooks'
import { formatDateTime, formatRelative } from '@/lib/format'
import type { Patient } from '@/types/api'

export function PatientAccessPanel({ patient }: { patient: Patient }) {
  const grants = usePatientAccess(patient.id)
  const createAccess = useCreatePatientAccess(patient.id)
  const revokeAccess = useRevokePatientAccess(patient.id)

  const [channel, setChannel] = React.useState<'EMAIL' | 'SMS'>(patient.email ? 'EMAIL' : 'SMS')
  const [sendInvitation, setSendInvitation] = React.useState(true)
  const [issuedUrl, setIssuedUrl] = React.useState<string | null>(null)
  const [createError, setCreateError] = React.useState<string | null>(null)
  const [revoking, setRevoking] = React.useState<string | null>(null)

  const handleCreate = async () => {
    setCreateError(null)
    setIssuedUrl(null)
    try {
      const result = await createAccess.mutateAsync({
        delivery_channel: channel,
        send_invitation: sendInvitation,
      })
      setIssuedUrl(result.access_url)
      toast.success(
        sendInvitation ? 'Secure link created and sent' : 'Secure link created',
      )
    } catch (error) {
      setCreateError(errorMessage(error))
    }
  }

  const copyLink = async () => {
    if (!issuedUrl) return
    try {
      await navigator.clipboard.writeText(issuedUrl)
      toast.success('Link copied')
    } catch {
      toast.error('Could not copy automatically. Select the link and copy it manually.')
    }
  }

  return (
    <div className="space-y-5">
      <section className="surface p-5">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-md bg-primary-muted">
            <KeyRound className="size-4 text-primary" />
          </span>
          <div className="min-w-0 flex-1">
            <h2 className="text-sm font-semibold">Issue a secure link</h2>
            <p className="mt-0.5 text-sm text-muted-foreground">
              The link is shown once and delivered to the patient. Opening it still requires a
              one-time code sent at that moment, so the link on its own is not enough.
            </p>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="access-channel">Deliver by</Label>
                <Select
                  value={channel}
                  onValueChange={(value) => setChannel(value as 'EMAIL' | 'SMS')}
                >
                  <SelectTrigger id="access-channel">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="EMAIL" disabled={!patient.email}>
                      Email {patient.email ? `(${patient.email})` : '(none on record)'}
                    </SelectItem>
                    <SelectItem value="SMS" disabled={!patient.phone}>
                      SMS {patient.phone ? `(${patient.phone})` : '(none on record)'}
                    </SelectItem>
                  </SelectContent>
                </Select>
              </div>

              <div className="flex items-end">
                <label className="flex items-center gap-2.5 text-sm">
                  <Switch checked={sendInvitation} onCheckedChange={setSendInvitation} />
                  Send the invitation now
                </label>
              </div>
            </div>

            {createError ? (
              <Alert variant="destructive" className="mt-3">
                <AlertDescription>{createError}</AlertDescription>
              </Alert>
            ) : null}

            <Button
              className="mt-4"
              onClick={handleCreate}
              loading={createAccess.isPending}
              disabled={patient.status !== 'ACTIVE'}
            >
              <Link2 />
              Create secure link
            </Button>
            {patient.status !== 'ACTIVE' ? (
              <p className="mt-2 text-xs text-muted-foreground">
                Access can only be issued to an active patient.
              </p>
            ) : null}

            {issuedUrl ? (
              <Alert variant="success" className="mt-4">
                <AlertDescription>
                  <p className="font-medium text-foreground">
                    This link is shown once. Copy it now if you need to deliver it yourself.
                  </p>
                  <div className="mt-2 flex flex-col gap-2 sm:flex-row">
                    <Input readOnly value={issuedUrl} className="font-mono text-xs" onFocus={(event) => event.currentTarget.select()} />
                    <Button variant="outline" onClick={copyLink} className="shrink-0">
                      <Copy />
                      Copy
                    </Button>
                  </div>
                </AlertDescription>
              </Alert>
            ) : null}
          </div>
        </div>
      </section>

      <section className="surface overflow-hidden">
        <div className="border-b border-border px-5 py-3">
          <h2 className="text-sm font-semibold">Access history</h2>
        </div>

        {grants.isLoading ? (
          <div className="space-y-3 p-5">
            <Skeleton className="h-4 w-2/3" />
            <Skeleton className="h-4 w-1/2" />
          </div>
        ) : grants.isError ? (
          <ErrorState
            title="Unable to load access grants"
            error={grants.error}
            onRetry={() => void grants.refetch()}
          />
        ) : (grants.data?.length ?? 0) === 0 ? (
          <EmptyState
            icon={KeyRound}
            title="No secure links yet"
            description="Create one so the patient can reach their forms."
          />
        ) : (
          <ul className="divide-y divide-border">
            {grants.data?.map((grant) => (
              <li key={grant.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-medium">
                      {grant.delivery_channel === 'SMS' ? 'SMS' : 'Email'} ·{' '}
                      {grant.masked_destination || 'no destination'}
                    </span>
                    {grant.revoked_at ? (
                      <Badge variant="muted">Revoked</Badge>
                    ) : grant.is_usable ? (
                      <Badge variant="success">Active</Badge>
                    ) : (
                      <Badge variant="warning">Expired</Badge>
                    )}
                  </div>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    Created {formatRelative(grant.created_at)} by {grant.created_by_name} · expires{' '}
                    {formatDateTime(grant.expires_at)}
                    {grant.last_used_at ? ` · last used ${formatRelative(grant.last_used_at)}` : ''}
                    {grant.use_count ? ` · used ${grant.use_count}×` : ''}
                  </p>
                </div>
                {!grant.revoked_at ? (
                  <Button variant="outline" size="sm" onClick={() => setRevoking(grant.id)}>
                    <ShieldOff />
                    Revoke
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>

      <ConfirmDialog
        open={Boolean(revoking)}
        onOpenChange={(open) => !open && setRevoking(null)}
        title="Revoke this secure link?"
        description="The patient will be signed out immediately and the link will stop working. You can issue a new one at any time."
        confirmLabel="Revoke access"
        destructive
        loading={revokeAccess.isPending}
        onConfirm={async () => {
          if (!revoking) return
          try {
            await revokeAccess.mutateAsync(revoking)
            toast.success('Access revoked')
          } catch (error) {
            toast.error(errorMessage(error))
          } finally {
            setRevoking(null)
          }
        }}
      />
    </div>
  )
}

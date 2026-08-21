'use client'

import * as React from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Building2, KeyRound, Trash2, UserPlus, Users } from 'lucide-react'

import { ConfirmDialog } from '@/components/common/confirm-dialog'
import { PageHeader } from '@/components/common/page-header'
import { DetailSkeleton, EmptyState, ErrorState, errorMessage } from '@/components/common/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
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
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import { toast } from '@/components/ui/toaster'
import { useOrganizationId, useSession } from '@/features/auth/session'
import { ApiError } from '@/lib/api/client'
import { authApi, organizationApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import { COMMON_TIMEZONES } from '@/lib/timezones'
import type { Membership } from '@/types/api'

export default function SettingsPage() {
  const { can } = useSession()

  return (
    <>
      <PageHeader
        title="Settings"
        description="Your profile, your organization, and who can do what."
      />

      <Tabs defaultValue="profile">
        <TabsList>
          <TabsTrigger value="profile">Your profile</TabsTrigger>
          {can('manage_organization') ? (
            <TabsTrigger value="organization">Organization</TabsTrigger>
          ) : null}
          <TabsTrigger value="members">Team</TabsTrigger>
        </TabsList>

        <TabsContent value="profile">
          <ProfilePanel />
        </TabsContent>

        {can('manage_organization') ? (
          <TabsContent value="organization">
            <OrganizationPanel />
          </TabsContent>
        ) : null}

        <TabsContent value="members">
          <MembersPanel />
        </TabsContent>
      </Tabs>
    </>
  )
}

function ProfilePanel() {
  const { session, refresh } = useSession()
  const [firstName, setFirstName] = React.useState('')
  const [lastName, setLastName] = React.useState('')
  const [phone, setPhone] = React.useState('')

  const [currentPassword, setCurrentPassword] = React.useState('')
  const [newPassword, setNewPassword] = React.useState('')
  const [passwordErrors, setPasswordErrors] = React.useState<Record<string, string>>({})

  React.useEffect(() => {
    if (session) {
      setFirstName(session.user.first_name)
      setLastName(session.user.last_name)
      setPhone(session.user.phone)
    }
  }, [session])

  const updateProfile = useMutation({
    mutationFn: () => authApi.updateProfile({ first_name: firstName, last_name: lastName, phone }),
    onSuccess: async () => {
      toast.success('Profile updated')
      await refresh()
    },
    onError: (error) => toast.error(errorMessage(error)),
  })

  const changePassword = useMutation({
    mutationFn: () => authApi.changePassword(currentPassword, newPassword),
    onSuccess: () => {
      toast.success('Password updated')
      setCurrentPassword('')
      setNewPassword('')
      setPasswordErrors({})
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        setPasswordErrors(error.fieldErrors())
        return
      }
      toast.error(errorMessage(error))
    },
  })

  if (!session) return <DetailSkeleton />

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Your details</CardTitle>
        </CardHeader>
        <CardContent>
          <form
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault()
              updateProfile.mutate()
            }}
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="profile-first">First name</Label>
                <Input
                  id="profile-first"
                  value={firstName}
                  onChange={(event) => setFirstName(event.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="profile-last">Last name</Label>
                <Input
                  id="profile-last"
                  value={lastName}
                  onChange={(event) => setLastName(event.target.value)}
                />
              </div>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="profile-email">Email address</Label>
              <Input id="profile-email" value={session.user.email} disabled />
              <p className="text-xs text-muted-foreground">
                Contact an administrator to change your sign-in address.
              </p>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="profile-phone">Phone</Label>
              <Input
                id="profile-phone"
                type="tel"
                value={phone}
                onChange={(event) => setPhone(event.target.value)}
              />
            </div>
            <Button type="submit" loading={updateProfile.isPending}>
              Save changes
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <KeyRound className="size-4 text-muted-foreground" />
            Change password
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault()
              changePassword.mutate()
            }}
          >
            <div className="space-y-1.5">
              <Label htmlFor="current-password">Current password</Label>
              <Input
                id="current-password"
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                aria-invalid={Boolean(passwordErrors.current_password)}
              />
              {passwordErrors.current_password ? (
                <p className="field-error">{passwordErrors.current_password}</p>
              ) : null}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="new-password">New password</Label>
              <Input
                id="new-password"
                type="password"
                autoComplete="new-password"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                aria-invalid={Boolean(passwordErrors.new_password)}
              />
              {passwordErrors.new_password ? (
                <p className="field-error">{passwordErrors.new_password}</p>
              ) : (
                <p className="text-xs text-muted-foreground">At least 10 characters.</p>
              )}
            </div>
            <Button
              type="submit"
              loading={changePassword.isPending}
              disabled={!currentPassword || !newPassword}
            >
              Update password
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}

function OrganizationPanel() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()

  const query = useQuery({
    queryKey: queryKeys.organization(organizationId),
    queryFn: () => organizationApi.current(organizationId),
    enabled: Boolean(organizationId),
  })

  const [form, setForm] = React.useState({
    name: '',
    email: '',
    phone: '',
    address: '',
    timezone: 'UTC',
  })
  const [errors, setErrors] = React.useState<Record<string, string>>({})

  React.useEffect(() => {
    if (query.data) {
      setForm({
        name: query.data.name,
        email: query.data.email,
        phone: query.data.phone,
        address: query.data.address,
        timezone: query.data.timezone,
      })
    }
  }, [query.data])

  const save = useMutation({
    mutationFn: () => organizationApi.update(form, organizationId),
    onSuccess: () => {
      toast.success('Organization updated')
      setErrors({})
      void queryClient.invalidateQueries({ queryKey: queryKeys.organization(organizationId) })
      void queryClient.invalidateQueries({ queryKey: ['session'] })
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        setErrors(error.fieldErrors())
        return
      }
      toast.error(errorMessage(error))
    },
  })

  if (query.isLoading) return <DetailSkeleton />
  if (query.isError) {
    return (
      <Card>
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      </Card>
    )
  }

  const timezones = Array.from(new Set([form.timezone, ...COMMON_TIMEZONES])).filter(Boolean)

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Building2 className="size-4 text-muted-foreground" />
          Organization details
        </CardTitle>
      </CardHeader>
      <CardContent>
        <form
          className="max-w-2xl space-y-4"
          onSubmit={(event) => {
            event.preventDefault()
            save.mutate()
          }}
        >
          <div className="space-y-1.5">
            <Label htmlFor="org-name">Name</Label>
            <Input
              id="org-name"
              value={form.name}
              onChange={(event) => setForm((prev) => ({ ...prev, name: event.target.value }))}
              aria-invalid={Boolean(errors.name)}
            />
            {errors.name ? <p className="field-error">{errors.name}</p> : null}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="org-email">Contact email</Label>
              <Input
                id="org-email"
                type="email"
                value={form.email}
                onChange={(event) => setForm((prev) => ({ ...prev, email: event.target.value }))}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="org-phone">Phone</Label>
              <Input
                id="org-phone"
                type="tel"
                value={form.phone}
                onChange={(event) => setForm((prev) => ({ ...prev, phone: event.target.value }))}
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="org-address">Address</Label>
            <Textarea
              id="org-address"
              rows={2}
              value={form.address}
              onChange={(event) => setForm((prev) => ({ ...prev, address: event.target.value }))}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="org-timezone">Timezone</Label>
            <Select
              value={form.timezone}
              onValueChange={(value) => setForm((prev) => ({ ...prev, timezone: value }))}
            >
              <SelectTrigger id="org-timezone" className="sm:w-80">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {timezones.map((zone) => (
                  <SelectItem key={zone} value={zone}>
                    {zone}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <p className="text-xs text-muted-foreground">
              Due dates and recurring schedules are evaluated in this timezone.
            </p>
          </div>

          <Button type="submit" loading={save.isPending}>
            Save organization
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}

const ROLE_LABELS: Record<string, string> = {
  OWNER: 'Owner',
  ADMIN: 'Admin',
  STAFF: 'Staff',
  REVIEWER: 'Doctor / reviewer',
}

function MembersPanel() {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  const { can, session } = useSession()

  const [inviteOpen, setInviteOpen] = React.useState(false)
  const [removing, setRemoving] = React.useState<Membership | null>(null)

  const query = useQuery({
    queryKey: queryKeys.members(organizationId),
    queryFn: () => organizationApi.members({ page_size: 100 }, organizationId),
    enabled: Boolean(organizationId),
  })

  const updateMember = useMutation({
    mutationFn: ({ id, role }: { id: string; role: string }) =>
      organizationApi.updateMember(id, { role }, organizationId),
    onSuccess: () => {
      toast.success('Role updated')
      void queryClient.invalidateQueries({ queryKey: ['members'] })
    },
    onError: (error) => toast.error(errorMessage(error)),
  })

  const removeMember = useMutation({
    mutationFn: (id: string) => organizationApi.removeMember(id, organizationId),
    onSuccess: () => {
      toast.success('Member removed')
      void queryClient.invalidateQueries({ queryKey: ['members'] })
    },
    onError: (error) => toast.error(errorMessage(error)),
  })

  const members = query.data?.results ?? []

  return (
    <>
      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <CardTitle className="flex items-center gap-2">
            <Users className="size-4 text-muted-foreground" />
            Team members
          </CardTitle>
          {can('manage_members') ? (
            <Button size="sm" onClick={() => setInviteOpen(true)}>
              <UserPlus />
              Add member
            </Button>
          ) : null}
        </CardHeader>
        <CardContent className="px-0 pb-0">
          {query.isLoading ? (
            <div className="p-5">
              <DetailSkeleton />
            </div>
          ) : query.isError ? (
            <ErrorState error={query.error} onRetry={() => void query.refetch()} />
          ) : members.length === 0 ? (
            <EmptyState icon={Users} title="No members yet" />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead>Email</TableHead>
                  <TableHead>Role</TableHead>
                  <TableHead>Status</TableHead>
                  {can('manage_members') ? <TableHead className="w-10" /> : null}
                </TableRow>
              </TableHeader>
              <TableBody>
                {members.map((member) => {
                  const isSelf = member.user.id === session?.user.id
                  return (
                    <TableRow key={member.id}>
                      <TableCell>
                        <span className="font-medium">{member.user.full_name}</span>
                        {member.title ? (
                          <span className="block text-xs text-muted-foreground">
                            {member.title}
                          </span>
                        ) : null}
                      </TableCell>
                      <TableCell className="text-sm text-muted-foreground">
                        {member.user.email}
                      </TableCell>
                      <TableCell>
                        {can('manage_members') && !isSelf ? (
                          <Select
                            value={member.role}
                            onValueChange={(role) => updateMember.mutate({ id: member.id, role })}
                          >
                            <SelectTrigger
                              className="w-44"
                              aria-label={`Role for ${member.user.full_name}`}
                            >
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              {Object.entries(ROLE_LABELS).map(([value, label]) => (
                                <SelectItem key={value} value={value}>
                                  {label}
                                </SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                        ) : (
                          <Badge variant="outline">{ROLE_LABELS[member.role] ?? member.role}</Badge>
                        )}
                      </TableCell>
                      <TableCell>
                        <Badge variant={member.status === 'ACTIVE' ? 'success' : 'muted'}>
                          {member.status.toLowerCase()}
                        </Badge>
                      </TableCell>
                      {can('manage_members') ? (
                        <TableCell>
                          {!isSelf ? (
                            <Button
                              variant="ghost"
                              size="icon-sm"
                              className="text-destructive"
                              aria-label={`Remove ${member.user.full_name}`}
                              onClick={() => setRemoving(member)}
                            >
                              <Trash2 />
                            </Button>
                          ) : null}
                        </TableCell>
                      ) : null}
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <InviteDialog open={inviteOpen} onOpenChange={setInviteOpen} />

      <ConfirmDialog
        open={Boolean(removing)}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={`Remove ${removing?.user.full_name ?? ''}?`}
        description="They lose access to this organization immediately. Their account and anything they created are kept."
        confirmLabel="Remove member"
        destructive
        loading={removeMember.isPending}
        onConfirm={async () => {
          if (!removing) return
          await removeMember.mutateAsync(removing.id)
          setRemoving(null)
        }}
      />
    </>
  )
}

function InviteDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const organizationId = useOrganizationId()
  const queryClient = useQueryClient()
  const [form, setForm] = React.useState({
    email: '',
    first_name: '',
    last_name: '',
    role: 'STAFF',
    title: '',
  })
  const [errors, setErrors] = React.useState<Record<string, string>>({})

  React.useEffect(() => {
    if (open) {
      setForm({ email: '', first_name: '', last_name: '', role: 'STAFF', title: '' })
      setErrors({})
    }
  }, [open])

  const invite = useMutation({
    mutationFn: () => organizationApi.addMember(form, organizationId),
    onSuccess: () => {
      toast.success('Member added and invited by email')
      void queryClient.invalidateQueries({ queryKey: ['members'] })
      onOpenChange(false)
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        setErrors(error.fieldErrors())
        if (Object.keys(error.fieldErrors()).length === 0) toast.error(error.message)
        return
      }
      toast.error(errorMessage(error))
    },
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="sm">
        <DialogHeader>
          <DialogTitle>Add a team member</DialogTitle>
          <DialogDescription>
            They receive an email with a link to set their password.
          </DialogDescription>
        </DialogHeader>

        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault()
            invite.mutate()
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="invite-first">First name</Label>
              <Input
                id="invite-first"
                value={form.first_name}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, first_name: event.target.value }))
                }
                aria-invalid={Boolean(errors.first_name)}
              />
              {errors.first_name ? <p className="field-error">{errors.first_name}</p> : null}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="invite-last">Last name</Label>
              <Input
                id="invite-last"
                value={form.last_name}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, last_name: event.target.value }))
                }
                aria-invalid={Boolean(errors.last_name)}
              />
              {errors.last_name ? <p className="field-error">{errors.last_name}</p> : null}
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="invite-email">Email address</Label>
            <Input
              id="invite-email"
              type="email"
              value={form.email}
              onChange={(event) => setForm((prev) => ({ ...prev, email: event.target.value }))}
              aria-invalid={Boolean(errors.email)}
            />
            {errors.email ? <p className="field-error">{errors.email}</p> : null}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="invite-role">Role</Label>
            <Select
              value={form.role}
              onValueChange={(role) => setForm((prev) => ({ ...prev, role }))}
            >
              <SelectTrigger id="invite-role">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {Object.entries(ROLE_LABELS).map(([value, label]) => (
                  <SelectItem key={value} value={value}>
                    {label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {errors.role ? <p className="field-error">{errors.role}</p> : null}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="invite-title">Job title (optional)</Label>
            <Input
              id="invite-title"
              value={form.title}
              onChange={(event) => setForm((prev) => ({ ...prev, title: event.target.value }))}
            />
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={invite.isPending}>
              Add member
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

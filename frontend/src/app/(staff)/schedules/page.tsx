'use client'

import * as React from 'react'
import { CalendarClock, Pencil, Play, Plus, Trash2 } from 'lucide-react'

import { ConfirmDialog } from '@/components/common/confirm-dialog'
import { PageHeader } from '@/components/common/page-header'
import { EmptyState, ErrorState, TableSkeleton, errorMessage } from '@/components/common/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { toast } from '@/components/ui/toaster'
import { useSession } from '@/features/auth/session'
import { ScheduleDialog } from '@/features/schedules/schedule-dialog'
import {
  useDeleteSchedule,
  useRunSchedule,
  useSchedules,
} from '@/features/schedules/hooks'
import { formatDate, formatDateTime, formatRelative } from '@/lib/format'
import type { FormSchedule } from '@/types/api'

export default function SchedulesPage() {
  const { can } = useSession()
  const { data, isLoading, isError, error, refetch } = useSchedules()
  const runSchedule = useRunSchedule()
  const deleteSchedule = useDeleteSchedule()

  const [dialogOpen, setDialogOpen] = React.useState(false)
  const [editing, setEditing] = React.useState<FormSchedule | null>(null)
  const [deleting, setDeleting] = React.useState<FormSchedule | null>(null)

  const schedules = data?.results ?? []

  const openCreate = () => {
    setEditing(null)
    setDialogOpen(true)
  }

  const openEdit = (schedule: FormSchedule) => {
    setEditing(schedule)
    setDialogOpen(true)
  }

  return (
    <>
      <PageHeader
        title="Schedules"
        description="Recurring forms that create themselves, so nobody has to remember the weekly round."
        actions={
          can('manage_schedules') ? (
            <Button onClick={openCreate}>
              <Plus />
              New schedule
            </Button>
          ) : null
        }
      />

      {isLoading ? (
        <Card>
          <TableSkeleton columns={4} />
        </Card>
      ) : isError ? (
        <Card>
          <ErrorState
            title="Unable to load schedules"
            error={error}
            onRetry={() => void refetch()}
          />
        </Card>
      ) : schedules.length === 0 ? (
        <Card>
          <EmptyState
            icon={CalendarClock}
            title="No schedules yet"
            description="Set one up to send a form automatically every week, fortnight or month."
            action={
              can('manage_schedules') ? (
                <Button size="sm" onClick={openCreate}>
                  <Plus />
                  New schedule
                </Button>
              ) : null
            }
          />
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {schedules.map((schedule) => (
            <Card key={schedule.id} className="flex flex-col">
              <div className="flex items-start justify-between gap-3 p-5 pb-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="truncate text-base font-semibold">{schedule.name}</h2>
                    {schedule.is_active ? (
                      <Badge variant="success">Active</Badge>
                    ) : (
                      <Badge variant="muted">Paused</Badge>
                    )}
                  </div>
                  <p className="mt-0.5 text-sm text-muted-foreground">
                    {schedule.form_name} · {schedule.cadence} at {schedule.due_time.slice(0, 5)}
                  </p>
                </div>
              </div>

              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 px-5 pb-3 text-sm">
                <Row label="Patients" value={`${schedule.patient_count}`} />
                <Row
                  label="Version"
                  value={
                    schedule.version_policy === 'PINNED' ? 'Pinned' : 'Latest published'
                  }
                />
                <Row label="Starts" value={formatDate(schedule.start_date)} />
                <Row label="Ends" value={schedule.end_date ? formatDate(schedule.end_date) : 'No end'} />
                <Row
                  label="Reminders"
                  value={
                    schedule.send_reminders
                      ? `${schedule.reminder_hours_before}h before`
                      : 'Off'
                  }
                />
                <Row label="Timezone" value={schedule.effective_timezone} />
              </dl>

              {schedule.next_occurrences.length > 0 ? (
                <div className="px-5 pb-3">
                  <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                    Next due dates
                  </p>
                  <ul className="mt-1 flex flex-wrap gap-1.5">
                    {schedule.next_occurrences.slice(0, 4).map((occurrence) => (
                      <li key={occurrence}>
                        <Badge variant="outline">{formatDateTime(occurrence)}</Badge>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div className="mt-auto flex flex-wrap items-center gap-2 border-t border-border px-5 py-3">
                {can('manage_schedules') ? (
                  <>
                    <Button variant="outline" size="sm" onClick={() => openEdit(schedule)}>
                      <Pencil />
                      Edit
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      loading={runSchedule.isPending}
                      onClick={async () => {
                        try {
                          const result = await runSchedule.mutateAsync(schedule.id)
                          toast.success(
                            result.created > 0
                              ? `Created ${result.created} assignment${result.created === 1 ? '' : 's'}`
                              : 'Nothing new to create right now',
                          )
                        } catch (runError) {
                          toast.error(errorMessage(runError))
                        }
                      }}
                    >
                      <Play />
                      Run now
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-destructive"
                      onClick={() => setDeleting(schedule)}
                    >
                      <Trash2 />
                      Delete
                    </Button>
                  </>
                ) : null}
                <span className="ml-auto text-xs text-muted-foreground">
                  {schedule.last_run_at
                    ? `Last run ${formatRelative(schedule.last_run_at)} · ${schedule.last_generated_count} created`
                    : 'Not run yet'}
                </span>
              </div>
            </Card>
          ))}
        </div>
      )}

      <ScheduleDialog open={dialogOpen} onOpenChange={setDialogOpen} schedule={editing} />

      <ConfirmDialog
        open={Boolean(deleting)}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={`Delete "${deleting?.name ?? ''}"?`}
        description="Assignments already created stay where they are. No new ones will be generated."
        confirmLabel="Delete schedule"
        destructive
        loading={deleteSchedule.isPending}
        onConfirm={async () => {
          if (!deleting) return
          try {
            await deleteSchedule.mutateAsync(deleting.id)
            toast.success('Schedule deleted')
            setDeleting(null)
          } catch (deleteError) {
            toast.error(errorMessage(deleteError))
          }
        }}
      />
    </>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm">{value}</dd>
    </div>
  )
}

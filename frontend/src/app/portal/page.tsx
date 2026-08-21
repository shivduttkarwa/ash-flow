'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, ChevronRight, ClipboardList, Clock } from 'lucide-react'

import { EmptyState, ErrorState } from '@/components/common/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { PortalShell } from '@/features/portal/portal-shell'
import { portalApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import { formatDate, formatDueDate, formatOverdue } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { PortalAssignment } from '@/types/api'

export default function PortalDashboardPage() {
  return (
    <PortalShell>
      <DashboardContent />
    </PortalShell>
  )
}

function DashboardContent() {
  const query = useQuery({
    queryKey: queryKeys.portalDashboard,
    queryFn: () => portalApi.dashboard(),
  })

  if (query.isLoading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <span className="sr-only">Loading your forms</span>
        <Skeleton className="h-7 w-48" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
    )
  }

  if (query.isError) {
    return (
      <div className="surface">
        <ErrorState
          title="We could not load your forms"
          error={query.error}
          onRetry={() => void query.refetch()}
        />
      </div>
    )
  }

  const data = query.data
  if (!data) return null

  const { counts, pending, recent_submissions: recent } = data
  const firstName = data.patient.first_name || 'there'

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Hello {firstName}</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          {counts.pending === 0
            ? 'You have nothing to complete right now.'
            : counts.overdue > 0
              ? `You have ${counts.pending} form${counts.pending === 1 ? '' : 's'} to complete, and ${counts.overdue} ${counts.overdue === 1 ? 'is' : 'are'} overdue.`
              : `You have ${counts.pending} form${counts.pending === 1 ? '' : 's'} to complete.`}
        </p>
      </div>

      {counts.pending > 0 ? (
        <div className="grid grid-cols-3 gap-2">
          <Stat label="To do" value={counts.pending} icon={ClipboardList} />
          <Stat label="Due today" value={counts.due_today} icon={Clock} tone="warning" />
          <Stat label="Overdue" value={counts.overdue} icon={AlertTriangle} tone="danger" />
        </div>
      ) : null}

      <section aria-labelledby="pending-heading" className="space-y-3">
        <h2 id="pending-heading" className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
          Your forms
        </h2>

        {pending.length === 0 ? (
          <div className="surface">
            <EmptyState
              icon={CheckCircle2}
              title="All done"
              description="There is nothing waiting for you. We will let you know when your next form is ready."
            />
          </div>
        ) : (
          <ul className="space-y-3">
            {pending.map((assignment) => (
              <li key={assignment.id}>
                <AssignmentCard assignment={assignment} />
              </li>
            ))}
          </ul>
        )}
      </section>

      {recent.length > 0 ? (
        <section aria-labelledby="recent-heading" className="space-y-3">
          <div className="flex items-center justify-between">
            <h2
              id="recent-heading"
              className="text-sm font-semibold uppercase tracking-wide text-muted-foreground"
            >
              Recently submitted
            </h2>
            <Button asChild variant="ghost" size="sm">
              <Link href="/portal/history">See all</Link>
            </Button>
          </div>
          <ul className="surface divide-y divide-border">
            {recent.map((submission) => (
              <li key={submission.id}>
                <Link
                  href={`/portal/history/${submission.id}`}
                  className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-muted/50"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{submission.form_name}</p>
                    <p className="text-xs text-muted-foreground">
                      {formatDate(submission.submitted_at)}
                    </p>
                  </div>
                  <span className="flex items-center gap-2">
                    {submission.status === 'REVIEWED' ? (
                      <Badge variant="success">Reviewed</Badge>
                    ) : (
                      <Badge variant="muted">Received</Badge>
                    )}
                    <ChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  )
}

function Stat({
  label,
  value,
  icon: Icon,
  tone = 'default',
}: {
  label: string
  value: number
  icon: React.ComponentType<{ className?: string }>
  tone?: 'default' | 'warning' | 'danger'
}) {
  return (
    <div className="surface px-3 py-2.5 text-center">
      <Icon
        className={cn(
          'mx-auto size-4',
          tone === 'warning' && value > 0 && 'text-warning',
          tone === 'danger' && value > 0 && 'text-destructive',
          (tone === 'default' || value === 0) && 'text-muted-foreground',
        )}
        aria-hidden="true"
      />
      <p
        className={cn(
          'mt-1 text-xl font-semibold tabular',
          tone === 'danger' && value > 0 && 'text-destructive',
        )}
      >
        {value}
      </p>
      <p className="text-2xs text-muted-foreground">{label}</p>
    </div>
  )
}

function AssignmentCard({ assignment }: { assignment: PortalAssignment }) {
  const isOverdue = assignment.is_overdue
  const isReopened = assignment.status === 'REOPENED'
  const inProgress = assignment.status === 'IN_PROGRESS'

  return (
    <Link
      href={`/portal/forms/${assignment.id}`}
      className={cn(
        'surface block p-4 transition-colors hover:border-primary/40',
        isOverdue && 'border-destructive/40',
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold leading-tight">{assignment.form_name}</p>
          {assignment.form_description ? (
            <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">
              {assignment.form_description}
            </p>
          ) : null}
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1">
          {isReopened ? <Badge variant="warning">Needs another look</Badge> : null}
          {inProgress ? <Badge variant="info">In progress</Badge> : null}
          {assignment.priority === 'HIGH' ? <Badge variant="danger">Important</Badge> : null}
        </div>
      </div>

      {assignment.instructions ? (
        <p className="mt-2 rounded-md bg-muted/60 px-3 py-2 text-sm">{assignment.instructions}</p>
      ) : null}

      <div className="mt-3 flex items-center justify-between gap-2">
        <p className={cn('text-sm', isOverdue ? 'text-destructive' : 'text-muted-foreground')}>
          {isOverdue
            ? formatOverdue(assignment.due_at)
            : assignment.due_at
              ? `Due ${formatDueDate(assignment.due_at)}`
              : 'No due date'}
        </p>
        <span className="inline-flex items-center gap-1 text-sm font-medium text-primary">
          {inProgress || isReopened ? 'Continue' : 'Start'}
          <ChevronRight className="size-4" aria-hidden="true" />
        </span>
      </div>
    </Link>
  )
}

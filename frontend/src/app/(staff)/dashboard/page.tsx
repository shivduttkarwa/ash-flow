'use client'

import * as React from 'react'
import Link from 'next/link'
import { ClipboardList, Inbox } from 'lucide-react'

import { PageHeader } from '@/components/common/page-header'
import { CardsSkeleton, EmptyState, ErrorState } from '@/components/common/states'
import { SubmissionStatusBadge } from '@/components/common/status-badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useSession } from '@/features/auth/session'
import {
  AssignmentTrendChart,
  CompletionBar,
  StatTile,
  SubmissionTrendChart,
} from '@/features/reports/components'
import { useDashboard } from '@/features/reports/hooks'
import { formatDateTime, formatRelative } from '@/lib/format'

const RANGE_OPTIONS = [
  { value: '7', label: 'Last 7 days' },
  { value: '30', label: 'Last 30 days' },
  { value: '90', label: 'Last 90 days' },
]

export default function DashboardPage() {
  const [days, setDays] = React.useState('30')
  const { session } = useSession()
  const { data, isLoading, isError, error, refetch } = useDashboard(Number(days))

  const firstName = session?.user.first_name || 'there'

  return (
    <>
      <PageHeader
        title={`Good ${greeting()}, ${firstName}`}
        description="What needs attention across your clinic today."
        actions={
          <Select value={days} onValueChange={setDays}>
            <SelectTrigger className="w-40" aria-label="Reporting period">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {RANGE_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        }
      />

      {isLoading ? (
        <CardsSkeleton />
      ) : isError ? (
        <Card>
          <ErrorState
            title="Unable to load the dashboard"
            error={error}
            onRetry={() => void refetch()}
          />
        </Card>
      ) : data ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatTile
              label="Active patients"
              value={data.patients.active}
              hint={`${data.patients.total} on record`}
              href="/patients"
            />
            <StatTile
              label="Pending forms"
              value={data.assignments.pending}
              hint="Waiting on patients"
              href="/assignments?open_only=true"
            />
            <StatTile
              label="Overdue"
              value={data.assignments.overdue}
              hint="Past their due date"
              tone={data.assignments.overdue > 0 ? 'danger' : 'default'}
              href="/assignments?overdue=true"
            />
            <StatTile
              label="Awaiting review"
              value={data.submissions.awaiting_review}
              hint={`${data.submissions.today} submitted today`}
              tone={data.submissions.awaiting_review > 0 ? 'warning' : 'success'}
              href="/submissions?awaiting_review=true"
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Submissions received</CardTitle>
              </CardHeader>
              <CardContent>
                <SubmissionTrendChart data={data.series.submissions} />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Assigned vs completed</CardTitle>
              </CardHeader>
              <CardContent>
                <AssignmentTrendChart data={data.series.assignments} />
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-5">
            <Card className="lg:col-span-3">
              <CardHeader className="flex-row items-center justify-between">
                <CardTitle>Recent submissions</CardTitle>
                <Button asChild variant="ghost" size="sm">
                  <Link href="/submissions">View inbox</Link>
                </Button>
              </CardHeader>
              <CardContent className="px-0 pb-0">
                {data.recent_submissions.length === 0 ? (
                  <EmptyState
                    icon={Inbox}
                    title="No submissions yet"
                    description="Once patients start completing forms, they will appear here."
                  />
                ) : (
                  <ul className="divide-y divide-border">
                    {data.recent_submissions.map((submission) => (
                      <li key={submission.id}>
                        <Link
                          href={`/submissions/${submission.id}`}
                          className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-muted/50"
                        >
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium">
                              {submission.patient_name}
                            </p>
                            <p className="truncate text-xs text-muted-foreground">
                              {submission.form_name} · v{submission.form_version_number} ·{' '}
                              {formatRelative(submission.submitted_at)}
                            </p>
                          </div>
                          <SubmissionStatusBadge status={submission.status} />
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>

            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Completion by form</CardTitle>
              </CardHeader>
              <CardContent className="px-0 pb-0">
                {data.by_form.length === 0 ? (
                  <EmptyState
                    icon={ClipboardList}
                    title="Nothing assigned yet"
                    description="Assign a published form to start tracking completion."
                    action={
                      <Button asChild size="sm" variant="outline">
                        <Link href="/forms">Go to forms</Link>
                      </Button>
                    }
                  />
                ) : (
                  <ul className="divide-y divide-border">
                    {data.by_form.map((row) => (
                      <li
                        key={row.form_name}
                        className="flex items-center justify-between gap-3 px-5 py-3"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium">{row.form_name}</p>
                          <p className="text-xs text-muted-foreground tabular">
                            {row.completed} of {row.assigned} completed
                            {row.overdue > 0 ? ` · ${row.overdue} overdue` : ''}
                          </p>
                        </div>
                        <CompletionBar value={row.completion_rate} />
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>

          <p className="text-xs text-muted-foreground">
            Figures cover {formatDateTime(data.range.start)} to {formatDateTime(data.range.end)}.
          </p>
        </>
      ) : null}
    </>
  )
}

function greeting(): string {
  const hour = new Date().getHours()
  if (hour < 12) return 'morning'
  if (hour < 18) return 'afternoon'
  return 'evening'
}

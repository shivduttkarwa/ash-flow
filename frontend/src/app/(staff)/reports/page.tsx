'use client'

import * as React from 'react'
import { Download, TrendingUp } from 'lucide-react'

import { PageHeader } from '@/components/common/page-header'
import { CardsSkeleton, EmptyState, ErrorState, TableSkeleton } from '@/components/common/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  AssignmentTrendChart,
  CompletionBar,
  StatTile,
  SubmissionTrendChart,
} from '@/features/reports/components'
import {
  useActivityReport,
  useDashboard,
  useSubmissionReport,
} from '@/features/reports/hooks'
import { API_BASE_URL } from '@/lib/api/client'
import { formatDate } from '@/lib/format'

const RANGE_OPTIONS = [
  { value: '7', label: 'Last 7 days' },
  { value: '30', label: 'Last 30 days' },
  { value: '90', label: 'Last 90 days' },
  { value: '365', label: 'Last 12 months' },
]

export default function ReportsPage() {
  const [days, setDays] = React.useState('30')

  const dashboard = useDashboard(Number(days))
  const submissions = useSubmissionReport(Number(days))
  const activity = useActivityReport()

  return (
    <>
      <PageHeader
        title="Reports"
        description="How much is going out, how much is coming back, and who is falling behind."
        actions={
          <Select value={days} onValueChange={setDays}>
            <SelectTrigger className="w-44" aria-label="Reporting period">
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

      {dashboard.isLoading ? (
        <CardsSkeleton />
      ) : dashboard.isError ? (
        <Card>
          <ErrorState error={dashboard.error} onRetry={() => void dashboard.refetch()} />
        </Card>
      ) : dashboard.data ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatTile label="Total patients" value={dashboard.data.patients.total} />
          <StatTile
            label="Forms completed"
            value={dashboard.data.assignments.completed}
            hint={`of ${dashboard.data.assignments.total} assigned`}
          />
          <StatTile
            label="Completion rate"
            value={`${dashboard.data.completion_rate}%`}
            tone={dashboard.data.completion_rate >= 75 ? 'success' : 'warning'}
          />
          <StatTile
            label="Average review time"
            value={
              submissions.data?.average_review_hours !== null &&
              submissions.data?.average_review_hours !== undefined
                ? `${submissions.data.average_review_hours}h`
                : '—'
            }
            hint="Submission to reviewed"
          />
        </div>
      ) : null}

      <Tabs defaultValue="trends">
        <TabsList>
          <TabsTrigger value="trends">Trends</TabsTrigger>
          <TabsTrigger value="forms">By form</TabsTrigger>
          <TabsTrigger value="patients">By patient</TabsTrigger>
        </TabsList>

        <TabsContent value="trends">
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Submissions received</CardTitle>
              </CardHeader>
              <CardContent>
                {dashboard.data ? (
                  <SubmissionTrendChart data={dashboard.data.series.submissions} />
                ) : null}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Assigned vs completed</CardTitle>
              </CardHeader>
              <CardContent>
                {dashboard.data ? (
                  <AssignmentTrendChart data={dashboard.data.series.assignments} />
                ) : null}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="forms">
          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle>Form performance</CardTitle>
              <Button asChild variant="outline" size="sm">
                <a
                  href={`${API_BASE_URL}/api/v1/reports/submissions/?days=${days}&format=csv`}
                  download
                >
                  <Download />
                  Export CSV
                </a>
              </Button>
            </CardHeader>
            <CardContent className="px-0 pb-0">
              {dashboard.isLoading ? (
                <TableSkeleton columns={4} />
              ) : (dashboard.data?.by_form.length ?? 0) === 0 ? (
                <EmptyState
                  icon={TrendingUp}
                  title="No form activity yet"
                  description="Assign a form to start seeing completion figures."
                />
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Form</TableHead>
                      <TableHead className="text-right">Assigned</TableHead>
                      <TableHead className="text-right">Completed</TableHead>
                      <TableHead className="text-right">Overdue</TableHead>
                      <TableHead>Completion</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {dashboard.data?.by_form.map((row) => (
                      <TableRow key={row.form_name}>
                        <TableCell className="font-medium">{row.form_name}</TableCell>
                        <TableCell className="text-right tabular">{row.assigned}</TableCell>
                        <TableCell className="text-right tabular">{row.completed}</TableCell>
                        <TableCell className="text-right tabular">{row.overdue}</TableCell>
                        <TableCell>
                          <CompletionBar value={row.completion_rate} />
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="patients">
          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle>Patient activity</CardTitle>
              <Button asChild variant="outline" size="sm">
                <a href={`${API_BASE_URL}/api/v1/reports/activity/?format=csv`} download>
                  <Download />
                  Export CSV
                </a>
              </Button>
            </CardHeader>
            <CardContent className="px-0 pb-0">
              {activity.isLoading ? (
                <TableSkeleton columns={6} />
              ) : activity.isError ? (
                <ErrorState error={activity.error} onRetry={() => void activity.refetch()} />
              ) : (activity.data?.results.length ?? 0) === 0 ? (
                <EmptyState title="No patients yet" />
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Patient</TableHead>
                      <TableHead className="text-right">Assigned</TableHead>
                      <TableHead className="text-right">Completed</TableHead>
                      <TableHead className="text-right">Overdue</TableHead>
                      <TableHead className="text-right">Submissions</TableHead>
                      <TableHead>Completion</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {activity.data?.results.map((row) => (
                      <TableRow key={row.patient_id}>
                        <TableCell>
                          <span className="font-medium">{row.name}</span>
                          <span className="block text-xs text-muted-foreground tabular">
                            {row.patient_number}
                          </span>
                        </TableCell>
                        <TableCell className="text-right tabular">{row.assigned}</TableCell>
                        <TableCell className="text-right tabular">{row.completed}</TableCell>
                        <TableCell className="text-right tabular">{row.overdue}</TableCell>
                        <TableCell className="text-right tabular">{row.submissions}</TableCell>
                        <TableCell>
                          <CompletionBar value={row.completion_rate} />
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      {dashboard.data ? (
        <p className="text-xs text-muted-foreground">
          Covering {formatDate(dashboard.data.range.start)} to {formatDate(dashboard.data.range.end)}.
        </p>
      ) : null}
    </>
  )
}

'use client'

import * as React from 'react'
import { Suspense } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { Bell, ClipboardList, MoreHorizontal, Plus, XCircle } from 'lucide-react'

import { ConfirmDialog } from '@/components/common/confirm-dialog'
import {
  ActiveFilterChip,
  FilterBar,
  Pagination,
  SearchInput,
} from '@/components/common/data-controls'
import { PageHeader } from '@/components/common/page-header'
import { EmptyState, ErrorState, TableSkeleton, errorMessage } from '@/components/common/states'
import {
  ASSIGNMENT_STATUS_OPTIONS,
  AssignmentStatusBadge,
  PriorityBadge,
} from '@/components/common/status-badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { toast } from '@/components/ui/toaster'
import { AssignFormDialog } from '@/features/assignments/assign-dialog'
import {
  DEFAULT_ASSIGNMENT_FILTERS,
  type AssignmentFilters,
  useAssignments,
  useCancelAssignment,
  useRemindAssignment,
} from '@/features/assignments/hooks'
import { useSession } from '@/features/auth/session'
import { formatDate, formatDueDate, formatOverdue } from '@/lib/format'
import { cn } from '@/lib/utils'

/**
 * `useSearchParams` forces client-side rendering, so the page body is wrapped in a
 * Suspense boundary. Without it Next cannot prerender the surrounding shell.
 */
export default function Page() {
  return (
    <Suspense fallback={<TableSkeleton columns={6} />}>
      <AssignmentsView />
    </Suspense>
  )
}

function AssignmentsView() {
  const searchParams = useSearchParams()
  const { can } = useSession()

  const [filters, setFilters] = React.useState<AssignmentFilters>(() => ({
    ...DEFAULT_ASSIGNMENT_FILTERS,
    overdue: searchParams.get('overdue') === 'true',
    openOnly: searchParams.get('open_only') === 'true',
    patient: searchParams.get('patient') ?? undefined,
  }))
  const [assignOpen, setAssignOpen] = React.useState(false)
  const [cancelTarget, setCancelTarget] = React.useState<{ id: string; label: string } | null>(null)

  const { data, isLoading, isError, error, refetch, isFetching } = useAssignments(filters)
  const cancelAssignment = useCancelAssignment()
  const remind = useRemindAssignment()

  const rows = data?.results ?? []
  const activeFilterCount =
    filters.status.length + (filters.overdue ? 1 : 0) + (filters.openOnly ? 1 : 0)

  const toggleStatus = (value: string) =>
    setFilters((prev) => ({
      ...prev,
      page: 1,
      status: prev.status.includes(value)
        ? prev.status.filter((entry) => entry !== value)
        : [...prev.status, value],
    }))

  return (
    <>
      <PageHeader
        title="Assignments"
        description="Every form handed to a patient, and where it has got to."
        actions={
          can('manage_assignments') ? (
            <Button onClick={() => setAssignOpen(true)}>
              <Plus />
              Assign form
            </Button>
          ) : null
        }
      />

      <Card>
        <FilterBar>
          <SearchInput
            value={filters.search}
            onChange={(search) => setFilters((prev) => ({ ...prev, search, page: 1 }))}
            placeholder="Search patient or form"
            label="Search assignments"
            className="w-full sm:w-72"
          />

          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" className="w-full justify-start sm:w-44">
                Status
                {filters.status.length > 0 ? (
                  <span className="ml-auto rounded bg-primary-muted px-1.5 text-xs text-primary tabular">
                    {filters.status.length}
                  </span>
                ) : null}
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent className="w-56">
              <DropdownMenuLabel>Filter by status</DropdownMenuLabel>
              <DropdownMenuSeparator />
              {ASSIGNMENT_STATUS_OPTIONS.map((option) => (
                <DropdownMenuCheckboxItem
                  key={option.value}
                  checked={filters.status.includes(option.value)}
                  onCheckedChange={() => toggleStatus(option.value)}
                  onSelect={(event) => event.preventDefault()}
                >
                  {option.label}
                </DropdownMenuCheckboxItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>

          <label className="flex items-center gap-2 text-sm">
            <Checkbox
              checked={filters.overdue}
              onCheckedChange={(next) =>
                setFilters((prev) => ({ ...prev, overdue: next === true, page: 1 }))
              }
            />
            Overdue only
          </label>

          <label className="flex items-center gap-2 text-sm">
            <Checkbox
              checked={filters.openOnly}
              onCheckedChange={(next) =>
                setFilters((prev) => ({ ...prev, openOnly: next === true, page: 1 }))
              }
            />
            Still open
          </label>

          {activeFilterCount > 0 ? (
            <ActiveFilterChip
              label={`Clear ${activeFilterCount} filter${activeFilterCount === 1 ? '' : 's'}`}
              onClear={() => setFilters({ ...DEFAULT_ASSIGNMENT_FILTERS, search: filters.search })}
            />
          ) : null}

          {isFetching && !isLoading ? (
            <span className="text-xs text-muted-foreground sm:ml-auto">Updating…</span>
          ) : null}
        </FilterBar>

        {isLoading ? (
          <TableSkeleton columns={6} />
        ) : isError ? (
          <ErrorState
            title="Unable to load assignments"
            error={error}
            onRetry={() => void refetch()}
          />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={ClipboardList}
            title="No assignments match"
            description={
              activeFilterCount > 0 || filters.search
                ? 'Try clearing the filters or searching for something else.'
                : 'Assign a published form to a patient to get started.'
            }
            action={
              can('manage_assignments') ? (
                <Button size="sm" onClick={() => setAssignOpen(true)}>
                  <Plus />
                  Assign form
                </Button>
              ) : null
            }
          />
        ) : (
          <>
            <div className="hidden md:block">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Patient</TableHead>
                    <TableHead>Form</TableHead>
                    <TableHead>Assigned</TableHead>
                    <TableHead>Due</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="w-10" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((assignment) => (
                    <TableRow key={assignment.id}>
                      <TableCell>
                        <Link
                          href={`/patients/${assignment.patient}`}
                          className="rounded font-medium hover:text-primary hover:underline"
                        >
                          {assignment.patient_name}
                        </Link>
                        <p className="text-xs text-muted-foreground tabular">
                          {assignment.patient_number}
                        </p>
                      </TableCell>
                      <TableCell className="text-sm">
                        {assignment.form_name}
                        <p className="text-xs text-muted-foreground tabular">
                          v{assignment.form_version_number}
                          {assignment.schedule_name ? ` · ${assignment.schedule_name}` : ''}
                        </p>
                      </TableCell>
                      <TableCell className="text-sm text-muted-foreground">
                        {formatDate(assignment.assigned_at)}
                      </TableCell>
                      <TableCell className="text-sm">
                        <span className={cn(assignment.is_overdue && 'text-destructive')}>
                          {assignment.due_at ? formatDueDate(assignment.due_at) : '—'}
                        </span>
                        {assignment.is_overdue ? (
                          <p className="text-xs text-destructive">
                            {formatOverdue(assignment.due_at)}
                          </p>
                        ) : null}
                      </TableCell>
                      <TableCell>
                        <div className="flex flex-wrap items-center gap-1">
                          <AssignmentStatusBadge status={assignment.status} />
                          <PriorityBadge priority={assignment.priority} />
                        </div>
                      </TableCell>
                      <TableCell>
                        <RowActions
                          assignment={assignment}
                          canManage={can('manage_assignments')}
                          onRemind={async () => {
                            try {
                              await remind.mutateAsync(assignment.id)
                              toast.success('Reminder sent')
                            } catch (remindError) {
                              toast.error(errorMessage(remindError))
                            }
                          }}
                          onCancel={() =>
                            setCancelTarget({
                              id: assignment.id,
                              label: `${assignment.form_name} for ${assignment.patient_name}`,
                            })
                          }
                        />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>

            <ul className="divide-y divide-border md:hidden">
              {rows.map((assignment) => (
                <li key={assignment.id} className="px-4 py-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate font-medium">{assignment.patient_name}</p>
                      <p className="truncate text-xs text-muted-foreground">
                        {assignment.form_name} · v{assignment.form_version_number}
                      </p>
                    </div>
                    <AssignmentStatusBadge status={assignment.status} />
                  </div>
                  <p
                    className={cn(
                      'mt-2 text-xs',
                      assignment.is_overdue ? 'text-destructive' : 'text-muted-foreground',
                    )}
                  >
                    Due {assignment.due_at ? formatDueDate(assignment.due_at) : '—'}
                  </p>
                </li>
              ))}
            </ul>

            {data ? (
              <Pagination
                pagination={data.pagination}
                onPageChange={(page) => setFilters((prev) => ({ ...prev, page }))}
              />
            ) : null}
          </>
        )}
      </Card>

      <AssignFormDialog open={assignOpen} onOpenChange={setAssignOpen} />

      <ConfirmDialog
        open={Boolean(cancelTarget)}
        onOpenChange={(open) => !open && setCancelTarget(null)}
        title="Cancel this assignment?"
        description={cancelTarget?.label}
        confirmLabel="Cancel assignment"
        cancelLabel="Keep it"
        destructive
        reasonLabel="Reason (optional)"
        reasonPlaceholder="For example: sent in error."
        loading={cancelAssignment.isPending}
        onConfirm={async (reason) => {
          if (!cancelTarget) return
          try {
            await cancelAssignment.mutateAsync({ id: cancelTarget.id, reason })
            toast.success('Assignment cancelled')
            setCancelTarget(null)
          } catch (cancelError) {
            toast.error(errorMessage(cancelError))
          }
        }}
      />
    </>
  )
}

function RowActions({
  assignment,
  canManage,
  onRemind,
  onCancel,
}: {
  assignment: { id: string; status: string; form_name: string; current_submission_id?: string | null }
  canManage: boolean
  onRemind: () => void
  onCancel: () => void
}) {
  const isOpen = ['PENDING', 'IN_PROGRESS', 'OVERDUE', 'REOPENED'].includes(assignment.status)

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label="Assignment actions">
          <MoreHorizontal />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {canManage && isOpen ? (
          <>
            <DropdownMenuItem onSelect={onRemind}>
              <Bell />
              Send reminder
            </DropdownMenuItem>
            <DropdownMenuItem destructive onSelect={onCancel}>
              <XCircle />
              Cancel assignment
            </DropdownMenuItem>
          </>
        ) : (
          <DropdownMenuItem disabled>No actions available</DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

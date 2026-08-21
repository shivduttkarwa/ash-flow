'use client'

import * as React from 'react'
import Link from 'next/link'
import { Plus, Users } from 'lucide-react'

import { FilterBar, Pagination, SearchInput } from '@/components/common/data-controls'
import { PageHeader } from '@/components/common/page-header'
import { EmptyState, ErrorState, TableSkeleton } from '@/components/common/states'
import { PatientStatusBadge } from '@/components/common/status-badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useSession } from '@/features/auth/session'
import {
  DEFAULT_PATIENT_FILTERS,
  type PatientFilters,
  usePatients,
} from '@/features/patients/hooks'
import { PatientFormDialog } from '@/features/patients/patient-form-dialog'
import { formatDate, formatDueDate, formatRelative } from '@/lib/format'

const STATUS_OPTIONS = [
  { value: 'all', label: 'All statuses' },
  { value: 'ACTIVE', label: 'Active' },
  { value: 'INACTIVE', label: 'Inactive' },
  { value: 'ARCHIVED', label: 'Archived' },
]

const SORT_OPTIONS = [
  { value: 'last_name', label: 'Name (A–Z)' },
  { value: '-last_name', label: 'Name (Z–A)' },
  { value: '-created_at', label: 'Newest first' },
  { value: 'patient_number', label: 'Patient number' },
]

export default function PatientsPage() {
  const { can } = useSession()
  const [filters, setFilters] = React.useState<PatientFilters>(DEFAULT_PATIENT_FILTERS)
  const [dialogOpen, setDialogOpen] = React.useState(false)

  const { data, isLoading, isError, error, refetch, isFetching } = usePatients(filters)

  const update = (patch: Partial<PatientFilters>) =>
    setFilters((prev) => ({ ...prev, ...patch, page: patch.page ?? 1 }))

  const rows = data?.results ?? []
  const hasFilters = Boolean(filters.search || filters.status || filters.includeArchived)

  return (
    <>
      <PageHeader
        title="Patients"
        description="Everyone your clinic collects forms from."
        actions={
          can('manage_patients') ? (
            <Button onClick={() => setDialogOpen(true)}>
              <Plus />
              Add patient
            </Button>
          ) : null
        }
      />

      <Card>
        <FilterBar>
          <SearchInput
            value={filters.search}
            onChange={(search) => update({ search })}
            placeholder="Search name, number, phone or email"
            label="Search patients"
            className="w-full sm:w-80"
          />
          <Select
            value={filters.status || 'all'}
            onValueChange={(value) =>
              update({
                status: value === 'all' ? '' : value,
                includeArchived: value === 'ARCHIVED',
              })
            }
          >
            <SelectTrigger className="w-full sm:w-40" aria-label="Filter by status">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {STATUS_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select value={filters.ordering} onValueChange={(ordering) => update({ ordering })}>
            <SelectTrigger className="w-full sm:w-44" aria-label="Sort patients">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {SORT_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {isFetching && !isLoading ? (
            <span className="text-xs text-muted-foreground sm:ml-auto">Updating…</span>
          ) : null}
        </FilterBar>

        {isLoading ? (
          <TableSkeleton columns={6} />
        ) : isError ? (
          <ErrorState
            title="Unable to load patients"
            error={error}
            onRetry={() => void refetch()}
          />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={Users}
            title={hasFilters ? 'No patients match those filters' : 'No patients yet'}
            description={
              hasFilters
                ? 'Try a different search term or clear the filters.'
                : 'Add your first patient to start sending them forms.'
            }
            action={
              hasFilters ? (
                <Button variant="outline" size="sm" onClick={() => setFilters(DEFAULT_PATIENT_FILTERS)}>
                  Clear filters
                </Button>
              ) : can('manage_patients') ? (
                <Button size="sm" onClick={() => setDialogOpen(true)}>
                  <Plus />
                  Add patient
                </Button>
              ) : null
            }
          />
        ) : (
          <>
            {/* Desktop table */}
            <div className="hidden md:block">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Patient</TableHead>
                    <TableHead>Contact</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="text-right">Open forms</TableHead>
                    <TableHead>Next due</TableHead>
                    <TableHead>Last submission</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((patient) => (
                    <TableRow key={patient.id}>
                      <TableCell>
                        <Link
                          href={`/patients/${patient.id}`}
                          className="rounded font-medium text-foreground hover:text-primary hover:underline"
                        >
                          {patient.full_name}
                        </Link>
                        <p className="text-xs text-muted-foreground tabular">
                          {patient.patient_number}
                          {patient.date_of_birth ? ` · ${formatDate(patient.date_of_birth)}` : ''}
                        </p>
                      </TableCell>
                      <TableCell className="text-sm">
                        <p className="truncate">{patient.email || '—'}</p>
                        <p className="text-xs text-muted-foreground">{patient.phone || '—'}</p>
                      </TableCell>
                      <TableCell>
                        <div className="flex flex-wrap items-center gap-1">
                          <PatientStatusBadge status={patient.status} />
                          {!patient.has_portal_access && patient.status === 'ACTIVE' ? (
                            <span className="text-2xs text-muted-foreground">No portal link</span>
                          ) : null}
                        </div>
                      </TableCell>
                      <TableCell className="text-right tabular">
                        {patient.open_assignment_count}
                      </TableCell>
                      <TableCell className="text-sm">
                        {patient.next_due_at ? formatDueDate(patient.next_due_at) : '—'}
                      </TableCell>
                      <TableCell className="text-sm text-muted-foreground">
                        {patient.last_submission_at ? formatRelative(patient.last_submission_at) : '—'}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>

            {/* Mobile: cards rather than a squeezed table */}
            <ul className="divide-y divide-border md:hidden">
              {rows.map((patient) => (
                <li key={patient.id}>
                  <Link href={`/patients/${patient.id}`} className="block px-4 py-3 hover:bg-muted/50">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate font-medium">{patient.full_name}</p>
                        <p className="text-xs text-muted-foreground tabular">
                          {patient.patient_number}
                        </p>
                      </div>
                      <PatientStatusBadge status={patient.status} />
                    </div>
                    <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
                      <div>
                        <dt className="text-muted-foreground">Open forms</dt>
                        <dd className="tabular">{patient.open_assignment_count}</dd>
                      </div>
                      <div>
                        <dt className="text-muted-foreground">Next due</dt>
                        <dd>{patient.next_due_at ? formatDueDate(patient.next_due_at) : '—'}</dd>
                      </div>
                    </dl>
                  </Link>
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

      <PatientFormDialog open={dialogOpen} onOpenChange={setDialogOpen} />
    </>
  )
}

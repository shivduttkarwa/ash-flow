'use client'

import * as React from 'react'
import { Suspense } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { GitCompareArrows, Inbox } from 'lucide-react'

import {
  ActiveFilterChip,
  FilterBar,
  Pagination,
  SearchInput,
} from '@/components/common/data-controls'
import { PageHeader } from '@/components/common/page-header'
import { EmptyState, ErrorState, TableSkeleton } from '@/components/common/states'
import {
  SUBMISSION_STATUS_OPTIONS,
  SubmissionStatusBadge,
} from '@/components/common/status-badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { CompareDialog } from '@/features/submissions/compare-dialog'
import {
  DEFAULT_SUBMISSION_FILTERS,
  type SubmissionFilters,
  useSubmissions,
} from '@/features/submissions/hooks'
import { formatDateTime, formatRelative } from '@/lib/format'

/**
 * `useSearchParams` forces client-side rendering, so the page body is wrapped in a
 * Suspense boundary. Without it Next cannot prerender the surrounding shell.
 */
export default function Page() {
  return (
    <Suspense fallback={<TableSkeleton columns={6} />}>
      <SubmissionsView />
    </Suspense>
  )
}

function SubmissionsView() {
  const searchParams = useSearchParams()

  const [filters, setFilters] = React.useState<SubmissionFilters>(() => ({
    ...DEFAULT_SUBMISSION_FILTERS,
    awaitingReview: searchParams.get('awaiting_review') === 'true',
    patient: searchParams.get('patient') ?? undefined,
  }))
  const [selected, setSelected] = React.useState<string[]>([])
  const [compareOpen, setCompareOpen] = React.useState(false)

  const { data, isLoading, isError, error, refetch, isFetching } = useSubmissions(filters)
  const rows = data?.results ?? []

  const activeFilters = filters.status.length + (filters.awaitingReview ? 1 : 0)

  const toggleSelected = (id: string, checked: boolean) =>
    setSelected((prev) => (checked ? [...prev, id].slice(-5) : prev.filter((entry) => entry !== id)))

  return (
    <>
      <PageHeader
        title="Submission inbox"
        description="Completed forms waiting for a clinical read."
        actions={
          selected.length >= 2 ? (
            <Button onClick={() => setCompareOpen(true)}>
              <GitCompareArrows />
              Compare {selected.length}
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
            label="Search submissions"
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
              {SUBMISSION_STATUS_OPTIONS.map((option) => (
                <DropdownMenuCheckboxItem
                  key={option.value}
                  checked={filters.status.includes(option.value)}
                  onSelect={(event) => event.preventDefault()}
                  onCheckedChange={() =>
                    setFilters((prev) => ({
                      ...prev,
                      page: 1,
                      status: prev.status.includes(option.value)
                        ? prev.status.filter((entry) => entry !== option.value)
                        : [...prev.status, option.value],
                    }))
                  }
                >
                  {option.label}
                </DropdownMenuCheckboxItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>

          <label className="flex items-center gap-2 text-sm">
            <Checkbox
              checked={filters.awaitingReview}
              onCheckedChange={(next) =>
                setFilters((prev) => ({ ...prev, awaitingReview: next === true, page: 1 }))
              }
            />
            Awaiting review
          </label>

          <label className="flex items-center gap-2 text-sm">
            <Checkbox
              checked={filters.currentOnly}
              onCheckedChange={(next) =>
                setFilters((prev) => ({ ...prev, currentOnly: next === true, page: 1 }))
              }
            />
            Latest revision only
          </label>

          {activeFilters > 0 ? (
            <ActiveFilterChip
              label="Clear filters"
              onClear={() =>
                setFilters({ ...DEFAULT_SUBMISSION_FILTERS, search: filters.search })
              }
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
            title="Unable to load submissions"
            error={error}
            onRetry={() => void refetch()}
          />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={Inbox}
            title="No submissions yet"
            description={
              activeFilters > 0 || filters.search
                ? 'Nothing matches those filters right now.'
                : 'Once patients start completing forms, they will land here.'
            }
          />
        ) : (
          <>
            <div className="hidden md:block">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-10">
                      <span className="sr-only">Select</span>
                    </TableHead>
                    <TableHead>Patient</TableHead>
                    <TableHead>Form</TableHead>
                    <TableHead>Submitted</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Reviewer</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((submission) => (
                    <TableRow
                      key={submission.id}
                      data-state={selected.includes(submission.id) ? 'selected' : undefined}
                    >
                      <TableCell>
                        <Checkbox
                          checked={selected.includes(submission.id)}
                          onCheckedChange={(next) =>
                            toggleSelected(submission.id, next === true)
                          }
                          aria-label={`Select submission from ${submission.patient_name}`}
                        />
                      </TableCell>
                      <TableCell>
                        <Link
                          href={`/submissions/${submission.id}`}
                          className="rounded font-medium hover:text-primary hover:underline"
                        >
                          {submission.patient_name}
                        </Link>
                        <p className="text-xs text-muted-foreground tabular">
                          {submission.patient_number}
                        </p>
                      </TableCell>
                      <TableCell className="text-sm">
                        {submission.form_name}
                        <p className="text-xs text-muted-foreground tabular">
                          v{submission.form_version_number}
                          {submission.revision > 1 ? ` · revision ${submission.revision}` : ''}
                        </p>
                      </TableCell>
                      <TableCell className="text-sm">
                        {formatDateTime(submission.submitted_at)}
                        <p className="text-xs text-muted-foreground">
                          {formatRelative(submission.submitted_at)}
                        </p>
                      </TableCell>
                      <TableCell>
                        <SubmissionStatusBadge status={submission.status} />
                      </TableCell>
                      <TableCell className="text-sm text-muted-foreground">
                        {submission.reviewed_by_name ?? '—'}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>

            <ul className="divide-y divide-border md:hidden">
              {rows.map((submission) => (
                <li key={submission.id}>
                  <Link
                    href={`/submissions/${submission.id}`}
                    className="block px-4 py-3 hover:bg-muted/50"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate font-medium">{submission.patient_name}</p>
                        <p className="truncate text-xs text-muted-foreground">
                          {submission.form_name} · {formatRelative(submission.submitted_at)}
                        </p>
                      </div>
                      <SubmissionStatusBadge status={submission.status} />
                    </div>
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

      <CompareDialog open={compareOpen} onOpenChange={setCompareOpen} ids={selected} />
    </>
  )
}

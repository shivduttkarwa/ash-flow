'use client'

import * as React from 'react'
import { useQuery } from '@tanstack/react-query'
import { ScrollText } from 'lucide-react'

import { FilterBar, Pagination, SearchInput } from '@/components/common/data-controls'
import { PageHeader } from '@/components/common/page-header'
import { EmptyState, ErrorState, TableSkeleton } from '@/components/common/states'
import { Badge } from '@/components/ui/badge'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useOrganizationId } from '@/features/auth/session'
import { auditApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import { formatDateTime } from '@/lib/format'

interface Filters {
  search: string
  after: string
  before: string
  page: number
}

const ACTOR_VARIANT: Record<string, 'primary' | 'info' | 'muted'> = {
  USER: 'primary',
  PATIENT: 'info',
  SYSTEM: 'muted',
}

export default function AuditPage() {
  const organizationId = useOrganizationId()
  const [filters, setFilters] = React.useState<Filters>({
    search: '',
    after: '',
    before: '',
    page: 1,
  })

  const query = useQuery({
    queryKey: queryKeys.auditLogs(organizationId, filters),
    queryFn: () =>
      auditApi.list(
        {
          resource_id: filters.search || undefined,
          after: filters.after ? `${filters.after}T00:00:00Z` : undefined,
          before: filters.before ? `${filters.before}T23:59:59Z` : undefined,
          page: filters.page,
        },
        organizationId,
      ),
    enabled: Boolean(organizationId),
    placeholderData: (previous) => previous,
  })

  const rows = query.data?.results ?? []

  return (
    <>
      <PageHeader
        title="Audit log"
        description="Who did what, and when. Entries are append-only and never contain form answers."
      />

      <Card>
        <FilterBar>
          <SearchInput
            value={filters.search}
            onChange={(search) => setFilters((prev) => ({ ...prev, search, page: 1 }))}
            placeholder="Filter by resource id"
            label="Filter by resource id"
            className="w-full sm:w-72"
          />
          <div className="flex items-end gap-2">
            <div className="space-y-1">
              <Label htmlFor="audit-after" className="text-xs font-normal text-muted-foreground">
                From
              </Label>
              <Input
                id="audit-after"
                type="date"
                value={filters.after}
                onChange={(event) =>
                  setFilters((prev) => ({ ...prev, after: event.target.value, page: 1 }))
                }
                className="w-40"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="audit-before" className="text-xs font-normal text-muted-foreground">
                To
              </Label>
              <Input
                id="audit-before"
                type="date"
                value={filters.before}
                onChange={(event) =>
                  setFilters((prev) => ({ ...prev, before: event.target.value, page: 1 }))
                }
                className="w-40"
              />
            </div>
          </div>
        </FilterBar>

        {query.isLoading ? (
          <TableSkeleton columns={5} />
        ) : query.isError ? (
          <ErrorState
            title="Unable to load the audit log"
            error={query.error}
            onRetry={() => void query.refetch()}
          />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={ScrollText}
            title="No audit entries"
            description="Activity will be recorded here as staff and patients use the system."
          />
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>When</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead>Actor</TableHead>
                  <TableHead>Resource</TableHead>
                  <TableHead>Details</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((entry) => (
                  <TableRow key={entry.id}>
                    <TableCell className="whitespace-nowrap text-sm text-muted-foreground">
                      {formatDateTime(entry.created_at)}
                    </TableCell>
                    <TableCell className="text-sm font-medium">
                      {entry.action.replace(/_/g, ' ').toLowerCase()}
                    </TableCell>
                    <TableCell className="text-sm">
                      <Badge variant={ACTOR_VARIANT[entry.actor_type] ?? 'muted'}>
                        {entry.actor_type.toLowerCase()}
                      </Badge>
                      <span className="ml-2">{entry.actor_name}</span>
                    </TableCell>
                    <TableCell className="text-sm">
                      {entry.resource_type}
                      <span className="block truncate font-mono text-2xs text-muted-foreground">
                        {entry.resource_id}
                      </span>
                    </TableCell>
                    <TableCell className="max-w-xs">
                      <span className="line-clamp-2 font-mono text-2xs text-muted-foreground">
                        {Object.keys(entry.metadata).length > 0
                          ? JSON.stringify(entry.metadata)
                          : '—'}
                      </span>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>

            {query.data ? (
              <Pagination
                pagination={query.data.pagination}
                onPageChange={(page) => setFilters((prev) => ({ ...prev, page }))}
              />
            ) : null}
          </>
        )}
      </Card>
    </>
  )
}

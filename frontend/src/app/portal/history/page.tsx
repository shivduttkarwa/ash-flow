'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { ChevronRight, FileClock } from 'lucide-react'

import { EmptyState, ErrorState } from '@/components/common/states'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { PortalShell } from '@/features/portal/portal-shell'
import { portalApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import { formatDate } from '@/lib/format'

export default function PortalHistoryPage() {
  return (
    <PortalShell>
      <HistoryContent />
    </PortalShell>
  )
}

function HistoryContent() {
  const query = useQuery({
    queryKey: queryKeys.portalSubmissions,
    queryFn: () => portalApi.submissions(),
  })

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Your history</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Everything you have sent, newest first.
        </p>
      </div>

      {query.isLoading ? (
        <div className="space-y-3" aria-busy="true">
          <span className="sr-only">Loading</span>
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : query.isError ? (
        <div className="surface">
          <ErrorState
            title="We could not load your history"
            error={query.error}
            onRetry={() => void query.refetch()}
          />
        </div>
      ) : (query.data?.length ?? 0) === 0 ? (
        <div className="surface">
          <EmptyState
            icon={FileClock}
            title="Nothing here yet"
            description="Once you complete a form it will appear here so you can look back at what you sent."
          />
        </div>
      ) : (
        <ol className="surface divide-y divide-border">
          {query.data?.map((submission) => (
            <li key={submission.id}>
              <Link
                href={`/portal/history/${submission.id}`}
                className="flex items-center justify-between gap-3 px-4 py-3.5 hover:bg-muted/50"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium">{submission.form_name}</p>
                  <p className="text-sm text-muted-foreground">
                    {formatDate(submission.submitted_at)}
                    {submission.revision > 1 ? ` · updated version` : ''}
                  </p>
                </div>
                <span className="flex shrink-0 items-center gap-2">
                  {submission.status === 'REVIEWED' ? (
                    <Badge variant="success">Reviewed</Badge>
                  ) : submission.status === 'SUPERSEDED' ? (
                    <Badge variant="muted">Replaced</Badge>
                  ) : (
                    <Badge variant="muted">Received</Badge>
                  )}
                  <ChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
                </span>
              </Link>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

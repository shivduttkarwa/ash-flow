'use client'

import Link from 'next/link'
import { useParams } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'

import { ErrorState } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { PortalShell } from '@/features/portal/portal-shell'
import { AnswerView } from '@/features/submissions/answer-view'
import { portalApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import { formatDateTime } from '@/lib/format'

export default function PortalSubmissionPage() {
  return (
    <PortalShell>
      <SubmissionContent />
    </PortalShell>
  )
}

function SubmissionContent() {
  const params = useParams<{ submissionId: string }>()

  const query = useQuery({
    queryKey: queryKeys.portalSubmission(params.submissionId),
    queryFn: () => portalApi.submission(params.submissionId),
  })

  if (query.isLoading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <span className="sr-only">Loading</span>
        <Skeleton className="h-6 w-40" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }

  if (query.isError) {
    return (
      <div className="surface">
        <ErrorState
          title="We could not load this submission"
          error={query.error}
          onRetry={() => void query.refetch()}
        />
      </div>
    )
  }

  const submission = query.data
  if (!submission) return null

  return (
    <div className="space-y-4">
      <Button asChild variant="ghost" size="sm" className="-ml-2">
        <Link href="/portal/history">
          <ArrowLeft />
          Back to history
        </Link>
      </Button>

      <header>
        <h1 className="text-xl font-semibold tracking-tight">{submission.form_name}</h1>
        <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          <span>Sent {formatDateTime(submission.submitted_at)}</span>
          {submission.status === 'REVIEWED' ? <Badge variant="success">Reviewed</Badge> : null}
          {submission.revision > 1 ? (
            <Badge variant="muted">Updated version {submission.revision}</Badge>
          ) : null}
        </p>
      </header>

      {submission.status === 'REVIEWED' && submission.reviewed_at ? (
        <Alert variant="success">
          <AlertDescription>
            Your clinic reviewed this on {formatDateTime(submission.reviewed_at)}.
          </AlertDescription>
        </Alert>
      ) : null}

      {submission.reopen_reason ? (
        <Alert variant="warning">
          <AlertDescription>
            Your clinic asked you to check this: {submission.reopen_reason}
          </AlertDescription>
        </Alert>
      ) : null}

      <AnswerView
        schema={submission.form_schema}
        answers={submission.answers}
        attachments={submission.attachments}
      />
    </div>
  )
}

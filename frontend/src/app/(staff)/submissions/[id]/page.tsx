'use client'

import * as React from 'react'
import Link from 'next/link'
import { useParams } from 'next/navigation'
import { CheckCircle2, GitCompareArrows, RotateCcw, User } from 'lucide-react'

import { ConfirmDialog } from '@/components/common/confirm-dialog'
import { PageHeader } from '@/components/common/page-header'
import { DetailSkeleton, ErrorState, errorMessage } from '@/components/common/states'
import { SubmissionStatusBadge } from '@/components/common/status-badge'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Separator } from '@/components/ui/separator'
import { Textarea } from '@/components/ui/textarea'
import { toast } from '@/components/ui/toaster'
import { useSession } from '@/features/auth/session'
import { usePatientTimeline } from '@/features/patients/hooks'
import { AnswerView } from '@/features/submissions/answer-view'
import { CompareDialog } from '@/features/submissions/compare-dialog'
import {
  useReopenSubmission,
  useReviewSubmission,
  useSubmission,
} from '@/features/submissions/hooks'
import { formatDate, formatDateTime } from '@/lib/format'

export default function SubmissionDetailPage() {
  const params = useParams<{ id: string }>()
  const { can } = useSession()

  const submissionQuery = useSubmission(params.id)
  const review = useReviewSubmission()
  const reopen = useReopenSubmission()

  const [notes, setNotes] = React.useState('')
  const [reviewOpen, setReviewOpen] = React.useState(false)
  const [reopenOpen, setReopenOpen] = React.useState(false)
  const [compareOpen, setCompareOpen] = React.useState(false)

  const submission = submissionQuery.data
  const timeline = usePatientTimeline(submission?.patient ?? '')

  React.useEffect(() => {
    if (submission?.review_notes) setNotes(submission.review_notes)
  }, [submission?.review_notes])

  if (submissionQuery.isLoading) return <DetailSkeleton />

  if (submissionQuery.isError) {
    return (
      <Card>
        <ErrorState
          title="Unable to load this submission"
          error={submissionQuery.error}
          onRetry={() => void submissionQuery.refetch()}
        />
      </Card>
    )
  }

  if (!submission) return null

  const canReview = can('review_submissions')
  const isReviewed = submission.status === 'REVIEWED'
  const priorSubmissions = (timeline.data?.submissions ?? []).filter(
    (entry) => entry.id !== submission.id,
  )

  return (
    <>
      <PageHeader
        breadcrumbs={[
          { label: 'Submissions', href: '/submissions' },
          { label: submission.patient_name },
        ]}
        title={submission.form_name}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <SubmissionStatusBadge status={submission.status} />
            <Badge variant="outline">v{submission.form_version_number}</Badge>
            {submission.revision > 1 ? (
              <Badge variant="warning">Revision {submission.revision}</Badge>
            ) : null}
            <span>Submitted {formatDateTime(submission.submitted_at)}</span>
          </span>
        }
        actions={
          <>
            {priorSubmissions.length > 0 ? (
              <Button variant="outline" onClick={() => setCompareOpen(true)}>
                <GitCompareArrows />
                Compare with previous
              </Button>
            ) : null}
            {canReview && !isReviewed ? (
              <Button onClick={() => setReviewOpen(true)}>
                <CheckCircle2 />
                Mark reviewed
              </Button>
            ) : null}
            {canReview && submission.is_current ? (
              <Button variant="outline" onClick={() => setReopenOpen(true)}>
                <RotateCcw />
                Reopen
              </Button>
            ) : null}
          </>
        }
      />

      {!submission.is_current ? (
        <Alert variant="warning">
          <AlertDescription>
            This is an earlier revision. A newer submission exists for the same assignment.
          </AlertDescription>
        </Alert>
      ) : null}

      {submission.reopened_at ? (
        <Alert variant="info">
          <AlertDescription>
            Reopened {formatDateTime(submission.reopened_at)}
            {submission.reopen_reason ? `: “${submission.reopen_reason}”` : '.'}
          </AlertDescription>
        </Alert>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-4">
          <AnswerView
            schema={submission.form_schema}
            answers={submission.answers}
            attachments={submission.attachments}
          />
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <User className="size-4 text-muted-foreground" />
                Patient
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <Link
                href={`/patients/${submission.patient}`}
                className="block rounded font-medium hover:text-primary hover:underline"
              >
                {submission.patient_name}
              </Link>
              <p className="text-xs text-muted-foreground tabular">{submission.patient_number}</p>
              <Separator />
              <Row label="Submitted by" value={submission.submitted_by} />
              <Row label="Answers" value={String(submission.answered_field_count)} />
              {submission.reviewed_at ? (
                <>
                  <Row label="Reviewed" value={formatDateTime(submission.reviewed_at)} />
                  <Row label="Reviewer" value={submission.reviewed_by_name ?? '—'} />
                </>
              ) : null}
            </CardContent>
          </Card>

          {canReview ? (
            <Card>
              <CardHeader>
                <CardTitle>Review notes</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <Label htmlFor="review-notes" className="sr-only">
                  Review notes
                </Label>
                <Textarea
                  id="review-notes"
                  rows={5}
                  value={notes}
                  disabled={isReviewed}
                  onChange={(event) => setNotes(event.target.value)}
                  placeholder="What did you conclude? Anything to follow up?"
                />
                {isReviewed ? (
                  <p className="text-xs text-muted-foreground">
                    Notes are locked once a submission has been reviewed. Reopen it to add more.
                  </p>
                ) : (
                  <Button className="w-full" onClick={() => setReviewOpen(true)}>
                    <CheckCircle2 />
                    Mark reviewed
                  </Button>
                )}
              </CardContent>
            </Card>
          ) : null}

          {priorSubmissions.length > 0 ? (
            <Card>
              <CardHeader>
                <CardTitle>Earlier submissions</CardTitle>
              </CardHeader>
              <CardContent className="px-0 pb-0">
                <ul className="divide-y divide-border">
                  {priorSubmissions.slice(0, 6).map((entry) => (
                    <li key={entry.id}>
                      <Link
                        href={`/submissions/${entry.id}`}
                        className="flex items-center justify-between gap-2 px-5 py-2.5 text-sm hover:bg-muted/50"
                      >
                        <span>{formatDate(entry.submitted_at)}</span>
                        <SubmissionStatusBadge status={entry.status} />
                      </Link>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          ) : null}
        </div>
      </div>

      <ConfirmDialog
        open={reviewOpen}
        onOpenChange={setReviewOpen}
        title="Mark this submission as reviewed?"
        description="The patient is told their form has been reviewed, and the assignment is closed."
        confirmLabel="Mark reviewed"
        loading={review.isPending}
        onConfirm={async () => {
          try {
            await review.mutateAsync({ id: submission.id, notes })
            toast.success('Submission reviewed')
            setReviewOpen(false)
          } catch (error) {
            toast.error(errorMessage(error))
          }
        }}
      />

      <ConfirmDialog
        open={reopenOpen}
        onOpenChange={setReopenOpen}
        title="Send this back to the patient?"
        description="Their answers are kept and pre-filled, and this submission stays on record. When they resubmit it becomes a new revision."
        confirmLabel="Reopen form"
        reasonLabel="What should they check?"
        reasonRequired
        reasonPlaceholder="For example: please confirm the blood pressure reading."
        loading={reopen.isPending}
        onConfirm={async (reason) => {
          try {
            await reopen.mutateAsync({ id: submission.id, reason })
            toast.success('Sent back to the patient')
            setReopenOpen(false)
          } catch (error) {
            toast.error(errorMessage(error))
          }
        }}
      />

      <CompareDialog
        open={compareOpen}
        onOpenChange={setCompareOpen}
        ids={[submission.id, ...priorSubmissions.slice(0, 4).map((entry) => entry.id)]}
      />
    </>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className="text-right text-sm">{value}</span>
    </div>
  )
}

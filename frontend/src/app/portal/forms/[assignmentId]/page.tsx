'use client'

import * as React from 'react'
import Link from 'next/link'
import { useParams, useRouter } from 'next/navigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  CloudOff,
  Loader2,
  Save,
} from 'lucide-react'

import { ErrorState, errorMessage } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { toast } from '@/components/ui/toaster'
import { FormRenderer } from '@/features/forms/engine/form-renderer'
import type { FileUploader, UploadedFile } from '@/features/forms/engine/field-controls'
import { defaultAnswers } from '@/features/forms/engine/validation'
import { PortalShell } from '@/features/portal/portal-shell'
import { ApiError, uploadToStorage } from '@/lib/api/client'
import { portalApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import { formatDueDate, formatOverdue } from '@/lib/format'
import { cn, debounce } from '@/lib/utils'
import type { AnswerMap } from '@/types/api'

type SaveState = 'idle' | 'saving' | 'saved' | 'error'

const AUTOSAVE_DELAY_MS = 800

export default function PortalFormPage() {
  return (
    <PortalShell>
      <FormContent />
    </PortalShell>
  )
}

function FormContent() {
  const params = useParams<{ assignmentId: string }>()
  const router = useRouter()
  const queryClient = useQueryClient()

  const query = useQuery({
    queryKey: queryKeys.portalAssignment(params.assignmentId),
    queryFn: () => portalApi.assignment(params.assignmentId),
  })

  const [answers, setAnswers] = React.useState<AnswerMap | null>(null)
  const [sectionIndex, setSectionIndex] = React.useState(0)
  const [saveState, setSaveState] = React.useState<SaveState>('idle')
  const [serverErrors, setServerErrors] = React.useState<Record<string, string>>({})
  const [submitted, setSubmitted] = React.useState(false)
  const [uploadedFiles, setUploadedFiles] = React.useState<Record<string, UploadedFile>>({})
  const dirtyRef = React.useRef(false)

  // Seed answers from the saved draft (or the form defaults) exactly once.
  React.useEffect(() => {
    if (!query.data || answers !== null) return
    const draft = query.data.draft
    setAnswers(draft?.answers ?? defaultAnswers(query.data.form.schema))
    setSectionIndex(draft?.current_section ?? 0)
  }, [query.data, answers])

  const saveDraft = useMutation({
    mutationFn: ({ payload, section }: { payload: AnswerMap; section: number }) =>
      portalApi.saveDraft(params.assignmentId, payload, section),
    onSuccess: () => {
      dirtyRef.current = false
      setSaveState('saved')
    },
    onError: () => setSaveState('error'),
  })

  const submit = useMutation({
    mutationFn: (payload: AnswerMap) => portalApi.submit(params.assignmentId, payload),
    onSuccess: () => {
      dirtyRef.current = false
      setSubmitted(true)
      void queryClient.invalidateQueries({ queryKey: queryKeys.portalDashboard })
      void queryClient.invalidateQueries({ queryKey: queryKeys.portalSubmissions })
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        setServerErrors(error.fieldErrors())
        toast.error(error.message)
        return
      }
      toast.error(errorMessage(error))
    },
  })

  const scheduleSave = React.useMemo(
    () =>
      debounce((payload: AnswerMap, section: number) => {
        setSaveState('saving')
        saveDraft.mutate({ payload, section })
      }, AUTOSAVE_DELAY_MS),
    [saveDraft],
  )

  React.useEffect(() => () => scheduleSave.cancel(), [scheduleSave])

  // Warn if the patient tries to leave with unsaved edits.
  React.useEffect(() => {
    const handler = (event: BeforeUnloadEvent) => {
      if (!dirtyRef.current) return
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [])

  const uploader = React.useMemo<FileUploader>(
    () => ({
      upload: async (file) => {
        const ticket = await portalApi.requestUpload({
          filename: file.name,
          content_type: file.type || 'application/octet-stream',
          size_bytes: file.size,
          assignment_id: params.assignmentId,
        })
        await uploadToStorage(
          ticket.upload.url,
          ticket.upload.method,
          ticket.upload.headers,
          file,
        )
        const confirmed = await portalApi.confirmUpload(ticket.document.id)
        const uploaded: UploadedFile = {
          id: confirmed.id,
          filename: confirmed.original_filename,
          size: confirmed.size_bytes,
        }
        setUploadedFiles((prev) => ({ ...prev, [uploaded.id]: uploaded }))
        return uploaded
      },
      describe: (ids) =>
        Object.fromEntries(ids.map((id) => [id, uploadedFiles[id]])) as Record<
          string,
          UploadedFile | undefined
        >,
    }),
    [params.assignmentId, uploadedFiles],
  )

  if (query.isLoading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <span className="sr-only">Loading the form</span>
        <Skeleton className="h-6 w-40" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }

  if (query.isError) {
    return (
      <div className="surface">
        <ErrorState
          title="We could not open this form"
          error={query.error}
          onRetry={() => void query.refetch()}
        />
      </div>
    )
  }

  const data = query.data
  if (!data || answers === null) return null

  if (submitted) {
    return <SubmittedPanel formName={data.form.name} onDone={() => router.push('/portal')} />
  }

  if (!data.can_submit) {
    return (
      <ClosedPanel
        formName={data.form.name}
        status={data.assignment.status}
        submissionId={data.last_submission?.id}
      />
    )
  }

  const handleChange = (next: AnswerMap) => {
    setAnswers(next)
    dirtyRef.current = true
    setSaveState('saving')
    scheduleSave(next, sectionIndex)
  }

  const handleSectionChange = (index: number) => {
    setSectionIndex(index)
    if (dirtyRef.current) scheduleSave.flush(answers, index)
  }

  const saveNow = () => {
    scheduleSave.cancel()
    setSaveState('saving')
    saveDraft.mutate({ payload: answers, section: sectionIndex })
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <Button asChild variant="ghost" size="sm" className="-ml-2">
          <Link href="/portal">
            <ArrowLeft />
            Back
          </Link>
        </Button>
        <SaveIndicator state={saveState} onRetry={saveNow} />
      </div>

      <header>
        <h1 className="text-xl font-semibold tracking-tight">{data.form.name}</h1>
        {data.form.description ? (
          <p className="mt-1 text-sm text-muted-foreground">{data.form.description}</p>
        ) : null}
        <p
          className={cn(
            'mt-2 text-sm',
            data.assignment.is_overdue ? 'text-destructive' : 'text-muted-foreground',
          )}
        >
          {data.assignment.is_overdue
            ? formatOverdue(data.assignment.due_at)
            : data.assignment.due_at
              ? `Due ${formatDueDate(data.assignment.due_at)}`
              : 'No due date'}
        </p>
      </header>

      {data.reopen_reason ? (
        <Alert variant="warning">
          <AlertTriangle />
          <AlertDescription>
            <p className="font-medium text-foreground">Your clinic has asked you to check this</p>
            <p className="mt-0.5">{data.reopen_reason}</p>
          </AlertDescription>
        </Alert>
      ) : null}

      {data.assignment.instructions ? (
        <Alert variant="info">
          <AlertDescription>{data.assignment.instructions}</AlertDescription>
        </Alert>
      ) : null}

      <FormRenderer
        schema={data.form.schema}
        answers={answers}
        onChange={handleChange}
        onSubmit={async (finalAnswers) => {
          scheduleSave.cancel()
          setServerErrors({})
          await submit.mutateAsync(finalAnswers)
        }}
        serverErrors={serverErrors}
        submitting={submit.isPending}
        submitLabel="Submit form"
        uploader={uploader}
        paginated
        sectionIndex={sectionIndex}
        onSectionChange={handleSectionChange}
        footerNote={
          <p className="text-xs leading-relaxed text-muted-foreground">
            Your answers are saved as you go, so you can close this and come back later. Nothing is
            sent to the clinic until you press submit.
          </p>
        }
      />
    </div>
  )
}

function SaveIndicator({ state, onRetry }: { state: SaveState; onRetry: () => void }) {
  if (state === 'idle') return null

  if (state === 'error') {
    return (
      <button
        type="button"
        onClick={onRetry}
        className="inline-flex items-center gap-1.5 rounded text-sm font-medium text-destructive"
      >
        <CloudOff className="size-4" aria-hidden="true" />
        Unable to save — retry
      </button>
    )
  }

  return (
    <span
      className="inline-flex items-center gap-1.5 text-sm text-muted-foreground"
      aria-live="polite"
    >
      {state === 'saving' ? (
        <>
          <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
          Saving…
        </>
      ) : (
        <>
          <Check className="size-3.5 text-success" aria-hidden="true" />
          Saved
        </>
      )}
    </span>
  )
}

function SubmittedPanel({ formName, onDone }: { formName: string; onDone: () => void }) {
  return (
    <div className="surface p-6 text-center sm:p-10">
      <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-success/10">
        <CheckCircle2 className="size-6 text-success" />
      </div>
      <h1 className="mt-4 text-xl font-semibold tracking-tight">Thank you</h1>
      <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-muted-foreground">
        Your “{formName}” has been sent to the clinic. If they need anything else they will be in
        touch, and you can always see what you sent in your history.
      </p>
      <div className="mt-6 flex flex-col gap-2 sm:flex-row sm:justify-center">
        <Button onClick={onDone}>Back to my forms</Button>
        <Button asChild variant="outline">
          <Link href="/portal/history">View my history</Link>
        </Button>
      </div>
    </div>
  )
}

function ClosedPanel({
  formName,
  status,
  submissionId,
}: {
  formName: string
  status: string
  submissionId?: string
}) {
  const message =
    status === 'EXPIRED'
      ? 'The time to complete this form has passed. Please contact your clinic if you still need to send it.'
      : status === 'CANCELLED'
        ? 'Your clinic cancelled this form, so there is nothing to do.'
        : 'You have already sent this form. Thank you.'

  return (
    <div className="surface p-6 text-center sm:p-10">
      <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-muted">
        <Save className="size-6 text-muted-foreground" />
      </div>
      <h1 className="mt-4 text-xl font-semibold tracking-tight">{formName}</h1>
      <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-muted-foreground">
        {message}
      </p>
      <div className="mt-6 flex flex-col gap-2 sm:flex-row sm:justify-center">
        <Button asChild>
          <Link href="/portal">Back to my forms</Link>
        </Button>
        {submissionId ? (
          <Button asChild variant="outline">
            <Link href={`/portal/history/${submissionId}`}>See what I sent</Link>
          </Button>
        ) : null}
      </div>
    </div>
  )
}

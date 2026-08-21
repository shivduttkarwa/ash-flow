'use client'

import * as React from 'react'
import Link from 'next/link'
import { useParams, useRouter } from 'next/navigation'
import {
  Archive,
  ArchiveRestore,
  CalendarDays,
  ClipboardList,
  FileCheck2,
  Pencil,
  Plus,
  StickyNote,
} from 'lucide-react'

import { ConfirmDialog } from '@/components/common/confirm-dialog'
import { PageHeader } from '@/components/common/page-header'
import {
  DetailSkeleton,
  EmptyState,
  ErrorState,
  errorMessage,
} from '@/components/common/states'
import {
  AssignmentStatusBadge,
  PatientStatusBadge,
  SubmissionStatusBadge,
} from '@/components/common/status-badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Separator } from '@/components/ui/separator'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import { toast } from '@/components/ui/toaster'
import { useSession } from '@/features/auth/session'
import { AssignFormDialog } from '@/features/assignments/assign-dialog'
import { PatientAccessPanel } from '@/features/patients/access-panel'
import {
  useAddPatientNote,
  useArchivePatient,
  usePatient,
  usePatientNotes,
  usePatientTimeline,
} from '@/features/patients/hooks'
import { PatientFormDialog } from '@/features/patients/patient-form-dialog'
import { formatDate, formatDateTime, formatDueDate } from '@/lib/format'

export default function PatientDetailPage() {
  const params = useParams<{ id: string }>()
  const router = useRouter()
  const { can } = useSession()

  const patientQuery = usePatient(params.id)
  const timeline = usePatientTimeline(params.id)
  const archive = useArchivePatient()

  const [editOpen, setEditOpen] = React.useState(false)
  const [assignOpen, setAssignOpen] = React.useState(false)
  const [archiveOpen, setArchiveOpen] = React.useState(false)

  if (patientQuery.isLoading) return <DetailSkeleton />

  if (patientQuery.isError) {
    return (
      <Card>
        <ErrorState
          title="Unable to load this patient"
          error={patientQuery.error}
          onRetry={() => void patientQuery.refetch()}
        />
      </Card>
    )
  }

  const patient = patientQuery.data
  if (!patient) return null

  const isArchived = patient.status === 'ARCHIVED'

  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: 'Patients', href: '/patients' }, { label: patient.full_name }]}
        title={patient.full_name}
        description={
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="tabular">{patient.patient_number}</span>
            <span aria-hidden="true">·</span>
            <PatientStatusBadge status={patient.status} />
            {patient.date_of_birth ? (
              <>
                <span aria-hidden="true">·</span>
                <span>Born {formatDate(patient.date_of_birth)}</span>
              </>
            ) : null}
          </span>
        }
        actions={
          <>
            {can('manage_assignments') && !isArchived ? (
              <Button onClick={() => setAssignOpen(true)}>
                <Plus />
                Assign form
              </Button>
            ) : null}
            {can('manage_patients') ? (
              <>
                <Button variant="outline" onClick={() => setEditOpen(true)} disabled={isArchived}>
                  <Pencil />
                  Edit
                </Button>
                <Button variant="outline" onClick={() => setArchiveOpen(true)}>
                  {isArchived ? <ArchiveRestore /> : <Archive />}
                  {isArchived ? 'Restore' : 'Archive'}
                </Button>
              </>
            ) : null}
          </>
        }
      />

      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="timeline">History</TabsTrigger>
          {can('manage_patients') ? <TabsTrigger value="access">Portal access</TabsTrigger> : null}
          <TabsTrigger value="notes">Notes</TabsTrigger>
        </TabsList>

        <TabsContent value="overview">
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Contact details</CardTitle>
              </CardHeader>
              <CardContent>
                <dl className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
                  <Detail label="Email" value={patient.email} />
                  <Detail label="Phone" value={patient.phone} />
                  <Detail label="Address" value={patient.address} className="sm:col-span-2" />
                  <Detail label="Emergency contact" value={patient.emergency_contact_name} />
                  <Detail label="Emergency phone" value={patient.emergency_contact_phone} />
                </dl>

                {patient.notes ? (
                  <>
                    <Separator className="my-4" />
                    <div>
                      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                        Internal summary
                      </p>
                      <p className="mt-1 whitespace-pre-line text-sm">{patient.notes}</p>
                    </div>
                  </>
                ) : null}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>At a glance</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <Stat
                  label="Open forms"
                  value={
                    timeline.data?.assignments.filter((assignment) =>
                      ['PENDING', 'IN_PROGRESS', 'OVERDUE', 'REOPENED'].includes(assignment.status),
                    ).length ?? 0
                  }
                />
                <Stat label="Submissions" value={timeline.data?.submissions.length ?? 0} />
                <Stat label="Added" value={formatDate(patient.created_at)} />
                {patient.archived_at ? (
                  <Stat label="Archived" value={formatDate(patient.archived_at)} />
                ) : null}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="timeline">
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Assignments</CardTitle>
              </CardHeader>
              <CardContent className="px-0 pb-0">
                {timeline.isLoading ? (
                  <div className="p-5">
                    <DetailSkeleton />
                  </div>
                ) : timeline.isError ? (
                  <ErrorState error={timeline.error} onRetry={() => void timeline.refetch()} />
                ) : (timeline.data?.assignments.length ?? 0) === 0 ? (
                  <EmptyState
                    icon={ClipboardList}
                    title="No forms assigned yet"
                    description="Assign a form to start collecting answers."
                  />
                ) : (
                  <ul className="divide-y divide-border">
                    {timeline.data?.assignments.map((assignment) => (
                      <li key={assignment.id} className="px-5 py-3">
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium">{assignment.form_name}</p>
                            <p className="mt-0.5 text-xs text-muted-foreground">
                              Assigned {formatDate(assignment.assigned_at)} · due{' '}
                              {assignment.due_at ? formatDueDate(assignment.due_at) : 'no due date'}
                            </p>
                          </div>
                          <AssignmentStatusBadge status={assignment.status} />
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex-row items-center justify-between">
                <CardTitle>Submissions</CardTitle>
                {(timeline.data?.submissions.length ?? 0) > 1 ? (
                  <Button asChild variant="ghost" size="sm">
                    <Link
                      href={`/submissions?patient=${patient.id}`}
                    >
                      Compare
                    </Link>
                  </Button>
                ) : null}
              </CardHeader>
              <CardContent className="px-0 pb-0">
                {timeline.isLoading ? (
                  <div className="p-5">
                    <DetailSkeleton />
                  </div>
                ) : (timeline.data?.submissions.length ?? 0) === 0 ? (
                  <EmptyState
                    icon={FileCheck2}
                    title="No submissions yet"
                    description="Completed forms will appear here in date order."
                  />
                ) : (
                  <ol className="divide-y divide-border">
                    {timeline.data?.submissions.map((submission) => (
                      <li key={submission.id}>
                        <Link
                          href={`/submissions/${submission.id}`}
                          className="flex items-start justify-between gap-3 px-5 py-3 hover:bg-muted/50"
                        >
                          <div className="min-w-0">
                            <p className="flex items-center gap-2 text-sm font-medium">
                              <CalendarDays className="size-3.5 text-muted-foreground" />
                              {formatDate(submission.submitted_at)}
                            </p>
                            <p className="mt-0.5 truncate text-xs text-muted-foreground">
                              {submission.form_name} · v{submission.form_version_number}
                              {submission.revision > 1 ? ` · revision ${submission.revision}` : ''}
                            </p>
                          </div>
                          <SubmissionStatusBadge status={submission.status} />
                        </Link>
                      </li>
                    ))}
                  </ol>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {can('manage_patients') ? (
          <TabsContent value="access">
            <PatientAccessPanel patient={patient} />
          </TabsContent>
        ) : null}

        <TabsContent value="notes">
          <NotesPanel patientId={patient.id} />
        </TabsContent>
      </Tabs>

      <PatientFormDialog open={editOpen} onOpenChange={setEditOpen} patient={patient} />

      <AssignFormDialog
        open={assignOpen}
        onOpenChange={setAssignOpen}
        patientId={patient.id}
        patientName={patient.full_name}
        onAssigned={() => void timeline.refetch()}
      />

      <ConfirmDialog
        open={archiveOpen}
        onOpenChange={setArchiveOpen}
        title={isArchived ? 'Restore this patient?' : 'Archive this patient?'}
        description={
          isArchived
            ? 'They will appear in lists again and can be assigned new forms.'
            : 'Their record is kept, but open assignments are cancelled and portal access is revoked. You can restore them later.'
        }
        confirmLabel={isArchived ? 'Restore patient' : 'Archive patient'}
        destructive={!isArchived}
        loading={archive.isPending}
        onConfirm={async () => {
          try {
            await archive.mutateAsync({ id: patient.id, archived: isArchived })
            toast.success(isArchived ? 'Patient restored' : 'Patient archived')
            setArchiveOpen(false)
            if (!isArchived) router.refresh()
          } catch (error) {
            toast.error(errorMessage(error))
          }
        }}
      />
    </>
  )
}

function Detail({
  label,
  value,
  className,
}: {
  label: string
  value?: string | null
  className?: string
}) {
  return (
    <div className={className}>
      <dt className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 whitespace-pre-line text-sm">{value || '—'}</dd>
    </div>
  )
}

function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-muted-foreground">{label}</span>
      <span className="font-medium tabular">{value}</span>
    </div>
  )
}

function NotesPanel({ patientId }: { patientId: string }) {
  const notes = usePatientNotes(patientId)
  const addNote = useAddPatientNote(patientId)
  const [body, setBody] = React.useState('')

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!body.trim()) return
    try {
      await addNote.mutateAsync(body.trim())
      setBody('')
      toast.success('Note added')
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Clinical notes</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <form onSubmit={submit} className="space-y-2">
          <label htmlFor="note-body" className="sr-only">
            Add a note
          </label>
          <Textarea
            id="note-body"
            rows={3}
            value={body}
            onChange={(event) => setBody(event.target.value)}
            placeholder="Record what happened, what was agreed, or anything the next person should know."
          />
          <div className="flex justify-end">
            <Button type="submit" size="sm" loading={addNote.isPending} disabled={!body.trim()}>
              Add note
            </Button>
          </div>
        </form>

        <Separator />

        {notes.isLoading ? (
          <DetailSkeleton />
        ) : notes.isError ? (
          <ErrorState error={notes.error} onRetry={() => void notes.refetch()} />
        ) : (notes.data?.length ?? 0) === 0 ? (
          <EmptyState
            icon={StickyNote}
            title="No notes yet"
            description="Notes are visible to clinic staff only."
          />
        ) : (
          <ul className="space-y-3">
            {notes.data?.map((note) => (
              <li key={note.id} className="rounded-md border border-border p-3">
                <p className="whitespace-pre-line text-sm">{note.body}</p>
                <p className="mt-2 text-xs text-muted-foreground">
                  {note.author_name} · {formatDateTime(note.created_at)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}

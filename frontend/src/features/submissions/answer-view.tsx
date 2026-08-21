'use client'

/**
 * Read-only rendering of a submission.
 *
 * It walks the exact schema the answers were captured against — not the current version of
 * the form — so a submission always reads the way the patient saw it.
 */

import * as React from 'react'
import { Download, Paperclip } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { toast } from '@/components/ui/toaster'
import { errorMessage } from '@/components/common/states'
import { useOrganizationId } from '@/features/auth/session'
import { documentApi } from '@/lib/api/endpoints'
import { formatAnswer } from '@/lib/format'
import { cn, formatBytes } from '@/lib/utils'
import type { AnswerMap, FormSchema, SubmissionAttachment } from '@/types/api'

const DISPLAY_ONLY = new Set(['heading', 'description'])

export function AnswerView({
  schema,
  answers,
  attachments = [],
  className,
}: {
  schema: FormSchema
  answers: AnswerMap
  attachments?: SubmissionAttachment[]
  className?: string
}) {
  const attachmentsById = React.useMemo(
    () => new Map(attachments.map((attachment) => [attachment.id, attachment])),
    [attachments],
  )

  return (
    <div className={cn('space-y-5', className)}>
      {schema.sections.map((section) => {
        const answerable = section.fields.filter((field) => !DISPLAY_ONLY.has(field.type))
        if (answerable.length === 0) return null

        return (
          <section key={section.key} className="surface overflow-hidden">
            <div className="border-b border-border bg-muted/40 px-4 py-2.5">
              <h3 className="text-sm font-semibold">{section.title}</h3>
            </div>
            <dl className="divide-y divide-border">
              {answerable.map((field) => {
                const value = answers[field.key] ?? null
                const wasAnswered = value !== null && value !== undefined && value !== ''

                return (
                  <div
                    key={field.key}
                    className="grid gap-1 px-4 py-3 sm:grid-cols-[minmax(0,240px)_minmax(0,1fr)] sm:gap-4"
                  >
                    <dt className="text-sm text-muted-foreground">
                      {field.label}
                      {field.required ? (
                        <span className="ml-0.5 text-destructive" aria-hidden="true">
                          *
                        </span>
                      ) : null}
                    </dt>
                    <dd className="text-sm">
                      {field.type === 'file' && Array.isArray(value) ? (
                        <AttachmentList
                          ids={value as string[]}
                          attachmentsById={attachmentsById}
                        />
                      ) : wasAnswered ? (
                        <span className="whitespace-pre-line font-medium">
                          {formatAnswer(field, value)}
                        </span>
                      ) : (
                        <span className="text-muted-foreground">Not answered</span>
                      )}
                    </dd>
                  </div>
                )
              })}
            </dl>
          </section>
        )
      })}
    </div>
  )
}

function AttachmentList({
  ids,
  attachmentsById,
}: {
  ids: string[]
  attachmentsById: Map<string, SubmissionAttachment>
}) {
  const organizationId = useOrganizationId()
  const [busy, setBusy] = React.useState<string | null>(null)

  if (ids.length === 0) {
    return <span className="text-muted-foreground">No files</span>
  }

  const download = async (id: string) => {
    setBusy(id)
    try {
      const result = await documentApi.downloadUrl(id, organizationId)
      window.open(result.url, '_blank', 'noopener,noreferrer')
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusy(null)
    }
  }

  return (
    <ul className="space-y-1.5">
      {ids.map((id) => {
        const meta = attachmentsById.get(id)
        return (
          <li key={id} className="flex flex-wrap items-center gap-2">
            <Paperclip className="size-4 shrink-0 text-muted-foreground" />
            <span className="min-w-0 truncate font-medium">{meta?.filename ?? 'Attachment'}</span>
            {meta?.size_bytes ? (
              <Badge variant="muted">{formatBytes(meta.size_bytes)}</Badge>
            ) : null}
            <Button
              variant="ghost"
              size="sm"
              loading={busy === id}
              onClick={() => void download(id)}
            >
              <Download />
              Download
            </Button>
          </li>
        )
      })}
    </ul>
  )
}

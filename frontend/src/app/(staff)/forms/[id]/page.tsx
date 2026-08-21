'use client'

import * as React from 'react'
import Link from 'next/link'
import { useParams, useRouter } from 'next/navigation'
import { Eye, FilePlus2, History, Pencil, Send } from 'lucide-react'

import { PageHeader } from '@/components/common/page-header'
import { DetailSkeleton, EmptyState, ErrorState, errorMessage } from '@/components/common/states'
import { FormStatusBadge } from '@/components/common/status-badge'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { toast } from '@/components/ui/toaster'
import { useSession } from '@/features/auth/session'
import { FormPreviewDialog } from '@/features/forms/preview-dialog'
import {
  useCreateDraft,
  useForm,
  useFormVersions,
  usePublishVersion,
} from '@/features/forms/hooks'
import { formatDateTime, formatRelative } from '@/lib/format'
import type { FormVersion } from '@/types/api'

export default function FormDetailPage() {
  const params = useParams<{ id: string }>()
  const router = useRouter()
  const { can } = useSession()

  const formQuery = useForm(params.id)
  const versionsQuery = useFormVersions(params.id)
  const createDraft = useCreateDraft(params.id)
  const publish = usePublishVersion()

  const [previewVersion, setPreviewVersion] = React.useState<FormVersion | null>(null)

  if (formQuery.isLoading) return <DetailSkeleton />

  if (formQuery.isError) {
    return (
      <Card>
        <ErrorState
          title="Unable to load this form"
          error={formQuery.error}
          onRetry={() => void formQuery.refetch()}
        />
      </Card>
    )
  }

  const form = formQuery.data
  if (!form) return null

  const versions = versionsQuery.data ?? []
  const draft = versions.find((version) => version.status === 'DRAFT')

  const startNewVersion = async () => {
    try {
      const version = await createDraft.mutateAsync(undefined)
      toast.success(`Draft v${version.version} created`)
      router.push(`/forms/${form.id}/builder/${version.id}`)
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: 'Forms', href: '/forms' }, { label: form.name }]}
        title={form.name}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <FormStatusBadge status={form.status} />
            <span>
              {form.version_count} version{form.version_count === 1 ? '' : 's'} ·{' '}
              {form.assignment_count} assignment{form.assignment_count === 1 ? '' : 's'}
            </span>
          </span>
        }
        actions={
          can('manage_forms') ? (
            draft ? (
              <Button asChild>
                <Link href={`/forms/${form.id}/builder/${draft.id}`}>
                  <Pencil />
                  Continue editing v{draft.version}
                </Link>
              </Button>
            ) : (
              <Button onClick={startNewVersion} loading={createDraft.isPending}>
                <FilePlus2 />
                New version
              </Button>
            )
          ) : null
        }
      />

      {form.description ? (
        <Card>
          <CardContent className="pt-5">
            <p className="text-sm text-muted-foreground">{form.description}</p>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <History className="size-4 text-muted-foreground" />
            Version history
          </CardTitle>
        </CardHeader>
        <CardContent className="px-0 pb-0">
          {versionsQuery.isLoading ? (
            <div className="p-5">
              <DetailSkeleton />
            </div>
          ) : versionsQuery.isError ? (
            <ErrorState
              error={versionsQuery.error}
              onRetry={() => void versionsQuery.refetch()}
            />
          ) : versions.length === 0 ? (
            <EmptyState title="No versions yet" description="Create a draft to get started." />
          ) : (
            <ul className="divide-y divide-border">
              {versions.map((version) => (
                <li
                  key={version.id}
                  className="flex flex-wrap items-center gap-3 px-5 py-3.5"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold tabular">v{version.version}</span>
                      <FormStatusBadge status={version.status} />
                      {version.status === 'PUBLISHED' && version.id === form.current_version?.id ? (
                        <Badge variant="primary">Current</Badge>
                      ) : null}
                    </div>
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {version.summary?.questions ?? 0} questions ·{' '}
                      {version.summary?.sections ?? 0} sections
                      {version.published_at
                        ? ` · published ${formatDateTime(version.published_at)} by ${version.published_by_name ?? 'unknown'}`
                        : ` · created ${formatRelative(version.created_at)}`}
                    </p>
                    {version.change_note ? (
                      <p className="mt-1 text-xs italic text-muted-foreground">
                        “{version.change_note}”
                      </p>
                    ) : null}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Button variant="outline" size="sm" onClick={() => setPreviewVersion(version)}>
                      <Eye />
                      Preview
                    </Button>
                    {version.status === 'DRAFT' && can('manage_forms') ? (
                      <>
                        <Button asChild size="sm" variant="outline">
                          <Link href={`/forms/${form.id}/builder/${version.id}`}>
                            <Pencil />
                            Edit
                          </Link>
                        </Button>
                        {can('publish_forms') ? (
                          <Button
                            size="sm"
                            loading={publish.isPending}
                            onClick={async () => {
                              try {
                                await publish.mutateAsync(version.id)
                                toast.success(`Version ${version.version} published`)
                              } catch (error) {
                                toast.error(errorMessage(error))
                              }
                            }}
                          >
                            <Send />
                            Publish
                          </Button>
                        ) : null}
                      </>
                    ) : null}
                    {version.status === 'PUBLISHED' && can('manage_forms') && !draft ? (
                      <Button
                        size="sm"
                        variant="ghost"
                        loading={createDraft.isPending}
                        onClick={async () => {
                          try {
                            const next = await createDraft.mutateAsync(version.id)
                            toast.success(`Draft v${next.version} created from v${version.version}`)
                            router.push(`/forms/${form.id}/builder/${next.id}`)
                          } catch (error) {
                            toast.error(errorMessage(error))
                          }
                        }}
                      >
                        <FilePlus2 />
                        New version from this
                      </Button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <FormPreviewDialog
        open={Boolean(previewVersion)}
        onOpenChange={(open) => !open && setPreviewVersion(null)}
        schema={previewVersion?.schema ?? null}
        title={`${form.name} · v${previewVersion?.version ?? ''}`}
      />
    </>
  )
}

'use client'

import * as React from 'react'
import { useParams, useRouter } from 'next/navigation'

import { ConfirmDialog } from '@/components/common/confirm-dialog'
import { PageHeader } from '@/components/common/page-header'
import { DetailSkeleton, ErrorState, errorMessage } from '@/components/common/states'
import { Card } from '@/components/ui/card'
import { toast } from '@/components/ui/toaster'
import { useSession } from '@/features/auth/session'
import { FormBuilder } from '@/features/forms/builder/builder'
import { countQuestions } from '@/features/forms/builder/schema-actions'
import { FormPreviewDialog } from '@/features/forms/preview-dialog'
import {
  useFieldTypeRegistry,
  useForm,
  useFormVersion,
  usePublishVersion,
  useSaveSchema,
  useUpdateForm,
} from '@/features/forms/hooks'
import { ApiError } from '@/lib/api/client'
import { formatRelative } from '@/lib/format'
import type { FormSchema } from '@/types/api'

export default function FormBuilderPage() {
  const params = useParams<{ id: string; versionId: string }>()
  const router = useRouter()
  const { can } = useSession()

  const formQuery = useForm(params.id)
  const versionQuery = useFormVersion(params.versionId)
  const registry = useFieldTypeRegistry()
  const saveSchema = useSaveSchema(params.versionId)
  const publish = usePublishVersion()
  const updateForm = useUpdateForm(params.id)

  const [schema, setSchema] = React.useState<FormSchema | null>(null)
  const [name, setName] = React.useState('')
  const [dirty, setDirty] = React.useState(false)
  const [previewOpen, setPreviewOpen] = React.useState(false)
  const [publishOpen, setPublishOpen] = React.useState(false)
  const [schemaErrors, setSchemaErrors] = React.useState<Record<string, string[]>>({})

  // Seed local editing state once the version has loaded.
  React.useEffect(() => {
    if (versionQuery.data && schema === null) {
      setSchema(versionQuery.data.schema)
    }
  }, [versionQuery.data, schema])

  React.useEffect(() => {
    if (formQuery.data && !name) setName(formQuery.data.name)
  }, [formQuery.data, name])

  // Warn before leaving with unsaved changes.
  React.useEffect(() => {
    if (!dirty) return
    const handler = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [dirty])

  if (versionQuery.isLoading || formQuery.isLoading || registry.isLoading) {
    return <DetailSkeleton />
  }

  if (versionQuery.isError || formQuery.isError) {
    return (
      <Card>
        <ErrorState
          title="Unable to open the builder"
          error={versionQuery.error ?? formQuery.error}
          onRetry={() => {
            void versionQuery.refetch()
            void formQuery.refetch()
          }}
        />
      </Card>
    )
  }

  const version = versionQuery.data
  const form = formQuery.data
  if (!version || !form || !schema) return null

  const readOnly = !version.is_editable || !can('manage_forms')

  const handleSave = async () => {
    setSchemaErrors({})
    try {
      if (name.trim() && name.trim() !== form.name) {
        await updateForm.mutateAsync({ name: name.trim() })
      }
      await saveSchema.mutateAsync({ schema })
      setDirty(false)
      toast.success('Draft saved')
    } catch (error) {
      if (error instanceof ApiError) {
        const fields = error.fields as Record<string, string[]>
        setSchemaErrors(fields ?? {})
        toast.error(error.message)
        return
      }
      toast.error(errorMessage(error))
    }
  }

  const handlePublish = async () => {
    setSchemaErrors({})
    try {
      if (dirty) {
        await saveSchema.mutateAsync({ schema })
        setDirty(false)
      }
      await publish.mutateAsync(version.id)
      toast.success(`Version ${version.version} published`)
      setPublishOpen(false)
      router.push(`/forms/${form.id}`)
    } catch (error) {
      if (error instanceof ApiError) {
        setSchemaErrors((error.fields as Record<string, string[]>) ?? {})
        toast.error(error.message)
        setPublishOpen(false)
        return
      }
      toast.error(errorMessage(error))
    }
  }

  return (
    <>
      <PageHeader
        breadcrumbs={[
          { label: 'Forms', href: '/forms' },
          { label: form.name, href: `/forms/${form.id}` },
          { label: `Version ${version.version}` },
        ]}
        title="Form builder"
        description={
          readOnly
            ? 'Viewing a published version.'
            : 'Add questions, set validation, and control when each question appears.'
        }
      />

      <FormBuilder
        schema={schema}
        onChange={(next) => {
          setSchema(next)
          setDirty(true)
        }}
        descriptors={registry.data?.field_types ?? []}
        readOnly={readOnly}
        name={name}
        onNameChange={
          readOnly
            ? undefined
            : (next) => {
                setName(next)
                setDirty(true)
              }
        }
        onSave={readOnly ? undefined : handleSave}
        onPreview={() => setPreviewOpen(true)}
        onPublish={
          readOnly || !can('publish_forms') ? undefined : () => setPublishOpen(true)
        }
        saving={saveSchema.isPending || updateForm.isPending}
        publishing={publish.isPending}
        dirty={dirty}
        savedAt={version.updated_at ? formatRelative(version.updated_at) : null}
        canPublish={countQuestions(schema) > 0}
        errors={schemaErrors}
      />

      <FormPreviewDialog
        open={previewOpen}
        onOpenChange={setPreviewOpen}
        schema={schema}
        title={`${name || form.name} · v${version.version} preview`}
      />

      <ConfirmDialog
        open={publishOpen}
        onOpenChange={setPublishOpen}
        title={`Publish version ${version.version}?`}
        description="Once published this version is frozen and can be assigned to patients. Any submissions made against it will always render exactly as it is now. To make further changes you will create a new version."
        confirmLabel="Publish version"
        loading={publish.isPending || saveSchema.isPending}
        onConfirm={handlePublish}
      />
    </>
  )
}

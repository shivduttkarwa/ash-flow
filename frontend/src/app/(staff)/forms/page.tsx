'use client'

import * as React from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { Archive, Copy, FileText, MoreHorizontal, Pencil, Plus } from 'lucide-react'

import { ConfirmDialog } from '@/components/common/confirm-dialog'
import { FilterBar, Pagination, SearchInput } from '@/components/common/data-controls'
import { PageHeader } from '@/components/common/page-header'
import { EmptyState, ErrorState, TableSkeleton, errorMessage } from '@/components/common/states'
import { FormStatusBadge } from '@/components/common/status-badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Textarea } from '@/components/ui/textarea'
import { toast } from '@/components/ui/toaster'
import { useSession } from '@/features/auth/session'
import {
  DEFAULT_FORM_FILTERS,
  type FormFilters,
  useArchiveForm,
  useCreateForm,
  useDuplicateForm,
  useForms,
} from '@/features/forms/hooks'
import { formatRelative } from '@/lib/format'

const STATUS_OPTIONS = [
  { value: 'all', label: 'All forms' },
  { value: 'DRAFT', label: 'Drafts' },
  { value: 'PUBLISHED', label: 'Published' },
  { value: 'ARCHIVED', label: 'Archived' },
]

export default function FormsPage() {
  const router = useRouter()
  const { can } = useSession()
  const [filters, setFilters] = React.useState<FormFilters>(DEFAULT_FORM_FILTERS)
  const [createOpen, setCreateOpen] = React.useState(false)
  const [archiveTarget, setArchiveTarget] = React.useState<{ id: string; name: string } | null>(null)

  const { data, isLoading, isError, error, refetch } = useForms(filters)
  const duplicate = useDuplicateForm()
  const archive = useArchiveForm()

  const rows = data?.results ?? []

  return (
    <>
      <PageHeader
        title="Forms"
        description="Build once, publish a version, and assign it as often as you need."
        actions={
          can('manage_forms') ? (
            <Button onClick={() => setCreateOpen(true)}>
              <Plus />
              New form
            </Button>
          ) : null
        }
      />

      <Card>
        <FilterBar>
          <SearchInput
            value={filters.search}
            onChange={(search) => setFilters((prev) => ({ ...prev, search, page: 1 }))}
            placeholder="Search forms"
            label="Search forms"
            className="w-full sm:w-72"
          />
          <Select
            value={filters.status || 'all'}
            onValueChange={(value) =>
              setFilters((prev) => ({
                ...prev,
                status: value === 'all' ? '' : value,
                includeArchived: value === 'ARCHIVED',
                page: 1,
              }))
            }
          >
            <SelectTrigger className="w-full sm:w-40" aria-label="Filter forms">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {STATUS_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </FilterBar>

        {isLoading ? (
          <TableSkeleton columns={5} />
        ) : isError ? (
          <ErrorState title="Unable to load forms" error={error} onRetry={() => void refetch()} />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={FileText}
            title={filters.search ? 'No forms match that search' : 'No forms yet'}
            description={
              filters.search
                ? 'Try a different search term.'
                : 'Create your first form, add questions, then publish it.'
            }
            action={
              can('manage_forms') && !filters.search ? (
                <Button size="sm" onClick={() => setCreateOpen(true)}>
                  <Plus />
                  New form
                </Button>
              ) : null
            }
          />
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Form</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Current version</TableHead>
                  <TableHead className="text-right">Assignments</TableHead>
                  <TableHead>Updated</TableHead>
                  <TableHead className="w-10" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((form) => (
                  <TableRow key={form.id}>
                    <TableCell>
                      <Link
                        href={`/forms/${form.id}`}
                        className="rounded font-medium hover:text-primary hover:underline"
                      >
                        {form.name}
                      </Link>
                      {form.description ? (
                        <p className="line-clamp-1 text-xs text-muted-foreground">
                          {form.description}
                        </p>
                      ) : null}
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-wrap items-center gap-1">
                        <FormStatusBadge status={form.status} />
                        {form.draft_version ? (
                          <span className="text-2xs text-warning">Draft open</span>
                        ) : null}
                      </div>
                    </TableCell>
                    <TableCell className="text-sm tabular">
                      {form.current_version ? (
                        <>
                          v{form.current_version.version}
                          <span className="ml-1 text-xs text-muted-foreground">
                            ({form.current_version.summary?.questions ?? 0} questions)
                          </span>
                        </>
                      ) : (
                        <span className="text-muted-foreground">Not published</span>
                      )}
                    </TableCell>
                    <TableCell className="text-right tabular">{form.assignment_count}</TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {formatRelative(form.updated_at)}
                    </TableCell>
                    <TableCell>
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${form.name}`}>
                            <MoreHorizontal />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem asChild>
                            <Link href={`/forms/${form.id}`}>
                              <Pencil />
                              Open
                            </Link>
                          </DropdownMenuItem>
                          {can('manage_forms') ? (
                            <DropdownMenuItem
                              onSelect={async () => {
                                try {
                                  const copy = await duplicate.mutateAsync({ id: form.id })
                                  toast.success('Form duplicated')
                                  router.push(`/forms/${copy.id}`)
                                } catch (duplicateError) {
                                  toast.error(errorMessage(duplicateError))
                                }
                              }}
                            >
                              <Copy />
                              Duplicate
                            </DropdownMenuItem>
                          ) : null}
                          {can('publish_forms') && form.status !== 'ARCHIVED' ? (
                            <DropdownMenuItem
                              destructive
                              onSelect={() => setArchiveTarget({ id: form.id, name: form.name })}
                            >
                              <Archive />
                              Archive
                            </DropdownMenuItem>
                          ) : null}
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>

            {data ? (
              <Pagination
                pagination={data.pagination}
                onPageChange={(page) => setFilters((prev) => ({ ...prev, page }))}
              />
            ) : null}
          </>
        )}
      </Card>

      <CreateFormDialog open={createOpen} onOpenChange={setCreateOpen} />

      <ConfirmDialog
        open={Boolean(archiveTarget)}
        onOpenChange={(open) => !open && setArchiveTarget(null)}
        title={`Archive "${archiveTarget?.name ?? ''}"?`}
        description="The form stops appearing in the assign dialog. Existing submissions are kept and any open assignments must be cancelled first."
        confirmLabel="Archive form"
        destructive
        loading={archive.isPending}
        onConfirm={async () => {
          if (!archiveTarget) return
          try {
            await archive.mutateAsync(archiveTarget.id)
            toast.success('Form archived')
            setArchiveTarget(null)
          } catch (archiveError) {
            toast.error(errorMessage(archiveError))
          }
        }}
      />
    </>
  )
}

function CreateFormDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const router = useRouter()
  const createForm = useCreateForm()
  const [name, setName] = React.useState('')
  const [description, setDescription] = React.useState('')
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    if (open) {
      setName('')
      setDescription('')
      setError(null)
    }
  }, [open])

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!name.trim()) {
      setError('Give the form a name.')
      return
    }
    try {
      const form = await createForm.mutateAsync({ name: name.trim(), description })
      toast.success('Form created')
      onOpenChange(false)
      const draftId = form.draft_version?.id
      router.push(draftId ? `/forms/${form.id}/builder/${draftId}` : `/forms/${form.id}`)
    } catch (createError) {
      setError(errorMessage(createError))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="sm">
        <DialogHeader>
          <DialogTitle>New form</DialogTitle>
          <DialogDescription>
            You will be taken straight to the builder to add questions.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={submit} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="form-create-name">Form name</Label>
            <Input
              id="form-create-name"
              autoFocus
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Weekly Health Check"
              aria-invalid={Boolean(error)}
            />
            {error ? <p className="field-error">{error}</p> : null}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="form-create-description">Description (optional)</Label>
            <Textarea
              id="form-create-description"
              rows={2}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="Shown to the patient before they start."
            />
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={createForm.isPending}>
              Create and edit
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

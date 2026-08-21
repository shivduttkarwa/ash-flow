'use client'

import * as React from 'react'

import { DetailSkeleton, EmptyState, ErrorState } from '@/components/common/states'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useSubmissionComparison } from '@/features/submissions/hooks'
import { formatDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { AnswerValue } from '@/types/api'

export function CompareDialog({
  open,
  onOpenChange,
  ids,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  ids: string[]
}) {
  const comparison = useSubmissionComparison(open ? ids : [])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="xl" className="max-h-[92vh]">
        <DialogHeader>
          <DialogTitle>Compare submissions</DialogTitle>
          <DialogDescription>
            The same question shown side by side across visits. Questions that were not part of a
            given version show as a dash.
          </DialogDescription>
        </DialogHeader>

        <div className="scrollbar-thin -mx-1 flex-1 overflow-auto px-1">
          {comparison.isLoading ? (
            <DetailSkeleton />
          ) : comparison.isError ? (
            <ErrorState error={comparison.error} onRetry={() => void comparison.refetch()} />
          ) : !comparison.data || comparison.data.fields.length === 0 ? (
            <EmptyState
              title="Nothing to compare"
              description="Select at least two submissions for the same patient."
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="sticky left-0 bg-card">Question</TableHead>
                  {comparison.data.submissions.map((submission) => (
                    <TableHead key={submission.id} className="min-w-32">
                      {formatDate(submission.submitted_at)}
                      <span className="block font-normal normal-case tabular text-muted-foreground">
                        v{submission.form_version}
                      </span>
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {comparison.data.fields.map((row) => (
                  <TableRow key={row.key}>
                    <TableCell className="sticky left-0 bg-card align-top">
                      <span className="block text-sm font-medium">{row.label}</span>
                      <span className="block text-xs text-muted-foreground">{row.section}</span>
                    </TableCell>
                    {row.values.map((value, index) => {
                      const previous = index > 0 ? row.values[index - 1] : undefined
                      const changed =
                        index > 0 && JSON.stringify(previous) !== JSON.stringify(value)
                      return (
                        <TableCell
                          key={index}
                          className={cn('align-top text-sm', changed && 'font-medium text-primary')}
                        >
                          {renderValue(value, row.unit)}
                        </TableCell>
                      )
                    })}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Close
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function renderValue(value: AnswerValue, unit: string): string {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (Array.isArray(value)) return value.length ? value.join(', ') : '—'
  return unit ? `${value} ${unit}` : String(value)
}

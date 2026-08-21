'use client'

import * as React from 'react'
import { ChevronLeft, ChevronRight, Search, X } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { debounce } from '@/lib/utils'
import type { Paginated } from '@/types/api'

/** Debounced search box: one request when typing settles, not one per keystroke. */
export function SearchInput({
  value,
  onChange,
  placeholder = 'Search',
  className,
  label = 'Search',
  delay = 350,
}: {
  value: string
  onChange: (value: string) => void
  placeholder?: string
  className?: string
  label?: string
  delay?: number
}) {
  const [local, setLocal] = React.useState(value)

  React.useEffect(() => {
    setLocal(value)
  }, [value])

  const push = React.useMemo(() => debounce((next: string) => onChange(next), delay), [onChange, delay])

  React.useEffect(() => () => push.cancel(), [push])

  return (
    <div className={cn('relative', className)}>
      <Search
        className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
        aria-hidden="true"
      />
      <Input
        type="search"
        aria-label={label}
        value={local}
        placeholder={placeholder}
        className="pl-8 pr-8"
        onChange={(event) => {
          setLocal(event.target.value)
          push(event.target.value)
        }}
      />
      {local ? (
        <button
          type="button"
          onClick={() => {
            setLocal('')
            push.flush('')
          }}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded text-muted-foreground hover:text-foreground"
          aria-label="Clear search"
        >
          <X className="size-4" />
        </button>
      ) : null}
    </div>
  )
}

export function Pagination({
  pagination,
  onPageChange,
  className,
}: {
  pagination: Paginated<unknown>['pagination']
  onPageChange: (page: number) => void
  className?: string
}) {
  if (pagination.total_pages <= 1) {
    return (
      <p className={cn('px-3 py-3 text-xs text-muted-foreground', className)}>
        {pagination.count} {pagination.count === 1 ? 'result' : 'results'}
      </p>
    )
  }

  const start = (pagination.page - 1) * pagination.page_size + 1
  const end = Math.min(pagination.page * pagination.page_size, pagination.count)

  return (
    <nav
      aria-label="Pagination"
      className={cn(
        'flex flex-wrap items-center justify-between gap-3 border-t border-border px-3 py-2.5',
        className,
      )}
    >
      <p className="text-xs text-muted-foreground">
        Showing <span className="tabular font-medium text-foreground">{start}</span>–
        <span className="tabular font-medium text-foreground">{end}</span> of{' '}
        <span className="tabular font-medium text-foreground">{pagination.count}</span>
      </p>
      <div className="flex items-center gap-1">
        <Button
          variant="outline"
          size="sm"
          onClick={() => onPageChange(pagination.page - 1)}
          disabled={!pagination.has_previous}
        >
          <ChevronLeft />
          Previous
        </Button>
        <span className="px-2 text-xs text-muted-foreground tabular">
          Page {pagination.page} of {pagination.total_pages}
        </span>
        <Button
          variant="outline"
          size="sm"
          onClick={() => onPageChange(pagination.page + 1)}
          disabled={!pagination.has_next}
        >
          Next
          <ChevronRight />
        </Button>
      </div>
    </nav>
  )
}

export function FilterBar({
  children,
  className,
}: {
  children: React.ReactNode
  className?: string
}) {
  return (
    <div
      className={cn(
        'flex flex-col gap-2 border-b border-border p-3 sm:flex-row sm:flex-wrap sm:items-center',
        className,
      )}
    >
      {children}
    </div>
  )
}

export function ActiveFilterChip({ label, onClear }: { label: string; onClear: () => void }) {
  return (
    <button
      type="button"
      onClick={onClear}
      className="inline-flex items-center gap-1 rounded-md border border-border bg-secondary px-2 py-1 text-xs font-medium text-secondary-foreground hover:bg-accent"
    >
      {label}
      <X className="size-3" aria-hidden="true" />
      <span className="sr-only">Remove filter</span>
    </button>
  )
}

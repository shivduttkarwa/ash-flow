'use client'

import * as React from 'react'
import Link from 'next/link'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { cn } from '@/lib/utils'
import { formatDate } from '@/lib/format'

/** Chart colours are drawn from the same tokens as the rest of the UI, not ad-hoc hexes. */
export const CHART_COLORS = {
  primary: 'hsl(174 84% 24%)',
  secondary: 'hsl(208 79% 42%)',
  warning: 'hsl(32 90% 42%)',
  muted: 'hsl(215 16% 44%)',
  grid: 'hsl(214 20% 89%)',
}

export function StatTile({
  label,
  value,
  hint,
  href,
  tone = 'default',
}: {
  label: string
  value: React.ReactNode
  hint?: string
  href?: string
  tone?: 'default' | 'warning' | 'danger' | 'success'
}) {
  const body = (
    <div
      className={cn(
        'surface h-full p-4 transition-colors',
        href && 'hover:border-primary/40 hover:bg-primary-muted/40',
      )}
    >
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      <p
        className={cn(
          'mt-1.5 text-2xl font-semibold tabular tracking-tight',
          tone === 'warning' && 'text-warning',
          tone === 'danger' && 'text-destructive',
          tone === 'success' && 'text-success',
        )}
      >
        {value}
      </p>
      {hint ? <p className="mt-1 text-xs text-muted-foreground">{hint}</p> : null}
    </div>
  )

  return href ? (
    <Link href={href} className="rounded-lg">
      {body}
    </Link>
  ) : (
    body
  )
}

function ChartTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean
  payload?: { name?: string; value?: number | string; color?: string }[]
  label?: string | number
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-md border border-border bg-card px-3 py-2 text-xs shadow-raised">
      <p className="font-medium text-foreground">{formatDate(String(label))}</p>
      <ul className="mt-1 space-y-0.5">
        {payload.map((entry) => (
          <li key={entry.name} className="flex items-center gap-2">
            <span
              className="size-2 rounded-full"
              style={{ backgroundColor: entry.color }}
              aria-hidden="true"
            />
            <span className="text-muted-foreground">{entry.name}</span>
            <span className="ml-auto font-medium tabular text-foreground">{entry.value}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function SubmissionTrendChart({
  data,
}: {
  data: { date: string; count: number }[]
}) {
  if (data.length === 0) {
    return <ChartEmpty message="No submissions in this period yet." />
  }
  return (
    <ResponsiveContainer width="100%" height={220}>
      <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -20 }}>
        <defs>
          <linearGradient id="submissionFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={CHART_COLORS.primary} stopOpacity={0.22} />
            <stop offset="100%" stopColor={CHART_COLORS.primary} stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="date"
          tickLine={false}
          axisLine={false}
          tick={{ fontSize: 11, fill: CHART_COLORS.muted }}
          tickFormatter={(value) => formatDate(String(value)).replace(/ \d{4}$/, '')}
          minTickGap={24}
        />
        <YAxis
          tickLine={false}
          axisLine={false}
          allowDecimals={false}
          tick={{ fontSize: 11, fill: CHART_COLORS.muted }}
          width={40}
        />
        <Tooltip content={<ChartTooltip />} />
        <Area
          type="monotone"
          dataKey="count"
          name="Submissions"
          stroke={CHART_COLORS.primary}
          strokeWidth={2}
          fill="url(#submissionFill)"
        />
      </AreaChart>
    </ResponsiveContainer>
  )
}

export function AssignmentTrendChart({
  data,
}: {
  data: { date: string; assigned: number; completed: number }[]
}) {
  if (data.length === 0) {
    return <ChartEmpty message="No assignments in this period yet." />
  }
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -20 }}>
        <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="date"
          tickLine={false}
          axisLine={false}
          tick={{ fontSize: 11, fill: CHART_COLORS.muted }}
          tickFormatter={(value) => formatDate(String(value)).replace(/ \d{4}$/, '')}
          minTickGap={24}
        />
        <YAxis
          tickLine={false}
          axisLine={false}
          allowDecimals={false}
          tick={{ fontSize: 11, fill: CHART_COLORS.muted }}
          width={40}
        />
        <Tooltip content={<ChartTooltip />} cursor={{ fill: 'hsl(210 20% 96%)' }} />
        <Legend
          wrapperStyle={{ fontSize: 12, paddingTop: 8 }}
          iconType="circle"
          iconSize={8}
        />
        <Bar dataKey="assigned" name="Assigned" fill={CHART_COLORS.secondary} radius={[3, 3, 0, 0]} />
        <Bar dataKey="completed" name="Completed" fill={CHART_COLORS.primary} radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function ChartEmpty({ message }: { message: string }) {
  return (
    <div className="flex h-[220px] items-center justify-center rounded-md border border-dashed border-border">
      <p className="text-sm text-muted-foreground">{message}</p>
    </div>
  )
}

export function CompletionBar({ value }: { value: number }) {
  const clamped = Math.max(0, Math.min(100, value))
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-muted">
        <div
          className={cn(
            'h-full rounded-full',
            clamped >= 75 ? 'bg-success' : clamped >= 40 ? 'bg-warning' : 'bg-destructive',
          )}
          style={{ width: `${clamped}%` }}
        />
      </div>
      <span className="text-xs tabular text-muted-foreground">{clamped}%</span>
    </div>
  )
}

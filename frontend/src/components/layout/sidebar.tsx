'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { Activity } from 'lucide-react'

import { NAV_SECTIONS, isActivePath } from '@/components/layout/nav-items'
import { useSession } from '@/features/auth/session'
import { cn } from '@/lib/utils'

export function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname()
  const { can, session } = useSession()

  const sections = NAV_SECTIONS.map((section) => ({
    ...section,
    items: section.items.filter((item) => !item.capability || can(item.capability)),
  })).filter((section) => section.items.length > 0)

  return (
    <nav aria-label="Main" className="flex flex-1 flex-col gap-6 overflow-y-auto px-3 py-4">
      {sections.map((section) => (
        <div key={section.label}>
          <p className="px-3 pb-1.5 text-2xs font-semibold uppercase tracking-wider text-sidebar-muted">
            {section.label}
          </p>
          <ul className="space-y-0.5">
            {section.items.map((item) => {
              const active = isActivePath(pathname, item)
              const Icon = item.icon
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={onNavigate}
                    aria-current={active ? 'page' : undefined}
                    className={cn(
                      'flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors',
                      active
                        ? 'bg-sidebar-active text-white'
                        : 'text-sidebar-foreground hover:bg-white/5 hover:text-white',
                    )}
                  >
                    <Icon className="size-4 shrink-0" aria-hidden="true" />
                    <span className="truncate">{item.label}</span>
                  </Link>
                </li>
              )
            })}
          </ul>
        </div>
      ))}

      {session ? (
        <div className="mt-auto rounded-md border border-sidebar-border p-3">
          <p className="text-2xs uppercase tracking-wider text-sidebar-muted">Signed in as</p>
          <p className="mt-1 truncate text-sm font-medium text-sidebar-foreground">
            {session.user.full_name}
          </p>
          <p className="truncate text-xs text-sidebar-muted">
            {session.role ? session.role.charAt(0) + session.role.slice(1).toLowerCase() : '—'}
          </p>
        </div>
      ) : null}
    </nav>
  )
}

export function SidebarBrand({ name }: { name?: string }) {
  return (
    <div className="flex h-14 shrink-0 items-center gap-2.5 border-b border-sidebar-border px-5">
      <span className="flex size-7 items-center justify-center rounded-md bg-primary text-primary-foreground">
        <Activity className="size-4" aria-hidden="true" />
      </span>
      <div className="min-w-0">
        <p className="truncate text-sm font-semibold text-white">Ash Flow</p>
        {name ? <p className="truncate text-2xs text-sidebar-muted">{name}</p> : null}
      </div>
    </div>
  )
}

export function DesktopSidebar({ organizationName }: { organizationName?: string }) {
  return (
    <aside className="hidden w-60 shrink-0 flex-col bg-sidebar lg:flex">
      <SidebarBrand name={organizationName} />
      <SidebarNav />
    </aside>
  )
}

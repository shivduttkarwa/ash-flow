'use client'

/**
 * Shell for every signed-in portal screen.
 *
 * Mobile-first: a compact top bar and a thumb-reachable bottom navigation on phones, which
 * becomes a normal horizontal nav from tablet width up.
 */

import * as React from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { Activity, ClipboardList, History, LogOut, User } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { PortalSessionProvider, usePortalSession } from '@/features/portal/session'
import { cn } from '@/lib/utils'

const NAV = [
  { href: '/portal', label: 'Forms', icon: ClipboardList, exact: true },
  { href: '/portal/history', label: 'History', icon: History },
  { href: '/portal/profile', label: 'Profile', icon: User },
]

export function PortalShell({ children }: { children: React.ReactNode }) {
  return (
    <PortalSessionProvider>
      <PortalFrame>{children}</PortalFrame>
    </PortalSessionProvider>
  )
}

function PortalFrame({ children }: { children: React.ReactNode }) {
  const { patient, isLoading, isError, signOut, isSigningOut } = usePortalSession()
  const pathname = usePathname()

  if (isLoading) {
    return (
      <div className="mx-auto w-full max-w-2xl space-y-4 px-4 py-8" aria-busy="true">
        <span className="sr-only">Loading</span>
        <Skeleton className="h-6 w-40" />
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-28 w-full" />
      </div>
    )
  }

  if (isError || !patient) {
    return (
      <main id="main" className="flex min-h-screen items-center justify-center px-6 py-12">
        <div className="w-full max-w-sm text-center">
          <div className="mx-auto flex size-11 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <Activity className="size-5" aria-hidden="true" />
          </div>
          <h1 className="mt-4 text-xl font-semibold tracking-tight">Your session has ended</h1>
          <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
            For your security, portal sessions do not last long. Open the secure link your clinic
            sent you to sign back in.
          </p>
        </div>
      </main>
    )
  }

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 border-b border-border bg-card">
        <div className="mx-auto flex h-14 w-full max-w-3xl items-center gap-3 px-4">
          <span className="flex size-7 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <Activity className="size-4" aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold leading-tight">
              {patient.organization_name}
            </p>
            <p className="truncate text-xs text-muted-foreground">{patient.full_name}</p>
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => void signOut()}
            disabled={isSigningOut}
            className="shrink-0"
          >
            <LogOut />
            <span className="hidden sm:inline">Sign out</span>
          </Button>
        </div>

        <nav aria-label="Portal" className="hidden border-t border-border sm:block">
          <ul className="mx-auto flex w-full max-w-3xl gap-1 px-4">
            {NAV.map((item) => {
              const active = item.exact ? pathname === item.href : pathname.startsWith(item.href)
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={active ? 'page' : undefined}
                    className={cn(
                      'flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-sm font-medium transition-colors',
                      active
                        ? 'border-primary text-primary'
                        : 'border-transparent text-muted-foreground hover:text-foreground',
                    )}
                  >
                    <item.icon className="size-4" aria-hidden="true" />
                    {item.label}
                  </Link>
                </li>
              )
            })}
          </ul>
        </nav>
      </header>

      <main id="main" className="mx-auto w-full max-w-3xl flex-1 px-4 py-5 pb-24 sm:pb-8">
        {children}
      </main>

      {/* Bottom bar keeps navigation within thumb reach on a phone. */}
      <nav
        aria-label="Portal"
        className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-card sm:hidden"
      >
        <ul className="mx-auto flex max-w-3xl">
          {NAV.map((item) => {
            const active = item.exact ? pathname === item.href : pathname.startsWith(item.href)
            return (
              <li key={item.href} className="flex-1">
                <Link
                  href={item.href}
                  aria-current={active ? 'page' : undefined}
                  className={cn(
                    'flex flex-col items-center gap-0.5 py-2.5 text-xs font-medium transition-colors',
                    active ? 'text-primary' : 'text-muted-foreground',
                  )}
                >
                  <item.icon className="size-5" aria-hidden="true" />
                  {item.label}
                </Link>
              </li>
            )
          })}
        </ul>
      </nav>
    </div>
  )
}

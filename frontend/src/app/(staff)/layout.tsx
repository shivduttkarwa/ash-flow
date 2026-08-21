'use client'

import * as React from 'react'
import { usePathname, useRouter } from 'next/navigation'
import { Loader2 } from 'lucide-react'

import { DesktopSidebar } from '@/components/layout/sidebar'
import { Topbar } from '@/components/layout/topbar'
import { ErrorState } from '@/components/common/states'
import { Button } from '@/components/ui/button'
import { SessionProvider, useSession } from '@/features/auth/session'
import { ApiError } from '@/lib/api/client'

export default function StaffLayout({ children }: { children: React.ReactNode }) {
  return (
    <SessionProvider>
      <StaffShell>{children}</StaffShell>
    </SessionProvider>
  )
}

function StaffShell({ children }: { children: React.ReactNode }) {
  const { session, isLoading, isError, error, organizationId, refresh } = useSession()
  const router = useRouter()
  const pathname = usePathname()

  const unauthenticated = isError && error instanceof ApiError && error.isAuthError

  React.useEffect(() => {
    if (unauthenticated) {
      const next = encodeURIComponent(pathname || '/dashboard')
      router.replace(`/login?next=${next}`)
    }
  }, [unauthenticated, pathname, router])

  if (isLoading || unauthenticated) {
    return (
      <div className="flex min-h-screen items-center justify-center" aria-busy="true">
        <Loader2 className="size-5 animate-spin text-muted-foreground" />
        <span className="sr-only">Loading your session</span>
      </div>
    )
  }

  if (isError) {
    return (
      <main id="main" className="flex min-h-screen items-center justify-center px-6">
        <ErrorState title="Unable to load your session" error={error} onRetry={() => void refresh()} />
      </main>
    )
  }

  if (session && session.memberships.length === 0) {
    return (
      <main id="main" className="flex min-h-screen items-center justify-center px-6">
        <div className="max-w-md text-center">
          <h1 className="text-xl font-semibold tracking-tight">No organization yet</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Your account is not a member of an active organization. Ask an administrator to add
            you, then sign in again.
          </p>
          <Button variant="outline" className="mt-6" onClick={() => router.push('/login')}>
            Back to sign in
          </Button>
        </div>
      </main>
    )
  }

  const organizationName = session?.memberships.find(
    (membership) => membership.organization.id === organizationId,
  )?.organization.name

  return (
    <div className="flex min-h-screen bg-background">
      <DesktopSidebar organizationName={organizationName} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar />
        <main id="main" className="flex-1 px-4 py-5 sm:px-6 lg:px-8">
          <div className="mx-auto w-full max-w-[1400px] space-y-5">{children}</div>
        </main>
      </div>
    </div>
  )
}

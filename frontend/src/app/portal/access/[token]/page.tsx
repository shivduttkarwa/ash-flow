'use client'

import * as React from 'react'
import { Suspense } from 'react'
import { useParams, useSearchParams } from 'next/navigation'
import { useMutation } from '@tanstack/react-query'
import { Activity, Loader2 } from 'lucide-react'

import { errorMessage } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { OtpForm } from '@/features/portal/otp-form'
import { portalApi } from '@/lib/api/endpoints'
import type { AccessChallenge } from '@/types/api'

/**
 * `useSearchParams` forces client-side rendering, so the page body is wrapped in a
 * Suspense boundary. Without it Next cannot prerender the surrounding shell.
 */
export default function Page() {
  return (
    <Suspense fallback={<div className="min-h-screen" aria-busy="true" />}>
      <PortalAccessView />
    </Suspense>
  )
}

function PortalAccessView() {
  const params = useParams<{ token: string }>()
  const searchParams = useSearchParams()
  const assignmentId = searchParams.get('assignment')

  const [challenge, setChallenge] = React.useState<AccessChallenge | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const started = React.useRef(false)

  const verify = useMutation({
    mutationFn: () => portalApi.verifyLink(params.token),
    onSuccess: (result) => {
      setChallenge(result)
      setError(null)
    },
    onError: (verifyError) => setError(errorMessage(verifyError)),
  })

  // Verify once on mount; React 18 strict mode would otherwise fire it twice.
  React.useEffect(() => {
    if (started.current) return
    started.current = true
    verify.mutate()
  }, [verify])

  const redirectTo = assignmentId ? `/portal/forms/${assignmentId}` : '/portal'

  return (
    <main id="main" className="flex min-h-screen items-center justify-center px-6 py-12">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex items-center gap-2">
          <span className="flex size-8 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <Activity className="size-4" aria-hidden="true" />
          </span>
          <span className="text-lg font-semibold tracking-tight">Your forms</span>
        </div>

        {verify.isPending && !challenge ? (
          <div className="flex items-center gap-2 text-sm text-muted-foreground" aria-busy="true">
            <Loader2 className="size-4 animate-spin" />
            Checking your link…
          </div>
        ) : error ? (
          <div className="space-y-4">
            <h1 className="text-xl font-semibold tracking-tight">This link is not working</h1>
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Links expire, and they stop working if the clinic revokes them. Please contact your
              clinic and ask them to send a new one.
            </p>
          </div>
        ) : challenge ? (
          <OtpForm
            challenge={challenge}
            redirectTo={redirectTo}
            resending={verify.isPending}
            onResend={() => verify.mutate()}
          />
        ) : null}
      </div>
    </main>
  )
}

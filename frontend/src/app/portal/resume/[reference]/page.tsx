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
      <PortalResumeView />
    </Suspense>
  )
}

/**
 * Entry point used by reminder and assignment emails.
 *
 * The reference in the URL only identifies which access grant to challenge — it is not a
 * credential. The patient still has to enter a one-time code, exactly as they would from
 * their original invitation link.
 */
function PortalResumeView() {
  const params = useParams<{ reference: string }>()
  const searchParams = useSearchParams()
  const assignmentId = searchParams.get('assignment')

  const [challenge, setChallenge] = React.useState<AccessChallenge | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const started = React.useRef(false)

  const resume = useMutation({
    mutationFn: () => portalApi.resumeLink(params.reference),
    onSuccess: (result) => {
      setChallenge(result)
      setError(null)
    },
    onError: (resumeError) => setError(errorMessage(resumeError)),
  })

  React.useEffect(() => {
    if (started.current) return
    started.current = true
    resume.mutate()
  }, [resume])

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

        {resume.isPending && !challenge ? (
          <div className="flex items-center gap-2 text-sm text-muted-foreground" aria-busy="true">
            <Loader2 className="size-4 animate-spin" />
            Sending your code…
          </div>
        ) : error ? (
          <div className="space-y-4">
            <h1 className="text-xl font-semibold tracking-tight">We cannot open this link</h1>
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Please contact your clinic and ask them to send you a new secure link.
            </p>
          </div>
        ) : challenge ? (
          <OtpForm
            challenge={challenge}
            redirectTo={redirectTo}
            resending={resume.isPending}
            onResend={() => resume.mutate()}
          />
        ) : null}
      </div>
    </main>
  )
}

'use client'

/**
 * The one-time code step.
 *
 * Holding the secure link is not enough on its own: the patient must also enter a code
 * sent to the contact details the clinic already holds.
 */

import * as React from 'react'
import { useMutation } from '@tanstack/react-query'
import { Loader2, MailCheck, ShieldCheck } from 'lucide-react'

import { errorMessage } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { portalApi } from '@/lib/api/endpoints'
import type { AccessChallenge } from '@/types/api'

export function OtpForm({
  challenge,
  onResend,
  resending,
  redirectTo = '/portal',
}: {
  challenge: AccessChallenge
  onResend?: () => void
  resending?: boolean
  redirectTo?: string
}) {
  const [code, setCode] = React.useState('')
  const [error, setError] = React.useState<string | null>(null)
  const inputRef = React.useRef<HTMLInputElement>(null)

  React.useEffect(() => {
    inputRef.current?.focus()
  }, [])

  const confirm = useMutation({
    mutationFn: () => portalApi.confirmCode(challenge.id, code.trim()),
    onSuccess: () => {
      // Full navigation so the new session cookie is picked up everywhere.
      window.location.assign(redirectTo)
    },
    onError: (confirmError) => setError(errorMessage(confirmError)),
  })

  const destination =
    challenge.channel === 'SMS'
      ? `the phone number ending ${challenge.destination_hint || 'on record'}`
      : `${challenge.destination_hint || 'your email address'}`

  return (
    <div className="space-y-5">
      <div className="flex size-11 items-center justify-center rounded-full bg-primary-muted">
        <ShieldCheck className="size-5 text-primary" />
      </div>

      <div>
        <h1 className="text-xl font-semibold tracking-tight">Enter your code</h1>
        <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
          We have sent a 6-digit code to {destination}. It expires in a few minutes.
        </p>
      </div>

      {challenge.debug_code ? (
        <Alert variant="info">
          <MailCheck />
          <AlertDescription>
            Development mode: your code is{' '}
            <span className="font-mono font-semibold">{challenge.debug_code}</span>
          </AlertDescription>
        </Alert>
      ) : null}

      {error ? (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault()
          setError(null)
          if (code.trim().length < 4) {
            setError('Enter the 6-digit code from your message.')
            return
          }
          confirm.mutate()
        }}
        noValidate
      >
        <div className="space-y-1.5">
          <Label htmlFor="otp-code">One-time code</Label>
          <Input
            ref={inputRef}
            id="otp-code"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={code}
            onChange={(event) => setCode(event.target.value.replace(/\D/g, ''))}
            className="h-12 text-center font-mono text-xl tracking-[0.4em]"
            aria-invalid={Boolean(error)}
          />
        </div>

        <Button type="submit" className="h-11 w-full" loading={confirm.isPending}>
          Continue
        </Button>
      </form>

      {onResend ? (
        <p className="text-center text-sm text-muted-foreground">
          Did not get it?{' '}
          <button
            type="button"
            onClick={onResend}
            disabled={resending}
            className="rounded font-medium text-primary hover:underline disabled:opacity-60"
          >
            {resending ? (
              <span className="inline-flex items-center gap-1">
                <Loader2 className="size-3 animate-spin" />
                Sending
              </span>
            ) : (
              'Send another code'
            )}
          </button>
        </p>
      ) : null}
    </div>
  )
}

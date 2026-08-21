'use client'

import * as React from 'react'
import Link from 'next/link'
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { CheckCircle2 } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { errorMessage } from '@/components/common/states'
import { authApi } from '@/lib/api/endpoints'

const schema = z.object({
  email: z.string().min(1, 'Enter your email address').email('Enter a valid email address'),
})

type Values = z.infer<typeof schema>

export default function ForgotPasswordPage() {
  const [sent, setSent] = React.useState(false)
  const [error, setErrorText] = React.useState<string | null>(null)

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: '' } })

  const request = useMutation({
    mutationFn: (values: Values) => authApi.requestPasswordReset(values.email),
    onSuccess: () => setSent(true),
    onError: (err) => setErrorText(errorMessage(err)),
  })

  if (sent) {
    return (
      <div>
        <div className="flex size-11 items-center justify-center rounded-full bg-success/10">
          <CheckCircle2 className="size-5 text-success" />
        </div>
        <h1 className="mt-4 text-2xl font-semibold tracking-tight">Check your email</h1>
        <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
          If that address has an account, a reset link is on its way. The link expires in one
          hour.
        </p>
        <Button asChild variant="outline" className="mt-6 w-full">
          <Link href="/login">Back to sign in</Link>
        </Button>
      </div>
    )
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold tracking-tight">Reset your password</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        We will email you a link to choose a new one.
      </p>

      {error ? (
        <Alert variant="destructive" className="mt-6">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      <form
        onSubmit={handleSubmit((values) => {
          setErrorText(null)
          return request.mutateAsync(values).catch(() => undefined)
        })}
        className="mt-6 space-y-4"
        noValidate
      >
        <div className="space-y-1.5">
          <Label htmlFor="email">Email address</Label>
          <Input
            id="email"
            type="email"
            autoComplete="username"
            autoFocus
            aria-invalid={Boolean(errors.email)}
            aria-describedby={errors.email ? 'email-error' : undefined}
            {...register('email')}
          />
          {errors.email ? (
            <p id="email-error" className="field-error">
              {errors.email.message}
            </p>
          ) : null}
        </div>

        <Button type="submit" className="w-full" loading={isSubmitting || request.isPending}>
          Send reset link
        </Button>
      </form>

      <p className="mt-6 text-center text-sm">
        <Link href="/login" className="rounded font-medium text-primary hover:underline">
          Back to sign in
        </Link>
      </p>
    </div>
  )
}

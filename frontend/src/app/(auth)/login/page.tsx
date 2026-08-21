'use client'

import * as React from 'react'
import { Suspense } from 'react'
import Link from 'next/link'
import { useRouter, useSearchParams } from 'next/navigation'
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ApiError } from '@/lib/api/client'
import { authApi } from '@/lib/api/endpoints'
import { errorMessage } from '@/components/common/states'

/**
 * `useSearchParams` forces client-side rendering, so the page body is wrapped in a
 * Suspense boundary. Without it Next cannot prerender the surrounding shell.
 */
export default function Page() {
  return (
    <Suspense fallback={<div className="h-64" aria-busy="true" />}>
      <LoginForm />
    </Suspense>
  )
}

const loginSchema = z.object({
  email: z.string().min(1, 'Enter your email address').email('Enter a valid email address'),
  password: z.string().min(1, 'Enter your password'),
})

type LoginValues = z.infer<typeof loginSchema>

function LoginForm() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const nextPath = searchParams.get('next') || '/dashboard'
  const [formError, setFormError] = React.useState<string | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  })

  const login = useMutation({
    mutationFn: ({ email, password }: LoginValues) => authApi.login(email, password),
    onSuccess: () => {
      // A full navigation guarantees the new session cookie is used everywhere.
      window.location.assign(nextPath)
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        const fields = error.fieldErrors()
        let matched = false
        for (const [field, message] of Object.entries(fields)) {
          if (field === 'email' || field === 'password') {
            setError(field, { message })
            matched = true
          }
        }
        if (!matched) setFormError(error.message)
        return
      }
      setFormError(errorMessage(error))
    },
  })

  const onSubmit = handleSubmit((values) => {
    setFormError(null)
    return login.mutateAsync(values).catch(() => undefined)
  })

  return (
    <div>
      <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        Use the email address your clinic registered.
      </p>

      {formError ? (
        <Alert variant="destructive" className="mt-6">
          <AlertDescription>{formError}</AlertDescription>
        </Alert>
      ) : null}

      <form onSubmit={onSubmit} className="mt-6 space-y-4" noValidate>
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

        <div className="space-y-1.5">
          <div className="flex items-center justify-between">
            <Label htmlFor="password">Password</Label>
            <Link
              href="/forgot-password"
              className="rounded text-xs font-medium text-primary hover:underline"
            >
              Forgot password?
            </Link>
          </div>
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
            aria-invalid={Boolean(errors.password)}
            aria-describedby={errors.password ? 'password-error' : undefined}
            {...register('password')}
          />
          {errors.password ? (
            <p id="password-error" className="field-error">
              {errors.password.message}
            </p>
          ) : null}
        </div>

        <Button type="submit" className="w-full" loading={isSubmitting || login.isPending}>
          Sign in
        </Button>
      </form>

      <p className="mt-8 text-xs leading-relaxed text-muted-foreground">
        Patients do not sign in here. Use the secure link the clinic sent you, or{' '}
        <button
          type="button"
          className="rounded font-medium text-primary hover:underline"
          onClick={() => router.push('/portal')}
        >
          open the patient portal
        </button>
        .
      </p>
    </div>
  )
}

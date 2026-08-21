'use client'

import * as React from 'react'
import Link from 'next/link'
import { useParams, useRouter } from 'next/navigation'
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
import { ApiError } from '@/lib/api/client'
import { authApi } from '@/lib/api/endpoints'

const schema = z
  .object({
    password: z.string().min(10, 'Use at least 10 characters'),
    confirm: z.string().min(1, 'Confirm your new password'),
  })
  .refine((values) => values.password === values.confirm, {
    path: ['confirm'],
    message: 'The two passwords do not match',
  })

type Values = z.infer<typeof schema>

export default function ResetPasswordPage() {
  const params = useParams<{ token: string }>()
  const router = useRouter()
  const [done, setDone] = React.useState(false)
  const [error, setErrorText] = React.useState<string | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { password: '', confirm: '' } })

  const confirm = useMutation({
    mutationFn: (values: Values) => authApi.confirmPasswordReset(params.token, values.password),
    onSuccess: () => {
      setDone(true)
      setTimeout(() => router.push('/login'), 2500)
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        const fields = err.fieldErrors()
        if (fields.new_password) {
          setError('password', { message: fields.new_password })
          return
        }
      }
      setErrorText(errorMessage(err))
    },
  })

  if (done) {
    return (
      <div>
        <div className="flex size-11 items-center justify-center rounded-full bg-success/10">
          <CheckCircle2 className="size-5 text-success" />
        </div>
        <h1 className="mt-4 text-2xl font-semibold tracking-tight">Password set</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          You can now sign in with your new password. Taking you there now.
        </p>
        <Button asChild className="mt-6 w-full">
          <Link href="/login">Go to sign in</Link>
        </Button>
      </div>
    )
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold tracking-tight">Choose a password</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        Pick something at least 10 characters long that you do not use elsewhere.
      </p>

      {error ? (
        <Alert variant="destructive" className="mt-6">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      <form
        onSubmit={handleSubmit((values) => {
          setErrorText(null)
          return confirm.mutateAsync(values).catch(() => undefined)
        })}
        className="mt-6 space-y-4"
        noValidate
      >
        <div className="space-y-1.5">
          <Label htmlFor="password">New password</Label>
          <Input
            id="password"
            type="password"
            autoComplete="new-password"
            autoFocus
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

        <div className="space-y-1.5">
          <Label htmlFor="confirm">Confirm new password</Label>
          <Input
            id="confirm"
            type="password"
            autoComplete="new-password"
            aria-invalid={Boolean(errors.confirm)}
            aria-describedby={errors.confirm ? 'confirm-error' : undefined}
            {...register('confirm')}
          />
          {errors.confirm ? (
            <p id="confirm-error" className="field-error">
              {errors.confirm.message}
            </p>
          ) : null}
        </div>

        <Button type="submit" className="w-full" loading={isSubmitting || confirm.isPending}>
          Set password
        </Button>
      </form>
    </div>
  )
}

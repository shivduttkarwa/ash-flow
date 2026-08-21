import Link from 'next/link'

import { Button } from '@/components/ui/button'

export default function NotFound() {
  return (
    <main id="main" className="flex min-h-screen items-center justify-center px-6">
      <div className="max-w-md text-center">
        <p className="text-sm font-semibold uppercase tracking-wide text-primary">404</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">Page not found</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          The page you were looking for does not exist, or you no longer have access to it.
        </p>
        <Button asChild className="mt-6">
          <Link href="/dashboard">Back to the dashboard</Link>
        </Button>
      </div>
    </main>
  )
}

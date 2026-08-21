import Link from 'next/link'
import { CheckCircle2 } from 'lucide-react'

import { Button } from '@/components/ui/button'

export default function SignedOutPage() {
  return (
    <main id="main" className="flex min-h-screen items-center justify-center px-6 py-12">
      <div className="w-full max-w-sm text-center">
        <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-success/10">
          <CheckCircle2 className="size-6 text-success" />
        </div>
        <h1 className="mt-4 text-xl font-semibold tracking-tight">You are signed out</h1>
        <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
          Thank you. To come back, open the secure link your clinic sent you and enter a new
          one-time code.
        </p>
        <Button asChild variant="outline" className="mt-6 w-full">
          <Link href="/portal">Back to the portal</Link>
        </Button>
      </div>
    </main>
  )
}

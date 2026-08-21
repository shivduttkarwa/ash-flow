import Link from 'next/link'
import { Activity } from 'lucide-react'

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <main id="main" className="flex flex-col justify-center px-6 py-12 sm:px-12">
        <div className="mx-auto w-full max-w-sm">
          <Link href="/" className="mb-8 inline-flex items-center gap-2">
            <span className="flex size-8 items-center justify-center rounded-md bg-primary text-primary-foreground">
              <Activity className="size-4" aria-hidden="true" />
            </span>
            <span className="text-lg font-semibold tracking-tight">Ash Flow</span>
          </Link>
          {children}
        </div>
      </main>

      {/* Decorative panel: hidden on small screens where it would only cost space. */}
      <aside className="hidden border-l border-border bg-sidebar px-12 py-16 lg:flex lg:flex-col lg:justify-center">
        <blockquote className="max-w-md">
          <p className="text-2xl font-semibold leading-snug text-sidebar-foreground">
            Paper forms go missing. Digital ones do not.
          </p>
          <p className="mt-4 text-sm leading-relaxed text-sidebar-muted">
            Ash Flow replaces the weekly paper round with secure digital forms: patients
            complete them on their phone, staff see what has come in, and nothing has to be
            carried back to the clinic.
          </p>
        </blockquote>
        <dl className="mt-12 grid max-w-md grid-cols-3 gap-6 border-t border-sidebar-border pt-8">
          <div>
            <dt className="text-xs uppercase tracking-wide text-sidebar-muted">Versioned</dt>
            <dd className="mt-1 text-sm text-sidebar-foreground">
              Historical answers never change
            </dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-sidebar-muted">Scheduled</dt>
            <dd className="mt-1 text-sm text-sidebar-foreground">Weekly rounds run themselves</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-sidebar-muted">Audited</dt>
            <dd className="mt-1 text-sm text-sidebar-foreground">Every access is recorded</dd>
          </div>
        </dl>
      </aside>
    </div>
  )
}

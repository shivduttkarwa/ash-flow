import type { Metadata, Viewport } from 'next'

export const metadata: Metadata = {
  title: { default: 'Your forms', template: '%s · Your forms' },
  robots: { index: false, follow: false },
}

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  maximumScale: 5,
  themeColor: '#0f766e',
}

export default function PortalLayout({ children }: { children: React.ReactNode }) {
  return <div className="min-h-screen bg-background">{children}</div>
}

import type { Metadata, Viewport } from 'next'

import { Providers } from './providers'
import './globals.css'

export const metadata: Metadata = {
  title: {
    default: 'Ash Flow',
    template: '%s · Ash Flow',
  },
  description: 'Patient form and monitoring platform for clinics and hospitals.',
  robots: { index: false, follow: false },
}

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  themeColor: '#0f766e',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen font-sans">
        <a href="#main" className="skip-link">
          Skip to main content
        </a>
        <Providers>{children}</Providers>
      </body>
    </html>
  )
}

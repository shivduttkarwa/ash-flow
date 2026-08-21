import {
  BarChart3,
  CalendarClock,
  ClipboardList,
  FileText,
  Inbox,
  LayoutDashboard,
  ScrollText,
  Settings,
  Users,
} from 'lucide-react'

import type { Capability } from '@/types/api'

export interface NavItem {
  href: string
  label: string
  icon: React.ComponentType<{ className?: string }>
  capability?: Capability
  /** Match nested routes such as /patients/<id> as well. */
  exact?: boolean
}

export interface NavSection {
  label: string
  items: NavItem[]
}

export const NAV_SECTIONS: NavSection[] = [
  {
    label: 'Overview',
    items: [
      { href: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, exact: true },
      { href: '/submissions', label: 'Submission inbox', icon: Inbox },
    ],
  },
  {
    label: 'Care',
    items: [
      { href: '/patients', label: 'Patients', icon: Users, capability: 'view_patients' },
      {
        href: '/assignments',
        label: 'Assignments',
        icon: ClipboardList,
        capability: 'view_patients',
      },
      {
        href: '/schedules',
        label: 'Schedules',
        icon: CalendarClock,
        capability: 'manage_schedules',
      },
    ],
  },
  {
    label: 'Build',
    items: [{ href: '/forms', label: 'Forms', icon: FileText, capability: 'manage_forms' }],
  },
  {
    label: 'Insight',
    items: [
      { href: '/reports', label: 'Reports', icon: BarChart3, capability: 'view_reports' },
      { href: '/audit', label: 'Audit log', icon: ScrollText, capability: 'view_audit_log' },
    ],
  },
  {
    label: 'Admin',
    items: [{ href: '/settings', label: 'Settings', icon: Settings }],
  },
]

export function isActivePath(pathname: string, item: NavItem): boolean {
  if (item.exact) return pathname === item.href
  return pathname === item.href || pathname.startsWith(`${item.href}/`)
}

'use client'

import * as React from 'react'
import Link from 'next/link'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, Building2, ChevronDown, LogOut, Menu, User as UserIcon } from 'lucide-react'

import { SidebarBrand, SidebarNav } from '@/components/layout/sidebar'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { useSession } from '@/features/auth/session'
import { notificationApi } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/api/query-keys'
import { formatRelative } from '@/lib/format'
import { initials } from '@/lib/utils'

export function Topbar() {
  const { session, organizationId, setOrganizationId, signOut, isSigningOut } = useSession()
  const [mobileOpen, setMobileOpen] = React.useState(false)

  const activeMembership = session?.memberships.find(
    (membership) => membership.organization.id === organizationId,
  )
  const organizationName = activeMembership?.organization.name

  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-2 border-b border-border bg-card px-3 sm:px-4">
      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetTrigger asChild>
          <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu">
            <Menu />
          </Button>
        </SheetTrigger>
        <SheetContent side="left" className="w-64 bg-sidebar p-0">
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <SidebarBrand name={organizationName} />
          <SidebarNav onNavigate={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>

      <span className="text-sm font-semibold lg:hidden">Ash Flow</span>

      <div className="ml-auto flex items-center gap-1.5">
        {session && session.memberships.length > 1 ? (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="sm" className="hidden sm:inline-flex">
                <Building2 />
                <span className="max-w-[10rem] truncate">{organizationName ?? 'Organization'}</span>
                <ChevronDown className="opacity-60" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-64">
              <DropdownMenuLabel>Switch organization</DropdownMenuLabel>
              <DropdownMenuSeparator />
              {session.memberships.map((membership) => (
                <DropdownMenuItem
                  key={membership.id}
                  onSelect={() => setOrganizationId(membership.organization.id)}
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm">{membership.organization.name}</p>
                    <p className="truncate text-xs text-muted-foreground">
                      {membership.role.charAt(0) + membership.role.slice(1).toLowerCase()}
                    </p>
                  </div>
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        ) : organizationName ? (
          <span className="hidden max-w-[14rem] truncate text-sm text-muted-foreground sm:inline">
            {organizationName}
          </span>
        ) : null}

        <NotificationBell organizationId={organizationId} />

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" aria-label="Account menu">
              <Avatar>
                <AvatarFallback>{initials(session?.user.full_name ?? '')}</AvatarFallback>
              </Avatar>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-60">
            <DropdownMenuLabel>
              <p className="truncate text-sm font-medium text-foreground">
                {session?.user.full_name}
              </p>
              <p className="truncate text-xs font-normal text-muted-foreground">
                {session?.user.email}
              </p>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link href="/settings">
                <UserIcon />
                Your profile
              </Link>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem destructive disabled={isSigningOut} onSelect={() => void signOut()}>
              <LogOut />
              Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  )
}

function NotificationBell({ organizationId }: { organizationId: string | null }) {
  const queryClient = useQueryClient()
  const [open, setOpen] = React.useState(false)

  const unread = useQuery({
    queryKey: queryKeys.unreadCount(organizationId),
    queryFn: () => notificationApi.unreadCount(organizationId),
    enabled: Boolean(organizationId),
    refetchInterval: 60_000,
  })

  const list = useQuery({
    queryKey: queryKeys.notifications(organizationId),
    queryFn: () => notificationApi.list(organizationId),
    enabled: open && Boolean(organizationId),
  })

  const count = unread.data?.count ?? 0

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" className="relative" aria-label={`Notifications${count ? `, ${count} unread` : ''}`}>
          <Bell />
          {count > 0 ? (
            <span className="absolute right-1 top-1 flex size-4 items-center justify-center rounded-full bg-destructive text-[10px] font-semibold text-destructive-foreground">
              {count > 9 ? '9+' : count}
            </span>
          ) : null}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80 p-0">
        <div className="flex items-center justify-between px-3 py-2">
          <p className="text-sm font-semibold">Notifications</p>
          {count > 0 ? (
            <Button
              variant="ghost"
              size="sm"
              className="h-7 px-2 text-xs"
              onClick={async () => {
                await notificationApi.markAllRead(organizationId)
                await queryClient.invalidateQueries({
                  queryKey: queryKeys.unreadCount(organizationId),
                })
                await queryClient.invalidateQueries({
                  queryKey: queryKeys.notifications(organizationId),
                })
              }}
            >
              Mark all read
            </Button>
          ) : null}
        </div>
        <div className="max-h-80 overflow-y-auto border-t border-border">
          {list.isLoading ? (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">Loading…</p>
          ) : list.isError ? (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">
              Unable to load notifications.
            </p>
          ) : (list.data?.results.length ?? 0) === 0 ? (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">
              You are all caught up.
            </p>
          ) : (
            <ul className="divide-y divide-border">
              {list.data?.results.map((notification) => (
                <li key={notification.id}>
                  <Link
                    href={
                      notification.context?.submission_id
                        ? `/submissions/${notification.context.submission_id}`
                        : '/submissions'
                    }
                    onClick={async () => {
                      setOpen(false)
                      if (!notification.is_read) {
                        await notificationApi.markRead(notification.id, organizationId)
                        await queryClient.invalidateQueries({
                          queryKey: queryKeys.unreadCount(organizationId),
                        })
                      }
                    }}
                    className="block px-3 py-2.5 hover:bg-muted/60"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-medium leading-tight">{notification.subject}</p>
                      {!notification.is_read ? <Badge variant="primary">New</Badge> : null}
                    </div>
                    <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">
                      {notification.body}
                    </p>
                    <p className="mt-1 text-2xs text-muted-foreground">
                      {formatRelative(notification.created_at)}
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

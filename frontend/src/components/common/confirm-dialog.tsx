'use client'

import * as React from 'react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'

export interface ConfirmDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: React.ReactNode
  confirmLabel?: string
  cancelLabel?: string
  destructive?: boolean
  loading?: boolean
  /** When set, the dialog collects a short reason and passes it to onConfirm. */
  reasonLabel?: string
  reasonRequired?: boolean
  reasonPlaceholder?: string
  onConfirm: (reason: string) => void | Promise<void>
}

export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  destructive = false,
  loading = false,
  reasonLabel,
  reasonRequired = false,
  reasonPlaceholder,
  onConfirm,
}: ConfirmDialogProps) {
  const [reason, setReason] = React.useState('')
  const [touched, setTouched] = React.useState(false)

  React.useEffect(() => {
    if (open) {
      setReason('')
      setTouched(false)
    }
  }, [open])

  const missingReason = Boolean(reasonLabel) && reasonRequired && reason.trim().length === 0

  const handleConfirm = async () => {
    setTouched(true)
    if (missingReason) return
    await onConfirm(reason.trim())
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="sm">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description ? <DialogDescription>{description}</DialogDescription> : null}
        </DialogHeader>

        {reasonLabel ? (
          <div className="space-y-1.5">
            <Label htmlFor="confirm-reason">{reasonLabel}</Label>
            <Textarea
              id="confirm-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder={reasonPlaceholder}
              rows={3}
              aria-invalid={touched && missingReason}
              aria-describedby={touched && missingReason ? 'confirm-reason-error' : undefined}
            />
            {touched && missingReason ? (
              <p id="confirm-reason-error" className="field-error">
                Please add a short reason.
              </p>
            ) : null}
          </div>
        ) : null}

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={loading}>
            {cancelLabel}
          </Button>
          <Button
            variant={destructive ? 'destructive' : 'default'}
            onClick={handleConfirm}
            loading={loading}
          >
            {confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** Small hook so screens can drive a confirm dialog without repeating the state plumbing. */
export function useConfirm() {
  const [state, setState] = React.useState<{
    open: boolean
    props: Omit<ConfirmDialogProps, 'open' | 'onOpenChange'> | null
  }>({ open: false, props: null })

  const confirm = React.useCallback(
    (props: Omit<ConfirmDialogProps, 'open' | 'onOpenChange'>) => {
      setState({ open: true, props })
    },
    [],
  )

  const close = React.useCallback(() => setState((prev) => ({ ...prev, open: false })), [])

  const dialog = state.props ? (
    <ConfirmDialog {...state.props} open={state.open} onOpenChange={(open) => !open && close()} />
  ) : null

  return { confirm, close, dialog }
}

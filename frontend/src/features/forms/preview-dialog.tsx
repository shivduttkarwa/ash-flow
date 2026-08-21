'use client'

/**
 * Form preview.
 *
 * This mounts the very same `FormRenderer` the patient portal uses, against the same
 * schema, so what staff see here is literally what the patient will get — there is no
 * separate preview implementation to drift out of sync.
 */

import * as React from 'react'
import { Smartphone } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { toast } from '@/components/ui/toaster'
import { FormRenderer } from '@/features/forms/engine/form-renderer'
import { defaultAnswers } from '@/features/forms/engine/validation'
import { cn } from '@/lib/utils'
import type { AnswerMap, FormSchema } from '@/types/api'

export function FormPreviewDialog({
  open,
  onOpenChange,
  schema,
  title,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  schema: FormSchema | null
  title: string
}) {
  const [answers, setAnswers] = React.useState<AnswerMap>({})
  const [mobile, setMobile] = React.useState(false)

  React.useEffect(() => {
    if (open && schema) setAnswers(defaultAnswers(schema))
  }, [open, schema])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="xl" className="max-h-[92vh]">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>
            This is the real patient form. Answers entered here are not saved anywhere.
          </DialogDescription>
        </DialogHeader>

        <div className="flex items-center justify-end">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setMobile((previous) => !previous)}
            aria-pressed={mobile}
          >
            <Smartphone />
            {mobile ? 'Desktop width' : 'Phone width'}
          </Button>
        </div>

        <div className="scrollbar-thin -mx-1 flex-1 overflow-y-auto px-1 pb-1">
          <div className={cn('mx-auto', mobile ? 'max-w-[380px]' : 'max-w-2xl')}>
            {schema ? (
              <FormRenderer
                schema={schema}
                answers={answers}
                onChange={setAnswers}
                onSubmit={() => {
                  toast.info('This is a preview — nothing was submitted.')
                }}
                submitLabel="Submit (preview)"
                paginated
              />
            ) : null}
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Close preview
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

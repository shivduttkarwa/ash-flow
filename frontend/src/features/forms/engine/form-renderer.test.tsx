import * as React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { AnswerMap, FormField, FormSchema } from '@/types/api'

import { FormRenderer } from './form-renderer'

function field(key: string, overrides: Partial<FormField> = {}): FormField {
  return {
    key,
    type: 'text',
    label: key,
    help_text: '',
    placeholder: '',
    unit: '',
    required: false,
    options: [],
    validation: {},
    visibility: null,
    ...overrides,
  }
}

const schema: FormSchema = {
  sections: [
    {
      key: 'main',
      title: 'This week',
      description: 'A short check-in.',
      visibility: null,
      fields: [
        field('weight', {
          type: 'decimal',
          label: 'Weight',
          unit: 'kg',
          required: true,
          validation: { min: 20, max: 300 },
        }),
        field('feeling', {
          type: 'radio',
          label: 'How do you feel?',
          required: true,
          options: [
            { value: 'good', label: 'Good' },
            { value: 'poor', label: 'Poor' },
          ],
        }),
        field('taking_medication', {
          type: 'yes_no',
          label: 'Are you taking medication?',
          required: true,
        }),
        field('medication_name', {
          label: 'Medication name',
          required: true,
          visibility: {
            match: 'all',
            conditions: [{ field: 'taking_medication', operator: 'equals', value: true }],
          },
        }),
      ],
    },
  ],
}

/** Drives the renderer the way a host page does: it owns the answers. */
function Harness({
  onSubmit,
  initial = {},
}: {
  onSubmit?: (answers: AnswerMap) => void
  initial?: AnswerMap
}) {
  const [answers, setAnswers] = React.useState<AnswerMap>(initial)
  return (
    <FormRenderer
      schema={schema}
      answers={answers}
      onChange={setAnswers}
      onSubmit={onSubmit}
      submitLabel="Submit form"
      paginated={false}
    />
  )
}

describe('FormRenderer', () => {
  it('renders every visible question with its label and unit', () => {
    render(<Harness />)

    expect(screen.getByText('This week')).toBeInTheDocument()
    expect(screen.getByLabelText(/Weight/)).toBeInTheDocument()
    expect(screen.getByText('kg')).toBeInTheDocument()
    expect(screen.getByText('How do you feel?')).toBeInTheDocument()
  })

  it('hides a conditional question until its condition is met', async () => {
    const user = userEvent.setup()
    render(<Harness />)

    expect(screen.queryByText('Medication name')).not.toBeInTheDocument()

    await user.click(screen.getByRole('radio', { name: 'Yes' }))

    await waitFor(() => {
      expect(screen.getByText('Medication name')).toBeInTheDocument()
    })
  })

  it('hides the conditional question again when the answer changes back', async () => {
    const user = userEvent.setup()
    render(<Harness initial={{ taking_medication: true }} />)

    expect(screen.getByText('Medication name')).toBeInTheDocument()
    await user.click(screen.getByRole('radio', { name: 'No' }))

    await waitFor(() => {
      expect(screen.queryByText('Medication name')).not.toBeInTheDocument()
    })
  })

  it('marks required fields for screen readers', () => {
    render(<Harness />)
    expect(screen.getAllByText('required', { selector: '.sr-only' }).length).toBeGreaterThan(0)
  })

  it('blocks submission and surfaces an error summary when answers are missing', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    render(<Harness onSubmit={onSubmit} />)

    await user.click(screen.getByRole('button', { name: /Submit form/ }))

    expect(onSubmit).not.toHaveBeenCalled()
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Please check 3 answers/)
    })
  })

  it('submits the answers once every visible question is valid', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    render(<Harness onSubmit={onSubmit} />)

    await user.type(screen.getByLabelText(/Weight/), '72.5')
    await user.click(screen.getByRole('radio', { name: 'Good' }))
    await user.click(screen.getByRole('radio', { name: 'No' }))

    await user.click(screen.getByRole('button', { name: /Submit form/ }))

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledTimes(1)
    })
    expect(onSubmit.mock.calls[0][0]).toMatchObject({
      weight: 72.5,
      feeling: 'good',
      taking_medication: false,
    })
  })

  it('reports out-of-range values instead of submitting them', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    render(<Harness onSubmit={onSubmit} />)

    await user.type(screen.getByLabelText(/Weight/), '900')
    await user.click(screen.getByRole('radio', { name: 'Good' }))
    await user.click(screen.getByRole('radio', { name: 'No' }))
    await user.click(screen.getByRole('button', { name: /Submit form/ }))

    expect(onSubmit).not.toHaveBeenCalled()
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/300 or less/)
    })
  })

  it('shows server-side errors even on untouched fields', async () => {
    render(
      <FormRenderer
        schema={schema}
        answers={{ weight: 72.5, feeling: 'good', taking_medication: false }}
        onChange={() => undefined}
        onSubmit={() => undefined}
        serverErrors={{ weight: 'That reading looks wrong. Please check it.' }}
        paginated={false}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText('That reading looks wrong. Please check it.')).toBeInTheDocument()
    })
  })

  it('tracks progress across visible questions only', () => {
    render(<Harness initial={{ weight: 72.5 }} />)
    expect(screen.getByText('1 of 3 answered')).toBeInTheDocument()
  })
})

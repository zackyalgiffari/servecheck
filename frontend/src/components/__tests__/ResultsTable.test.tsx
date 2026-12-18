import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { ResultsTable } from '@/components/ResultsTable'
import { RowFlags } from '@/components/Verdict'
import { estimate, row } from '@/test/fixtures'

const passing = row()
const failing = row({
  id: 'l4x1',
  gpu_key: 'l4',
  gpu_name: 'L4',
  meets_target: false,
  tpot_ms: 90,
  tpot_compare_ms: 97,
})

describe('ResultsTable', () => {
  it('filters to setups within the target', async () => {
    render(<ResultsTable data={estimate([passing, failing])} />)
    const rows = () => within(screen.getAllByRole('rowgroup')[1]).getAllByRole('row')
    expect(rows()).toHaveLength(2)
    await userEvent.click(screen.getByRole('switch', { name: 'Only within the target' }))
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toHaveTextContent('L40S')
  })
})

describe('RowFlags', () => {
  it('marks calibrated rows and marketplace prices', () => {
    const r = row({ calibrated: true, offer: { ...passing.offer!, kind: 'marketplace' } })
    render(<RowFlags row={r} />)
    expect(screen.getByText('Calibrated')).toBeInTheDocument()
    expect(screen.getByText('Marketplace price')).toBeInTheDocument()
  })

  it('shows no flags for a plain row', () => {
    const { container } = render(<RowFlags row={passing} />)
    expect(container).toBeEmptyDOMElement()
  })
})

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { PriceSources } from '@/components/PriceSources'
import { meta } from '@/test/fixtures'

function renderWithQuery(ui: React.ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>)
}

describe('PriceSources', () => {
  it('summarises providers and says how to add a key', async () => {
    renderWithQuery(<PriceSources meta={meta} />)
    await userEvent.click(screen.getByRole('button', { name: /Prices from 2 of 3 providers/ }))
    expect(screen.getByText('4 offers, fetched', { exact: false })).toBeInTheDocument()
    expect(screen.getByText(/Last fetch failed, showing prices from .*HTTPStatusError: 503/)).toBeInTheDocument()
    expect(
      screen.getByText(
        'Not set up. Add KEYED_API_KEY to your .env (or run servecheck setup), then restart ServeCheck.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByText('(marketplace)', { exact: false })).toBeInTheDocument()
  })

  it('shows a requirement that is not a variable as it is', async () => {
    const aws = { ...meta.provider_status[2], id: 'aws', name: 'AWS', error: 'the aws extra (uv sync --extra aws)' }
    renderWithQuery(<PriceSources meta={{ ...meta, provider_status: [aws] }} />)
    await userEvent.click(screen.getByRole('button', { name: /Prices from/ }))
    expect(screen.getByText('Not set up. It needs the aws extra (uv sync --extra aws).')).toBeInTheDocument()
  })

  it('refreshes prices on request', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify({ provider_status: meta.provider_status }), { status: 200 }))
    renderWithQuery(<PriceSources meta={meta} />)
    await userEvent.click(screen.getByRole('button', { name: /Prices from/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Refresh prices' }))
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith('/api/v1/prices/refresh', expect.objectContaining({ method: 'POST' })),
    )
  })

  it('shows a placeholder before meta loads', () => {
    renderWithQuery(<PriceSources meta={undefined} />)
    expect(screen.getByText('Loading price sources…')).toBeInTheDocument()
  })
})

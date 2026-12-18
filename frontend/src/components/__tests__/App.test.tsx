import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import App from '@/App'
import { TooltipProvider } from '@/components/ui/tooltip'
import { estimate, meta } from '@/test/fixtures'

function renderApp() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <TooltipProvider>
        <App />
      </TooltipProvider>
    </QueryClientProvider>,
  )
}

function mockApi(responses: Record<string, () => Response>) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = String(input)
    const key = Object.keys(responses).find((k) => url.startsWith(k))
    if (!key) throw new Error(`unexpected request ${url}`)
    return responses[key]()
  })
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

describe('App', () => {
  it('submits the form and shows the recommendation', async () => {
    const fetchMock = mockApi({ '/api/v1/meta': () => json(meta), '/api/v1/estimate': () => json(estimate()) })
    renderApp()
    await screen.findByText('Prices from 2 of 3 providers')
    await userEvent.click(screen.getByRole('button', { name: 'Find the cheapest GPU' }))

    expect(await screen.findByRole('heading', { name: 'Rent 1× L40S on TestCloud.' })).toBeInTheDocument()
    const call = fetchMock.mock.calls.find(([u]) => String(u) === '/api/v1/estimate')
    const body = JSON.parse(String(call?.[1]?.body))
    expect(body.model).toEqual({ repo: 'Qwen/Qwen3-8B' })
    expect(body.target_tpot_ms).toBe(50)
  })

  it('shows the API error message', async () => {
    mockApi({
      '/api/v1/meta': () => json(meta),
      '/api/v1/estimate': () => json({ detail: 'org/nope was not found on Hugging Face' }, 422),
    })
    renderApp()
    await screen.findByText('Prices from 2 of 3 providers')
    await userEvent.click(screen.getByRole('button', { name: 'Find the cheapest GPU' }))
    expect(await screen.findByText('org/nope was not found on Hugging Face')).toBeInTheDocument()
  })

  it('says so while the first price fetch runs', async () => {
    const loading = {
      ...meta,
      providers: [],
      provider_status: meta.provider_status.map((p) => ({ ...p, status: 'pending' as const, offers: 0 })),
    }
    mockApi({ '/api/v1/meta': () => json(loading) })
    renderApp()
    expect(await screen.findByText('Fetching GPU prices')).toBeInTheDocument()
  })

  it('explains an unreachable API', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    renderApp()
    await waitFor(() => expect(screen.getByText(/Cannot reach the ServeCheck API/)).toBeInTheDocument())
  })
})

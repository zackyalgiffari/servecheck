import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { Calibration, EstimateRequest, EstimateResponse, Meta, ProviderStatus } from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** FastAPI errors carry `detail` as a string, or as a list of validation issues. */
async function errorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json()
    const d = body?.detail
    if (typeof d === 'string') return d
    if (Array.isArray(d)) {
      return d.map((e: { loc?: unknown[]; msg?: string }) => `${(e.loc ?? []).slice(1).join('.')}: ${e.msg}`).join('; ')
    }
  } catch {
    /* not JSON */
  }
  return `The server answered ${res.status} ${res.statusText}.`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, init)
  } catch {
    throw new ApiError(0, 'Cannot reach the ServeCheck API. Check that the backend is running.')
  }
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res))
  return res.json() as Promise<T>
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

const API = '/api/v1'

export const fetchMeta = () => request<Meta>(`${API}/meta`)
export const refreshPrices = () =>
  request<{ provider_status: ProviderStatus[] }>(`${API}/prices/refresh`, { method: 'POST' })
export const postEstimate = (req: EstimateRequest) => request<EstimateResponse>(`${API}/estimate`, json(req))

export interface CalibrationInput {
  file: File
  gpu: string
  gpus: number
  isl: number
  osl: number
  engine: string
  precision: string | null
  repo?: string
  config?: Record<string, unknown>
}

export function postCalibration(input: CalibrationInput) {
  const form = new FormData()
  form.set('file', input.file)
  form.set('gpu', input.gpu)
  form.set('gpus', String(input.gpus))
  form.set('isl', String(input.isl))
  form.set('osl', String(input.osl))
  form.set('engine', input.engine)
  if (input.precision) form.set('precision', input.precision)
  if (input.config) form.set('config_json', JSON.stringify(input.config))
  else if (input.repo) form.set('repo', input.repo)
  return request<Calibration>(`${API}/calibration`, { method: 'POST', body: form })
}

export type ReportFormat = 'csv' | 'md' | 'html'

/** Downloads the report the server renders for the same request. */
export async function downloadReport(req: EstimateRequest, format: ReportFormat) {
  let res: Response
  try {
    res = await fetch(`${API}/report?format=${format}`, json(req))
  } catch {
    throw new ApiError(0, 'Cannot reach the ServeCheck API. Check that the backend is running.')
  }
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res))
  const blob = await res.blob()
  const name = /filename="([^"]+)"/.exec(res.headers.get('content-disposition') ?? '')?.[1] ?? `servecheck.${format}`
  const url = URL.createObjectURL(blob)
  if (format === 'html') {
    // Open the print-ready page so it can be saved as PDF straight away.
    window.open(url, '_blank', 'noopener')
  } else {
    const a = document.createElement('a')
    a.href = url
    a.download = name
    a.click()
  }
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

/** True while the server is still fetching prices for the first time. */
export const pricesLoading = (meta: Meta | undefined) =>
  !!meta && meta.provider_status.some((p) => p.status === 'pending') && meta.providers.length === 0

export const useMeta = () =>
  useQuery({
    queryKey: ['meta'],
    queryFn: fetchMeta,
    // Poll while the first price fetch runs, then every 30 minutes to pick up the server's periodic refresh.
    refetchInterval: (q) => (q.state.data && !pricesLoading(q.state.data) ? 30 * 60_000 : 3_000),
  })
export const useEstimate = () => useMutation({ mutationFn: postEstimate })
export const useCalibration = () => useMutation({ mutationFn: postCalibration })

/** Fetch prices from every provider now; the price sources panel and the next estimate pick them up. */
export function useRefreshPrices() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: refreshPrices,
    onSuccess: () => client.invalidateQueries({ queryKey: ['meta'] }),
  })
}

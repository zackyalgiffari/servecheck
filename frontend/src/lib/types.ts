// Mirrors backend/servecheck/schemas.py and the /api/v1/meta payload.

export type Status = 'ok' | 'may_not_start' | 'not_fit' | 'invalid_split' | 'error'
export type Method = 'calibrated' | 'hybrid' | 'roofline'

export interface GpuMeta {
  gpu_key: string
  gpu_name: string
  vendor: 'nvidia' | 'amd' | string
  memory_gib: number
  in_training: boolean
  priced: boolean
}

export interface BuiltinModel {
  repo: string
  name: string
  precision: 'bf16' | 'fp8'
  vision: boolean
  in_training: boolean
}

export type ProviderState = 'ok' | 'failed' | 'skipped' | 'disabled' | 'pending'

export interface ProviderStatus {
  id: string
  name: string
  kind: 'cloud' | 'marketplace'
  status: ProviderState
  fetched_at: string | null
  attempted_at: string | null
  /** Why the last fetch failed, or what a skipped provider needs (an environment variable). */
  error: string | null
  offers: number
  docs_url: string
}

export interface Meta {
  version: string
  gpus: GpuMeta[]
  models: BuiltinModel[]
  precisions: string[]
  engines: string[]
  gpu_counts: number[]
  providers: string[]
  provider_status: ProviderStatus[]
  prices_fetched_at: string | null
  supported_architectures: string
  serveroofline: { version: string; commit: string; repo: string; paper: string }
}

export interface Offer {
  gpu_key: string
  provider: string
  instance: string
  num_gpus: number
  hourly_usd: number
  region: string
  /** null when the provider does not publish capacity. */
  available: boolean | null
  source: string
  source_url: string
  fetched_at: string
  /** marketplace: independent hosts; the price is a typical listing, not a fixed rate. */
  kind: 'cloud' | 'marketplace'
}

export interface Row {
  id: string
  gpu_key: string
  gpu_name: string
  vendor: string
  memory_gib: number
  gpus: number
  status: Status
  status_detail: string
  running: number | null
  roofline_ms: number | null
  hybrid_ms: number | null
  calibrated_ms: number | null
  tpot_ms: number | null
  method: Method | null
  error_pct: number | null
  error_is_fallback: boolean
  reference_test: string
  reference_note: string
  tpot_compare_ms: number | null
  meets_target: boolean
  queueing: boolean
  per_user_tok_s: number | null
  throughput_tok_s: number | null
  offer: Offer | null
  usd_per_hour: number | null
  price_estimated_from_per_gpu: boolean
  usd_per_m_tokens: number | null
  calibrated: boolean
  low_confidence: boolean
  warnings: string[]
}

export interface Calibration {
  model: string
  gpu: string
  gpus: number
  precision: string
  engine: string
  isl: number
  osl: number
  concurrency: number
  measured_ms: number
  roofline_ms: number
  gpu_key: string
  factor: number
  gpu_name: string
}

export interface ModelInput {
  repo?: string
  config?: Record<string, unknown>
}

export interface EstimateRequest {
  model: ModelInput
  precision: 'bf16' | 'fp8' | null
  engine: 'vllm' | 'sglang'
  isl: number
  osl: number
  concurrency: number
  target_tpot_ms: number
  gpu_counts: number[]
  gpus: string[] | null
  providers: string[] | null
  conservative: boolean
  allow_estimated_prices: boolean
  calibration: Calibration | null
}

export interface EstimateResponse {
  model_label: string
  model_name: string
  model_source: 'builtin' | 'huggingface' | 'upload'
  precision: string
  engine: string
  isl: number
  osl: number
  concurrency: number
  target_tpot_ms: number
  conservative: boolean
  allow_estimated_prices: boolean
  rows: Row[]
  recommended: Row | null
  alternatives: Row[]
  closest: Row | null
  summary: string
  notices: string[]
  assumptions: string[]
  prices_fetched_at: string | null
  serveroofline: Meta['serveroofline']
  elapsed_ms: number
}

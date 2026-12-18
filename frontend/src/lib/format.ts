import type { Row } from './types'

const usdFmt = (digits: number) =>
  new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })

/** Dollars, with more digits for small amounts so cheap setups don't all read as $0.00. */
export function usd(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return '–'
  return usdFmt(Math.abs(v) < 1 ? 3 : 2).format(v)
}

export function ms(v: number | null | undefined, digits = 1): string {
  if (v == null || !Number.isFinite(v)) return '–'
  return `${v.toFixed(digits)} ms`
}

export function num(v: number | null | undefined, digits = 0): string {
  if (v == null || !Number.isFinite(v)) return '–'
  return new Intl.NumberFormat('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(v)
}

/** Tokens per second one user sees at a given TPOT. */
export function tokPerSec(tpotMs: number): number {
  return tpotMs > 0 ? 1000 / tpotMs : 0
}

export function setupLabel(r: Pick<Row, 'gpus' | 'gpu_name'>): string {
  return `${r.gpus}× ${r.gpu_name}`
}

export const METHOD_LABEL: Record<NonNullable<Row['method']>, string> = {
  calibrated: 'Calibrated',
  hybrid: 'Learned correction',
  roofline: 'Roofline',
}

export const STATUS_LABEL: Record<Row['status'], string> = {
  ok: 'Runs',
  may_not_start: 'May not start',
  not_fit: "Doesn't fit",
  invalid_split: "Heads don't split",
  error: 'Error',
}

/** "3 h ago", "2 days ago": how old a fetch is. */
export function ago(iso: string | null | undefined, now: number = Date.now()): string {
  if (!iso) return 'never'
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return iso
  const min = Math.max(0, Math.round((now - t) / 60_000))
  if (min < 1) return 'just now'
  if (min < 60) return `${min} min ago`
  const h = Math.round(min / 60)
  if (h < 48) return `${h} h ago`
  return `${Math.round(h / 24)} days ago`
}

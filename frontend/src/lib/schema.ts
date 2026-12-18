import { z } from 'zod'
import type { Calibration, EstimateRequest } from './types'

/** The input form. Mirrors EstimateRequest in backend/servecheck/schemas.py. */
export const formSchema = z
  .object({
    modelSource: z.enum(['repo', 'upload']),
    repo: z.string().trim(),
    config: z.record(z.string(), z.unknown()).nullable(),
    configName: z.string(),
    precision: z.enum(['auto', 'bf16', 'fp8']),
    engine: z.enum(['vllm', 'sglang']),
    isl: z.number({ error: 'Enter a number' }).int().min(1).max(131072),
    osl: z.number({ error: 'Enter a number' }).int().min(1).max(131072),
    concurrency: z.number({ error: 'Enter a number' }).int().min(1, 'At least 1').max(1024, 'At most 1,024'),
    targetTpotMs: z.number({ error: 'Enter a number' }).positive('Must be above 0').max(10000),
    gpuCounts: z.array(z.number()).min(1, 'Pick at least one GPU count'),
    providers: z.array(z.string()),
    conservative: z.boolean(),
    allowEstimatedPrices: z.boolean(),
  })
  .superRefine((v, ctx) => {
    if (v.modelSource === 'repo' && !v.repo) {
      ctx.addIssue({ code: 'custom', path: ['repo'], message: 'Pick a built-in model or enter a Hugging Face repo id' })
    }
    if (v.modelSource === 'repo' && v.repo && !/^[\w.-]+\/[\w.-]+$/.test(v.repo)) {
      ctx.addIssue({ code: 'custom', path: ['repo'], message: 'Use the form org/model, e.g. Qwen/Qwen3-8B' })
    }
    if (v.modelSource === 'upload' && !v.config) {
      ctx.addIssue({ code: 'custom', path: ['config'], message: "Upload the model's config.json" })
    }
  })

export type FormValues = z.infer<typeof formSchema>

export const defaultValues: FormValues = {
  modelSource: 'repo',
  repo: 'Qwen/Qwen3-8B',
  config: null,
  configName: '',
  precision: 'auto',
  engine: 'vllm',
  isl: 1024,
  osl: 1024,
  concurrency: 8,
  targetTpotMs: 50,
  gpuCounts: [1, 2, 4, 8],
  providers: [],
  conservative: true,
  allowEstimatedPrices: false,
}

export function toRequest(v: FormValues, calibration: Calibration | null): EstimateRequest {
  return {
    model: v.modelSource === 'upload' && v.config ? { config: v.config } : { repo: v.repo },
    precision: v.precision === 'auto' ? null : v.precision,
    engine: v.engine,
    isl: v.isl,
    osl: v.osl,
    concurrency: v.concurrency,
    target_tpot_ms: v.targetTpotMs,
    gpu_counts: [...v.gpuCounts].sort((a, b) => a - b),
    gpus: null,
    providers: v.providers.length ? v.providers : null,
    conservative: v.conservative,
    allow_estimated_prices: v.allowEstimatedPrices,
    calibration,
  }
}

import { describe, expect, it } from 'vitest'
import { defaultValues, formSchema, toRequest } from '../schema'

describe('formSchema', () => {
  it('accepts the defaults', () => {
    expect(formSchema.safeParse(defaultValues).success).toBe(true)
  })
  it('rejects a repo id that is not org/model', () => {
    const r = formSchema.safeParse({ ...defaultValues, repo: '../etc/passwd' })
    expect(r.success).toBe(false)
  })
  it('needs an uploaded config in upload mode', () => {
    const r = formSchema.safeParse({ ...defaultValues, modelSource: 'upload', config: null })
    expect(r.success).toBe(false)
    expect(r.error?.issues[0].path).toEqual(['config'])
  })
  it('rejects a non-positive target and an empty GPU count list', () => {
    expect(formSchema.safeParse({ ...defaultValues, targetTpotMs: 0 }).success).toBe(false)
    expect(formSchema.safeParse({ ...defaultValues, gpuCounts: [] }).success).toBe(false)
  })
})

describe('toRequest', () => {
  it('maps the form to the API request', () => {
    const req = toRequest({ ...defaultValues, precision: 'auto', gpuCounts: [8, 1], providers: [] }, null)
    expect(req.model).toEqual({ repo: 'Qwen/Qwen3-8B' })
    expect(req.precision).toBeNull()
    expect(req.gpu_counts).toEqual([1, 8])
    expect(req.providers).toBeNull()
    expect(req.target_tpot_ms).toBe(50)
  })
  it('sends the uploaded config instead of the repo', () => {
    const config = { architectures: ['Qwen3ForCausalLM'] }
    const req = toRequest({ ...defaultValues, modelSource: 'upload', config, providers: ['Lambda'] }, null)
    expect(req.model).toEqual({ config })
    expect(req.providers).toEqual(['Lambda'])
  })
})

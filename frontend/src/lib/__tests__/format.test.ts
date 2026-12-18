import { describe, expect, it } from 'vitest'
import { ago, ms, num, setupLabel, tokPerSec, usd } from '../format'

describe('format', () => {
  it('shows small dollar amounts with three decimals', () => {
    expect(usd(0.4925)).toBe('$0.493')
    expect(usd(12.5)).toBe('$12.50')
    expect(usd(null)).toBe('–')
  })
  it('formats milliseconds and numbers', () => {
    expect(ms(23.62)).toBe('23.6 ms')
    expect(ms(undefined)).toBe('–')
    expect(num(1234.5, 1)).toBe('1,234.5')
  })
  it('converts TPOT to tokens per second', () => {
    expect(tokPerSec(50)).toBe(20)
    expect(tokPerSec(0)).toBe(0)
  })
  it('labels a setup', () => {
    expect(setupLabel({ gpus: 2, gpu_name: 'H100 SXM' })).toBe('2× H100 SXM')
  })
})

describe('ago', () => {
  const now = Date.parse('2026-12-18T12:00:00Z')
  it('describes how old a fetch is', () => {
    expect(ago(null, now)).toBe('never')
    expect(ago('2026-12-18T11:59:50Z', now)).toBe('just now')
    expect(ago('2026-12-18T11:15:00Z', now)).toBe('45 min ago')
    expect(ago('2026-12-18T09:00:00Z', now)).toBe('3 h ago')
    expect(ago('2026-12-14T12:00:00Z', now)).toBe('4 days ago')
  })
})

import { ms } from '@/lib/format'
import type { Row } from '@/lib/types'

/**
 * One row's TPOT against the target on a shared scale: the estimate, its error margin, and the amber target tick.
 * The scale runs to 1.5x whichever is larger, so the tick never sits at the edge.
 */
export function TargetGauge({ row, target, conservative }: { row: Row; target: number; conservative: boolean }) {
  const tpot = row.tpot_ms ?? 0
  const withMargin = row.tpot_compare_ms ?? tpot
  const max = Math.max(target, withMargin) * 1.5
  const pct = (v: number) => `${Math.min(100, (v / max) * 100)}%`
  const ok = row.meets_target

  return (
    <figure className="max-w-xl" aria-label={`Estimated ${ms(tpot)} per token against a ${ms(target, 0)} target`}>
      <div className="relative h-3 rounded-full bg-muted">
        <div
          className={`absolute inset-y-0 left-0 rounded-full ${ok ? 'bg-pass' : 'bg-miss'}`}
          style={{ width: pct(tpot) }}
        />
        {conservative && withMargin > tpot && (
          <div
            className={`absolute inset-y-0 rounded-r-full ${ok ? 'bg-pass/35' : 'bg-miss/35'}`}
            style={{ left: pct(tpot), width: `calc(${pct(withMargin)} - ${pct(tpot)})` }}
          />
        )}
        <div className="absolute -inset-y-1.5 w-0.5 rounded bg-target" style={{ left: pct(target) }} />
      </div>
      <figcaption className="nums relative mt-1.5 h-4 text-xs text-muted-foreground">
        <span className="absolute left-0">0</span>
        <span className="absolute -translate-x-1/2 font-medium text-foreground" style={{ left: pct(target) }}>
          target {ms(target, 0)}
        </span>
      </figcaption>
    </figure>
  )
}

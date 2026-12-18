import { AlertTriangle } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { ms, num, setupLabel, usd } from '@/lib/format'
import type { EstimateResponse, Row } from '@/lib/types'
import { TargetGauge } from './TargetGauge'

export function RowFlags({ row }: { row: Row }) {
  return (
    <>
      {row.calibrated && <Badge className="bg-pass text-white">Calibrated</Badge>}
      {row.low_confidence && (
        <Badge variant="outline" className="border-miss/40 text-miss">
          {row.vendor === 'amd' ? 'AMD, ±20%+ error' : 'Low confidence'}
        </Badge>
      )}
      {row.status === 'may_not_start' && (
        <Badge variant="outline" className="border-miss/40 text-miss">
          May not start
        </Badge>
      )}
      {row.queueing && <Badge variant="outline">Requests queue</Badge>}
      {row.price_estimated_from_per_gpu && <Badge variant="outline">Share of a larger instance</Badge>}
      {row.offer?.kind === 'marketplace' && (
        <Badge
          variant="outline"
          title="Independent hosts set their own prices. This is a typical listing, not a fixed rate."
        >
          Marketplace price
        </Badge>
      )}
    </>
  )
}

export function Verdict({ data }: { data: EstimateResponse }) {
  const rec = data.recommended
  const target = data.target_tpot_ms

  return (
    <section aria-labelledby="verdict" className="flex flex-col gap-5">
      {rec ? (
        <>
          <h2 id="verdict" className="type-wide text-3xl leading-tight font-semibold text-balance md:text-4xl">
            Rent {setupLabel(rec)} on {rec.offer?.provider}.
          </h2>
          <TargetGauge row={rec} target={target} conservative={data.conservative} />
          <p className="max-w-[68ch] text-base leading-relaxed text-muted-foreground">
            {data.model_label} should take about <Strong>{ms(rec.tpot_ms)}</Strong> per output token
            {data.conservative && (
              <>
                {' '}
                ({ms(rec.tpot_compare_ms)} with a {num(rec.error_pct, 1)}% margin)
              </>
            )}
            , inside your {ms(target, 0)} target, while serving {data.concurrency} requests at once. The instance{' '}
            <span className="text-foreground">{rec.offer?.instance}</span> costs{' '}
            <Strong>{usd(rec.usd_per_hour)}</Strong> an hour, or <Strong>{usd(rec.usd_per_m_tokens)}</Strong> per
            million output tokens when it is kept busy.
          </p>
          <div className="flex flex-wrap gap-1.5">
            <RowFlags row={rec} />
          </div>
          {data.alternatives.length > 0 && (
            <div className="text-sm">
              <p className="mb-1.5 text-muted-foreground">Next cheapest within the target</p>
              <ul className="flex flex-col divide-y rounded-md border bg-card">
                {data.alternatives.map((r) => (
                  <li key={r.id} className="nums flex flex-wrap items-baseline gap-x-4 gap-y-0.5 px-3 py-2">
                    <span className="min-w-48 font-medium">{setupLabel(r)}</span>
                    <span className="text-muted-foreground">{r.offer?.provider}</span>
                    <span className="ml-auto">{ms(r.tpot_ms)}</span>
                    <span className="w-28 text-right">{usd(r.usd_per_m_tokens)}/M</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      ) : (
        <>
          <h2 id="verdict" className="type-wide text-3xl leading-tight font-semibold text-balance md:text-4xl">
            No rentable GPU meets {ms(target, 0)} per token.
          </h2>
          <p className="max-w-[68ch] text-base leading-relaxed text-muted-foreground">{data.summary}</p>
          {data.closest && <TargetGauge row={data.closest} target={target} conservative={data.conservative} />}
        </>
      )}

      {data.notices.map((n) => (
        <Alert key={n}>
          <AlertTriangle />
          <AlertDescription>{n}</AlertDescription>
        </Alert>
      ))}
    </section>
  )
}

function Strong({ children }: { children: React.ReactNode }) {
  return <strong className="nums font-semibold text-foreground">{children}</strong>
}

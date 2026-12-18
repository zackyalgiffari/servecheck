import { CartesianGrid, ReferenceArea, ReferenceLine, Scatter, ScatterChart, XAxis, YAxis } from 'recharts'
import { ChartContainer, ChartTooltip, type ChartConfig } from '@/components/ui/chart'
import { ms, setupLabel, usd } from '@/lib/format'
import type { EstimateResponse, Row } from '@/lib/types'

const config = {
  pass: { label: 'Meets the target', color: 'var(--pass)' },
  miss: { label: 'Misses it', color: 'var(--miss)' },
} satisfies ChartConfig

interface Point {
  x: number
  y: number
  row: Row
  recommended: boolean
}

/**
 * Every priced setup as TPOT (with margin, when on) against cost per million tokens. Left of the amber target line
 * is fast enough; lower is cheaper. The recommendation is the lowest point left of the line.
 */
export default function CostChart({ data }: { data: EstimateResponse }) {
  const points: Point[] = data.rows
    .filter((r) => r.tpot_compare_ms != null && r.usd_per_m_tokens != null && r.status !== 'error')
    .map((r) => ({ x: r.tpot_compare_ms!, y: r.usd_per_m_tokens!, row: r, recommended: r.id === data.recommended?.id }))
  if (points.length === 0) return null

  const target = data.target_tpot_ms
  const xMax = Math.max(target * 1.25, ...points.map((p) => p.x)) * 1.05
  const ys = points.map((p) => p.y)
  const yMin = Math.max(0.01, Math.min(...ys) * 0.7)
  const yMax = Math.max(...ys) * 1.4

  return (
    <figure className="flex flex-col gap-2">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
        <span className="font-medium">Speed against cost for every priced setup</span>
        <span className="text-muted-foreground">Down and to the left of the amber line is fast and cheap.</span>
      </figcaption>
      <ChartContainer config={config} className="aspect-auto h-80 w-full">
        <ScatterChart margin={{ top: 12, right: 16, bottom: 28, left: 8 }}>
          <CartesianGrid strokeDasharray="2 4" />
          <ReferenceArea x1={0} x2={target} fill="var(--pass)" fillOpacity={0.06} ifOverflow="hidden" />
          <XAxis
            type="number"
            dataKey="x"
            domain={[0, xMax]}
            tickFormatter={(v: number) => `${Math.round(v)}`}
            label={{ value: `ms per token${data.conservative ? ', with margin' : ''}`, position: 'bottom', offset: 10 }}
            className="nums"
          />
          <YAxis
            type="number"
            dataKey="y"
            scale="log"
            domain={[yMin, yMax]}
            allowDataOverflow
            tickFormatter={(v: number) => usd(v)}
            width={64}
            label={{ value: '$ per 1M output tokens', angle: -90, position: 'insideLeft', offset: 0, dy: 70 }}
            className="nums"
          />
          <ReferenceLine
            x={target}
            stroke="var(--target)"
            strokeWidth={2}
            label={{ value: `target ${target} ms`, position: 'top', fill: 'var(--foreground)', fontSize: 12 }}
          />
          <ChartTooltip cursor={false} content={<PointTooltip />} />
          <Scatter data={points} shape={<Dot />} isAnimationActive={false} />
        </ScatterChart>
      </ChartContainer>
      <ul className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground" aria-label="Chart key">
        <li className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-full bg-pass" /> Meets the target
        </li>
        <li className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-full bg-miss" /> Misses it
        </li>
        <li className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-full border-[1.5px] border-pass" /> Not rentable as is: a share of a larger
          instance, or requests queue
        </li>
        <li className="flex items-center gap-1.5">
          <span className="size-3 rounded-full border-[1.5px] border-foreground" /> Recommended
        </li>
      </ul>
    </figure>
  )
}

function Dot(props: { cx?: number; cy?: number; payload?: Point }) {
  const { cx = 0, cy = 0, payload } = props
  if (!payload) return null
  const color = payload.row.meets_target ? 'var(--pass)' : 'var(--miss)'
  const hollow = payload.row.queueing || payload.row.price_estimated_from_per_gpu
  if (payload.recommended) {
    return (
      <g>
        <circle cx={cx} cy={cy} r={11} fill="none" stroke="var(--foreground)" strokeWidth={1.5} />
        <circle cx={cx} cy={cy} r={6} fill={color} />
      </g>
    )
  }
  return (
    <circle
      cx={cx}
      cy={cy}
      r={4.5}
      fill={hollow ? 'var(--card)' : color}
      stroke={color}
      strokeWidth={1.5}
      fillOpacity={payload.row.low_confidence ? 0.45 : 0.9}
    />
  )
}

function PointTooltip({ active, payload }: { active?: boolean; payload?: { payload: Point }[] }) {
  const p = payload?.[0]?.payload
  if (!active || !p) return null
  const r = p.row
  return (
    <div className="nums grid min-w-52 gap-1 rounded-md border bg-popover px-3 py-2 text-xs shadow-md">
      <div className="text-sm font-medium">{setupLabel(r)}</div>
      <div className="text-muted-foreground">{r.offer?.provider}</div>
      <div className="flex justify-between gap-4">
        <span>TPOT</span>
        <span>{ms(r.tpot_ms)}</span>
      </div>
      <div className="flex justify-between gap-4">
        <span>Per hour</span>
        <span>{usd(r.usd_per_hour)}</span>
      </div>
      <div className="flex justify-between gap-4">
        <span>Per 1M tokens</span>
        <span>{usd(r.usd_per_m_tokens)}</span>
      </div>
      {r.queueing && <div className="text-miss">Some requests queue</div>}
      {r.price_estimated_from_per_gpu && <div className="text-muted-foreground">Share of a larger instance</div>}
    </div>
  )
}

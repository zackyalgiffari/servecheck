import { Fragment, useId, useMemo, useState } from 'react'
import {
  createColumnHelper,
  createSortedRowModel,
  rowSortingFeature,
  sortFn_alphanumeric,
  sortFn_basic,
  tableFeatures,
  useTable,
} from '@tanstack/react-table'
import { ArrowDown, ArrowUp, ChevronRight } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Switch } from '@/components/ui/switch'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { METHOD_LABEL, STATUS_LABEL, ms, num, usd } from '@/lib/format'
import type { EstimateResponse, Row } from '@/lib/types'
import { cn } from '@/lib/utils'
import { RowFlags } from './Verdict'

const features = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  sortFns: { basic: sortFn_basic, alphanumeric: sortFn_alphanumeric },
})

const col = createColumnHelper<typeof features, Row>()
const orNone = (v: number | null) => (v == null ? undefined : v)

const columns = col.columns([
  col.accessor((r) => `${r.gpu_name} ${r.gpus}`, {
    id: 'setup',
    header: 'Setup',
    sortFn: 'alphanumeric',
    cell: ({ row }) => {
      const r = row.original
      return (
        <div className="flex items-center gap-2">
          <ChevronRight className="size-3.5 shrink-0 text-muted-foreground transition-transform group-data-[open=true]/row:rotate-90" />
          <div>
            <div className="font-medium">
              {r.gpus}× {r.gpu_name}
            </div>
            <div className="text-xs text-muted-foreground">
              {r.memory_gib} GiB{r.vendor === 'amd' ? ', AMD' : ''}
            </div>
          </div>
        </div>
      )
    },
  }),
  col.accessor((r) => orNone(r.tpot_ms), {
    id: 'tpot',
    header: 'TPOT',
    sortFn: 'basic',
    sortUndefined: 'last',
    cell: ({ row }) => {
      const r = row.original
      if (r.tpot_ms == null) return <span className="text-muted-foreground">–</span>
      return (
        <div className="text-right">
          <div className={cn('font-medium', r.meets_target ? 'text-pass' : 'text-miss')}>{ms(r.tpot_ms)}</div>
          <div className="text-xs text-muted-foreground">±{num(r.error_pct, 1)}%</div>
        </div>
      )
    },
  }),
  col.accessor((r) => orNone(r.per_user_tok_s), {
    id: 'peruser',
    header: 'Tok/s per user',
    sortFn: 'basic',
    sortUndefined: 'last',
    cell: ({ getValue }) => <div className="text-right">{num(getValue() as number | undefined, 1)}</div>,
  }),
  col.accessor((r) => orNone(r.usd_per_hour), {
    id: 'hour',
    header: 'Per hour',
    sortFn: 'basic',
    sortUndefined: 'last',
    cell: ({ row }) => {
      const r = row.original
      if (r.usd_per_hour == null) return <div className="text-right text-muted-foreground">No price</div>
      return (
        <div className="text-right">
          <div>{usd(r.usd_per_hour)}</div>
          <div className="max-w-36 truncate text-xs text-muted-foreground" title={r.offer?.instance}>
            {r.offer?.provider}
          </div>
        </div>
      )
    },
  }),
  col.accessor((r) => orNone(r.usd_per_m_tokens), {
    id: 'perm',
    header: 'Per 1M tokens',
    sortFn: 'basic',
    sortUndefined: 'last',
    cell: ({ row }) => (
      <div className={cn('text-right', row.original.meets_target && 'font-semibold')}>
        {usd(row.original.usd_per_m_tokens)}
      </div>
    ),
  }),
  col.display({
    id: 'flags',
    header: 'Notes',
    cell: ({ row }) => {
      const r = row.original
      if (r.status !== 'ok' && r.status !== 'may_not_start') {
        return <Badge variant="secondary">{STATUS_LABEL[r.status]}</Badge>
      }
      return (
        <div className="flex flex-wrap gap-1">
          <RowFlags row={r} />
        </div>
      )
    },
  }),
])

const NUMERIC = new Set(['tpot', 'peruser', 'hour', 'perm'])

export function ResultsTable({ data }: { data: EstimateResponse }) {
  const ids = useId()
  const [onlyPassing, setOnlyPassing] = useState(false)
  const [showUnrunnable, setShowUnrunnable] = useState(false)
  const [open, setOpen] = useState<string | null>(null)

  const rows = useMemo(
    () =>
      data.rows.filter(
        (r) =>
          (showUnrunnable || r.status === 'ok' || r.status === 'may_not_start') && (!onlyPassing || r.meets_target),
      ),
    [data.rows, onlyPassing, showUnrunnable],
  )
  const hidden = data.rows.filter((r) => r.status !== 'ok' && r.status !== 'may_not_start').length

  const table = useTable({
    features,
    columns,
    data: rows,
    getRowId: (r) => r.id,
    initialState: { sorting: [{ id: 'perm', desc: false }] },
  })

  return (
    <section aria-labelledby="table-title" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 id="table-title" className="font-medium">
          All setups <span className="nums font-normal text-muted-foreground">({rows.length})</span>
        </h3>
        <div className="flex flex-wrap gap-5 text-sm">
          <div className="flex items-center gap-2">
            <Switch id={`${ids}-passing`} checked={onlyPassing} onCheckedChange={setOnlyPassing} />
            <label htmlFor={`${ids}-passing`}>Only within the target</label>
          </div>
          <div className="flex items-center gap-2">
            <Switch id={`${ids}-unrunnable`} checked={showUnrunnable} onCheckedChange={setShowUnrunnable} />
            <label htmlFor={`${ids}-unrunnable`}>Show setups that can't run ({hidden})</label>
          </div>
        </div>
      </div>
      <div className="overflow-hidden rounded-lg border bg-card">
        <Table className="nums">
          <TableHeader className="bg-muted/60">
            {table.getHeaderGroups().map((hg) => (
              <TableRow key={hg.id}>
                {hg.headers.map((h) => {
                  const sorted = h.column.getIsSorted()
                  const canSort = h.column.getCanSort()
                  return (
                    <TableHead
                      key={h.id}
                      aria-sort={sorted === 'asc' ? 'ascending' : sorted === 'desc' ? 'descending' : undefined}
                      className={cn('type-narrow', NUMERIC.has(h.column.id) && 'text-right')}
                    >
                      {canSort ? (
                        <button
                          type="button"
                          onClick={h.column.getToggleSortingHandler()}
                          className={cn(
                            'inline-flex items-center gap-1 rounded hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
                            NUMERIC.has(h.column.id) && 'flex-row-reverse',
                          )}
                        >
                          <table.FlexRender header={h} />
                          {sorted === 'asc' ? (
                            <ArrowUp className="size-3" />
                          ) : sorted === 'desc' ? (
                            <ArrowDown className="size-3" />
                          ) : (
                            <span className="size-3" />
                          )}
                        </button>
                      ) : (
                        <table.FlexRender header={h} />
                      )}
                    </TableHead>
                  )
                })}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {table.getRowModel().rows.length === 0 && (
              <TableRow>
                <TableCell colSpan={columns.length} className="py-8 text-center text-muted-foreground">
                  No setup matches these filters. Turn off "Only within the target" to see the rest.
                </TableCell>
              </TableRow>
            )}
            {table.getRowModel().rows.map((row) => {
              const r = row.original
              const isOpen = open === r.id
              return (
                <Fragment key={row.id}>
                  <TableRow
                    data-open={isOpen}
                    aria-expanded={isOpen}
                    tabIndex={0}
                    onClick={() => setOpen(isOpen ? null : r.id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        setOpen(isOpen ? null : r.id)
                      }
                    }}
                    className={cn(
                      'group/row cursor-pointer focus-visible:bg-muted focus-visible:outline-none',
                      r.id === data.recommended?.id && 'bg-pass/8',
                    )}
                  >
                    {row.getAllCells().map((cell) => (
                      <TableCell key={cell.id} className="align-top">
                        <table.FlexRender cell={cell} />
                      </TableCell>
                    ))}
                  </TableRow>
                  {isOpen && (
                    <TableRow className="bg-muted/30 hover:bg-muted/30">
                      <TableCell colSpan={columns.length} className="whitespace-normal">
                        <RowDetail row={r} />
                      </TableCell>
                    </TableRow>
                  )}
                </Fragment>
              )
            })}
          </TableBody>
        </Table>
      </div>
    </section>
  )
}

function availability(available: boolean | null): string {
  if (available === true) return ', capacity when prices were fetched'
  if (available === false) return ', no capacity when prices were fetched'
  return ''
}

function RowDetail({ row: r }: { row: Row }) {
  if (r.status !== 'ok' && r.status !== 'may_not_start') {
    return <p className="max-w-[80ch] text-sm">{r.status_detail}</p>
  }
  return (
    <div className="grid gap-4 py-1 text-sm md:grid-cols-[minmax(0,22rem)_1fr]">
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        <dt className="text-muted-foreground">Roofline bound</dt>
        <dd>{ms(r.roofline_ms, 2)}</dd>
        <dt className="text-muted-foreground">Learned correction</dt>
        <dd>{ms(r.hybrid_ms, 2)}</dd>
        {r.calibrated_ms != null && (
          <>
            <dt className="text-muted-foreground">Calibrated</dt>
            <dd>{ms(r.calibrated_ms, 2)}</dd>
          </>
        )}
        <dt className="text-muted-foreground">Estimate used</dt>
        <dd>{r.method ? METHOD_LABEL[r.method] : '–'}</dd>
        <dt className="text-muted-foreground">Requests held at once</dt>
        <dd>{num(r.running)}</dd>
        <dt className="text-muted-foreground">Server throughput</dt>
        <dd>{num(r.throughput_tok_s)} tok/s</dd>
        {r.offer && (
          <>
            <dt className="text-muted-foreground">Instance</dt>
            <dd className="break-all">
              {r.offer.instance} ({r.offer.num_gpus} GPU{r.offer.num_gpus > 1 ? 's' : ''}
              {availability(r.offer.available)}), {r.offer.region}
            </dd>
          </>
        )}
      </dl>
      <div className="flex flex-col gap-2">
        <p>
          <span className="text-muted-foreground">Closest test in the paper: </span>
          {r.reference_test}, median error {num(r.error_pct, 1)}%
          {r.error_is_fallback && ' (no held-out error there; 10% assumed)'}.
          {r.reference_note && <> {r.reference_note}</>}
        </p>
        {r.price_estimated_from_per_gpu && r.offer && (
          <p>
            No provider rents {r.gpus} of this GPU on their own. The price is {r.gpus}/{r.offer.num_gpus} of{' '}
            {r.offer.instance}.
          </p>
        )}
        {r.warnings.length > 0 && (
          <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
            {r.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

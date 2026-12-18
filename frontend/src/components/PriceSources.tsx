import { AlertCircle, CheckCircle2, CircleDashed, KeyRound, Loader2, MinusCircle, RefreshCw } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { useRefreshPrices } from '@/lib/api'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { ago } from '@/lib/format'
import type { Meta, ProviderStatus } from '@/lib/types'
import { cn } from '@/lib/utils'

const ICON = {
  ok: CheckCircle2,
  failed: AlertCircle,
  skipped: KeyRound,
  disabled: MinusCircle,
  pending: Loader2,
} as const

function detail(p: ProviderStatus): string {
  switch (p.status) {
    case 'ok':
      return `${p.offers} offers, fetched ${ago(p.fetched_at)}`
    case 'failed':
      return p.offers > 0
        ? `Last fetch failed, showing prices from ${ago(p.fetched_at)}: ${p.error ?? 'unknown error'}`
        : `Fetch failed: ${p.error ?? 'unknown error'}`
    case 'skipped':
      // An environment variable goes in .env; anything else (an optional install) is shown as it is.
      return p.error && /^[A-Z][A-Z0-9_]*(=\S*)?$/.test(p.error)
        ? `Not set up. Add ${p.error} to your .env (or run servecheck setup), then restart ServeCheck.`
        : `Not set up. It needs ${p.error ?? 'an API key'}.`
    case 'disabled':
      return 'Turned off in your settings (SERVECHECK_PROVIDERS_DISABLED).'
    case 'pending':
      return 'Fetching prices…'
  }
}

/** Where prices come from: a summary in the header that opens the status of each provider. */
export function PriceSources({ meta }: { meta: Meta | undefined }) {
  if (!meta) return <span className="text-xs text-muted-foreground">Loading price sources…</span>
  const all = meta.provider_status
  const live = all.filter((p) => p.offers > 0)
  const failing = all.some((p) => p.status === 'failed')
  const pending = all.some((p) => p.status === 'pending')
  const label =
    pending && live.length === 0 ? 'Fetching GPU prices…' : `Prices from ${live.length} of ${all.length} providers`

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="sm" className="h-auto gap-1.5 px-2 py-1 text-xs text-muted-foreground">
          {pending ? (
            <Loader2 className="size-3.5 animate-spin" />
          ) : failing ? (
            <AlertCircle className="size-3.5 text-miss" />
          ) : (
            <CircleDashed className="size-3.5" />
          )}
          {label}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-96 p-0">
        <div className="border-b px-4 py-3">
          <p className="text-sm font-medium">GPU price sources</p>
          <p className="text-xs text-muted-foreground">
            ServeCheck fetches on-demand prices from each provider's API when it starts, and again once a day.
          </p>
        </div>
        <ul className="divide-y">
          {all.map((p) => {
            const Icon = ICON[p.status]
            return (
              <li key={p.id} className="flex gap-3 px-4 py-2.5">
                <Icon
                  aria-hidden
                  className={cn(
                    'mt-0.5 size-4 shrink-0',
                    p.status === 'ok' && 'text-pass',
                    p.status === 'failed' && 'text-miss',
                    p.status === 'pending' && 'animate-spin',
                    (p.status === 'skipped' || p.status === 'disabled') && 'text-muted-foreground',
                  )}
                />
                <div className="min-w-0 text-sm">
                  <p className="font-medium">
                    {p.name}
                    {p.kind === 'marketplace' && (
                      <span className="font-normal text-muted-foreground"> (marketplace)</span>
                    )}
                  </p>
                  <p className="text-xs break-words text-muted-foreground">{detail(p)}</p>
                </div>
              </li>
            )
          })}
        </ul>
        <RefreshButton />
      </PopoverContent>
    </Popover>
  )
}

function RefreshButton() {
  const refresh = useRefreshPrices()
  const run = () =>
    refresh.mutate(undefined, {
      onSuccess: (r) => {
        const failed = r.provider_status.filter((p) => p.status === 'failed').map((p) => p.name)
        if (failed.length) toast.warning(`Prices refreshed, but ${failed.join(', ')} failed.`)
        else toast.success('Prices refreshed.')
      },
      onError: (e) => toast.error((e as Error).message),
    })
  return (
    <div className="border-t px-4 py-3">
      <Button variant="outline" size="sm" className="w-full" onClick={run} disabled={refresh.isPending}>
        <RefreshCw className={cn('size-3.5', refresh.isPending && 'animate-spin')} />
        {refresh.isPending ? 'Refreshing prices…' : 'Refresh prices'}
      </Button>
    </div>
  )
}

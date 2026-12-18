import { lazy, Suspense, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { AlertCircle, Loader2 } from 'lucide-react'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Separator } from '@/components/ui/separator'
import { Skeleton } from '@/components/ui/skeleton'
import { CalibrationPanel } from '@/components/CalibrationPanel'
import { PriceSources } from '@/components/PriceSources'
import { ExportBar } from '@/components/ExportBar'
import { InputForm } from '@/components/InputForm'
import { ResultsTable } from '@/components/ResultsTable'
import { Verdict } from '@/components/Verdict'
import { pricesLoading, useEstimate, useMeta } from '@/lib/api'
import { defaultValues, formSchema, toRequest, type FormValues } from '@/lib/schema'
import type { Calibration, EstimateRequest, Meta } from '@/lib/types'

// Recharts is most of the bundle; load it only once there is something to plot.
const CostChart = lazy(() => import('@/components/CostChart'))

export default function App() {
  const meta = useMeta()
  const estimate = useEstimate()
  const form = useForm<FormValues>({ resolver: zodResolver(formSchema), defaultValues, mode: 'onSubmit' })
  const values = useWatch({ control: form.control }) as FormValues
  const [calibration, setCalibration] = useState<Calibration | null>(null)
  const [lastRequest, setLastRequest] = useState<EstimateRequest | null>(null)

  const submit = (v: FormValues, cal: Calibration | null = calibration) => {
    const req = toRequest(v, cal)
    setLastRequest(req)
    estimate.mutate(req)
  }

  const changeCalibration = (c: Calibration | null) => {
    setCalibration(c)
    // Re-run with the new calibration if the form is valid.
    void form.handleSubmit((v) => submit(v, c))()
  }

  return (
    <div className="mx-auto flex min-h-svh max-w-[1440px] flex-col px-4 pb-10 md:px-8">
      <header className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 py-5">
        <div className="flex items-baseline gap-3">
          <h1 className="type-wide text-xl font-bold">ServeCheck</h1>
          <p className="text-sm text-muted-foreground">The cheapest GPU that serves your model fast enough.</p>
        </div>
        <div className="flex items-center gap-3 text-xs text-muted-foreground">
          <PriceSources meta={meta.data} />
          <span>
            Estimates by{' '}
            <a
              className="underline underline-offset-2"
              href={meta.data?.serveroofline.repo}
              target="_blank"
              rel="noreferrer"
            >
              ServeRoofline
            </a>
          </span>
        </div>
      </header>

      <div className="grid flex-1 items-start gap-6 lg:grid-cols-[22rem_minmax(0,1fr)]">
        <aside className="rounded-xl border bg-card p-5 lg:sticky lg:top-5">
          {meta.isError ? (
            <Alert variant="destructive">
              <AlertCircle />
              <AlertTitle>Can't load models and GPUs</AlertTitle>
              <AlertDescription>{(meta.error as Error).message}</AlertDescription>
            </Alert>
          ) : (
            <InputForm form={form} meta={meta.data} pending={estimate.isPending} onSubmit={(v) => submit(v)} />
          )}
        </aside>

        <main className="flex min-w-0 flex-col gap-8 rounded-xl border bg-card p-5 md:p-8">
          <PriceNotice meta={meta.data} />
          {estimate.isError && (
            <Alert variant="destructive">
              <AlertCircle />
              <AlertTitle>No estimate</AlertTitle>
              <AlertDescription>{(estimate.error as Error).message}</AlertDescription>
            </Alert>
          )}

          {estimate.isPending && !estimate.data && <LoadingState />}

          {!estimate.data && !estimate.isPending && !estimate.isError && (
            <EmptyState gpus={meta.data?.gpus.length} providers={meta.data?.providers.length} />
          )}

          {estimate.data && (
            <div className={estimate.isPending ? 'opacity-60 transition-opacity' : undefined}>
              <div className="flex flex-col gap-8">
                <Verdict data={estimate.data} />
                <Suspense fallback={<Skeleton className="h-80 w-full" />}>
                  <CostChart data={estimate.data} />
                </Suspense>
                <ResultsTable data={estimate.data} />
                {lastRequest && <ExportBar request={lastRequest} />}
                <details className="text-sm text-muted-foreground">
                  <summary className="cursor-pointer text-foreground">What these numbers assume</summary>
                  <ul className="mt-2 max-w-[80ch] list-disc space-y-1 pl-5">
                    {estimate.data.assumptions.map((a) => (
                      <li key={a}>{a}</li>
                    ))}
                  </ul>
                </details>
              </div>
            </div>
          )}

          <Separator />
          <CalibrationPanel meta={meta.data} values={values} calibration={calibration} onChange={changeCalibration} />
        </main>
      </div>
    </div>
  )
}

function PriceNotice({ meta }: { meta: Meta | undefined }) {
  if (!meta || meta.providers.length > 0) return null
  if (pricesLoading(meta)) {
    return (
      <Alert>
        <Loader2 className="animate-spin" />
        <AlertTitle>Fetching GPU prices</AlertTitle>
        <AlertDescription>
          ServeCheck is fetching current prices from each provider. Estimates work now; costs appear in a few seconds.
        </AlertDescription>
      </Alert>
    )
  }
  return (
    <Alert variant="destructive">
      <AlertCircle />
      <AlertTitle>No GPU prices</AlertTitle>
      <AlertDescription>
        No provider returned prices, so estimates have no cost. Check your internet connection, then open the price
        sources above and press Refresh prices.
      </AlertDescription>
    </Alert>
  )
}

function EmptyState({ gpus, providers }: { gpus?: number; providers?: number }) {
  return (
    <div className="flex flex-col gap-3 py-6">
      <h2 className="type-wide max-w-[24ch] text-3xl leading-tight font-semibold text-balance">
        Set a latency target, and ServeCheck finds the cheapest GPU that meets it.
      </h2>
      <p className="max-w-[64ch] text-muted-foreground">
        It estimates the time per output token for your model on {gpus ?? 'every'} NVIDIA and AMD GPUs at 1, 2, 4 and 8
        GPUs per server, then prices each setup with on-demand rates from {providers ?? 'several'} providers. Pick a
        model on the left and press Find the cheapest GPU.
      </p>
    </div>
  )
}

function LoadingState() {
  return (
    <div className="flex flex-col gap-4" aria-busy>
      <Skeleton className="h-10 w-2/3" />
      <Skeleton className="h-3 w-full max-w-xl" />
      <Skeleton className="h-16 w-full max-w-2xl" />
      <Skeleton className="h-72 w-full" />
    </div>
  )
}

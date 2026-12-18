import { useRef, useState } from 'react'
import { Upload, X } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Field, FieldDescription, FieldLabel } from '@/components/ui/field'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useCalibration } from '@/lib/api'
import { ms, num } from '@/lib/format'
import type { FormValues } from '@/lib/schema'
import type { Calibration, Meta } from '@/lib/types'

interface Props {
  meta: Meta | undefined
  values: FormValues
  calibration: Calibration | null
  onChange: (c: Calibration | null) => void
}

/** The paper's calibration run: 1k/1k at concurrency 8, lengths drawn between 0.8 and 1.0 of 1k. */
function benchCommand(model: string, tp: number) {
  return [
    `vllm serve ${model} --no-enable-prefix-caching --gpu-memory-utilization 0.9 \\`,
    `  --max-num-seqs 1024 --max-num-batched-tokens 8192 --tensor-parallel-size ${tp}`,
    '',
    `vllm bench serve --model ${model} --dataset-name random --ignore-eos \\`,
    '  --random-input-len 922 --random-output-len 922 --random-range-ratio 0.111 \\',
    '  --max-concurrency 8 --num-prompts 72 --save-result --result-filename run.json',
  ].join('\n')
}

export function CalibrationPanel({ meta, values, calibration, onChange }: Props) {
  const [gpu, setGpu] = useState('h100')
  const [gpus, setGpus] = useState('1')
  const fileRef = useRef<HTMLInputElement>(null)
  const mutation = useCalibration()
  const modelName = values.modelSource === 'upload' ? 'MODEL' : values.repo || 'MODEL'

  async function upload(file: File) {
    try {
      const cal = await mutation.mutateAsync({
        file,
        gpu,
        gpus: Number(gpus),
        isl: 1024,
        osl: 1024,
        engine: values.engine,
        precision: values.precision === 'auto' ? null : values.precision,
        repo: values.modelSource === 'repo' ? values.repo : undefined,
        config: values.modelSource === 'upload' && values.config ? values.config : undefined,
      })
      onChange(cal)
      toast.success(`Calibrated ${cal.gpus}× ${cal.gpu_name}`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  return (
    <section aria-labelledby="calibrate-title" className="flex flex-col gap-4">
      <div>
        <h3 id="calibrate-title" className="font-medium">
          Calibrate with one benchmark run
        </h3>
        <p className="mt-1 max-w-[72ch] text-sm text-muted-foreground">
          Uncalibrated estimates are typically off by 10–15%. One short run on the GPU you plan to rent rescales the
          estimate for that exact setup; in the paper this brought the median error under 7% on every NVIDIA test. AMD
          stays around 22%.
        </p>
      </div>

      {calibration ? (
        <div className="nums flex flex-wrap items-center gap-x-6 gap-y-2 rounded-md border border-pass/40 bg-pass/6 px-4 py-3 text-sm">
          <span className="font-medium">
            Calibrated on {calibration.gpus}× {calibration.gpu_name} for {calibration.model}
          </span>
          <span>
            Measured {ms(calibration.measured_ms, 2)}, roofline {ms(calibration.roofline_ms, 2)}, factor ×
            {num(calibration.factor, 2)}
          </span>
          <Button variant="ghost" size="sm" className="ml-auto" onClick={() => onChange(null)}>
            <X /> Remove calibration
          </Button>
        </div>
      ) : null}
      {calibration && calibration.factor > 3 && (
        <p className="text-sm text-miss">
          The run is {num(calibration.factor, 1)} times slower than the roofline bound. That usually means different
          settings from the command below (prefix caching, lengths, concurrency, or a busy GPU). Check the run before
          trusting the calibrated estimate.
        </p>
      )}

      <div className="grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,16rem)]">
        <div className="flex flex-col gap-2">
          <p className="text-sm">
            Serve the model, then run the benchmark from another shell. It writes <code>run.json</code>.
          </p>
          <pre className="overflow-x-auto rounded-md bg-foreground p-3 text-xs leading-relaxed text-background">
            <code>{benchCommand(modelName, Number(gpus))}</code>
          </pre>
        </div>
        <div className="flex flex-col gap-3">
          <Field>
            <FieldLabel htmlFor="cal-gpu">GPU it ran on</FieldLabel>
            <Select value={gpu} onValueChange={setGpu}>
              <SelectTrigger id="cal-gpu" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(meta?.gpus ?? []).map((g) => (
                  <SelectItem key={g.gpu_key} value={g.gpu_key}>
                    {g.gpu_name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field>
            <FieldLabel htmlFor="cal-gpus">GPU count</FieldLabel>
            <Select value={gpus} onValueChange={setGpus}>
              <SelectTrigger id="cal-gpus" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(meta?.gpu_counts ?? [1, 2, 4, 8]).map((n) => (
                  <SelectItem key={n} value={String(n)}>
                    {n}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <FieldDescription>Same model and weights as the form.</FieldDescription>
          </Field>
          <Button variant="outline" disabled={mutation.isPending} onClick={() => fileRef.current?.click()}>
            <Upload /> {mutation.isPending ? 'Reading run…' : 'Upload run.json'}
          </Button>
          <input
            ref={fileRef}
            type="file"
            accept="application/json,.json"
            className="sr-only"
            tabIndex={-1}
            onChange={(e) => {
              const f = e.target.files?.[0]
              e.target.value = ''
              if (f) void upload(f)
            }}
          />
        </div>
      </div>
    </section>
  )
}

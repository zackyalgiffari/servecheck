import { useRef, useState } from 'react'
import { Controller, type UseFormReturn } from 'react-hook-form'
import { Check, ChevronsUpDown, FileJson, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from '@/components/ui/command'
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { num, tokPerSec } from '@/lib/format'
import type { FormValues } from '@/lib/schema'
import type { Meta } from '@/lib/types'
import { cn } from '@/lib/utils'

interface Props {
  form: UseFormReturn<FormValues>
  meta: Meta | undefined
  pending: boolean
  onSubmit: (v: FormValues) => void
}

const numberProps = { type: 'number', inputMode: 'numeric' as const, className: 'nums' }

export function InputForm({ form, meta, pending, onSubmit }: Props) {
  const { control, register, handleSubmit, watch, setValue, formState } = form
  const errors = formState.errors
  const target = watch('targetTpotMs')
  const source = watch('modelSource')
  const configName = watch('configName')

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="flex flex-col gap-6">
      <FieldGroup className="gap-5">
        <Field data-invalid={!!errors.repo || !!errors.config}>
          <FieldLabel htmlFor="repo">Model</FieldLabel>
          {source === 'upload' ? (
            <div className="flex h-9 items-center gap-2 rounded-md border bg-muted/50 px-3 text-sm">
              <FileJson className="size-4 text-muted-foreground" aria-hidden />
              <span className="truncate">{configName}</span>
              <Button
                type="button"
                variant="ghost"
                size="icon-xs"
                className="ml-auto"
                aria-label="Remove the uploaded config"
                onClick={() => {
                  setValue('modelSource', 'repo')
                  setValue('config', null)
                  setValue('configName', '')
                }}
              >
                <X />
              </Button>
            </div>
          ) : (
            <ModelPicker form={form} meta={meta} />
          )}
          <FieldDescription>
            A built-in model, any Hugging Face repo id, or <ConfigUpload form={form} />.
          </FieldDescription>
          <FieldError errors={[errors.repo, errors.config]} />
        </Field>

        <Field data-invalid={!!errors.targetTpotMs}>
          <FieldLabel htmlFor="target">Latency target per token</FieldLabel>
          <div className="relative">
            <Input
              id="target"
              {...numberProps}
              step="any"
              className="nums h-11 pr-12 text-lg font-semibold"
              {...register('targetTpotMs', { valueAsNumber: true })}
            />
            <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground">
              ms
            </span>
          </div>
          <FieldDescription>
            {target > 0 ? (
              <>Each user streams at least {num(tokPerSec(target), 1)} tokens per second.</>
            ) : (
              'Median time per output token (TPOT).'
            )}
          </FieldDescription>
          <FieldError errors={[errors.targetTpotMs]} />
        </Field>

        <Field data-invalid={!!errors.concurrency}>
          <FieldLabel htmlFor="concurrency">Concurrent requests</FieldLabel>
          <Input id="concurrency" {...numberProps} {...register('concurrency', { valueAsNumber: true })} />
          <FieldDescription>Requests the server decodes at once, like a batch size.</FieldDescription>
          <FieldError errors={[errors.concurrency]} />
        </Field>

        <div className="grid grid-cols-2 gap-3">
          <Field data-invalid={!!errors.isl}>
            <FieldLabel htmlFor="isl">Prompt tokens</FieldLabel>
            <Input id="isl" {...numberProps} {...register('isl', { valueAsNumber: true })} />
            <FieldError errors={[errors.isl]} />
          </Field>
          <Field data-invalid={!!errors.osl}>
            <FieldLabel htmlFor="osl">Output tokens</FieldLabel>
            <Input id="osl" {...numberProps} {...register('osl', { valueAsNumber: true })} />
            <FieldError errors={[errors.osl]} />
          </Field>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <Field>
            <FieldLabel htmlFor="precision">Weights</FieldLabel>
            <Controller
              control={control}
              name="precision"
              render={({ field }) => (
                <Select value={field.value} onValueChange={field.onChange}>
                  <SelectTrigger id="precision" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="auto">As in checkpoint</SelectItem>
                    <SelectItem value="bf16">BF16</SelectItem>
                    <SelectItem value="fp8">FP8</SelectItem>
                  </SelectContent>
                </Select>
              )}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="engine">Engine</FieldLabel>
            <Controller
              control={control}
              name="engine"
              render={({ field }) => (
                <Select value={field.value} onValueChange={field.onChange}>
                  <SelectTrigger id="engine" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="vllm">vLLM</SelectItem>
                    <SelectItem value="sglang">SGLang</SelectItem>
                  </SelectContent>
                </Select>
              )}
            />
          </Field>
        </div>

        <Field data-invalid={!!errors.gpuCounts}>
          <FieldLabel>GPUs per server</FieldLabel>
          <Controller
            control={control}
            name="gpuCounts"
            render={({ field }) => (
              <ToggleGroup
                type="multiple"
                variant="outline"
                className="w-full"
                value={field.value.map(String)}
                onValueChange={(v: string[]) => field.onChange(v.map(Number))}
              >
                {(meta?.gpu_counts ?? [1, 2, 4, 8]).map((n) => (
                  <ToggleGroupItem
                    key={n}
                    value={String(n)}
                    className={cn(
                      'nums flex-1',
                      // The preset marks "on" with both aria-pressed and data-state; override both.
                      'aria-pressed:border-primary aria-pressed:bg-primary aria-pressed:text-primary-foreground',
                      'data-[state=on]:border-primary data-[state=on]:bg-primary data-[state=on]:text-primary-foreground',
                      'data-[state=on]:hover:bg-primary/90',
                    )}
                    aria-label={`${n} GPUs`}
                  >
                    {n}
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
            )}
          />
          <FieldDescription>Tensor parallelism on one node.</FieldDescription>
          <FieldError errors={[errors.gpuCounts]} />
        </Field>

        <Field>
          <FieldLabel>Providers</FieldLabel>
          <ProviderPicker form={form} providers={meta?.providers ?? []} />
        </Field>

        <Controller
          control={control}
          name="conservative"
          render={({ field }) => (
            <Field orientation="horizontal">
              <Switch id="conservative" checked={field.value} onCheckedChange={field.onChange} />
              <div className="grid gap-1">
                <FieldLabel htmlFor="conservative">Leave room for estimate error</FieldLabel>
                <FieldDescription>
                  Adds the paper's median error for each setup before comparing with the target.
                </FieldDescription>
              </div>
            </Field>
          )}
        />
        <Controller
          control={control}
          name="allowEstimatedPrices"
          render={({ field }) => (
            <Field orientation="horizontal">
              <Switch id="allowEstimated" checked={field.value} onCheckedChange={field.onChange} />
              <div className="grid gap-1">
                <FieldLabel htmlFor="allowEstimated">Recommend partial instances</FieldLabel>
                <FieldDescription>
                  Also pick GPU counts no provider rents on their own, priced as a share of a larger machine.
                </FieldDescription>
              </div>
            </Field>
          )}
        />
      </FieldGroup>

      <Button type="submit" size="lg" className="h-11 text-base" disabled={pending}>
        {pending ? 'Estimating…' : 'Find the cheapest GPU'}
      </Button>
    </form>
  )
}

function ModelPicker({ form, meta }: { form: UseFormReturn<FormValues>; meta: Meta | undefined }) {
  const [open, setOpen] = useState(false)
  const repo = form.watch('repo')
  return (
    <div className="flex gap-2">
      <Input id="repo" placeholder="org/model" autoComplete="off" spellCheck={false} {...form.register('repo')} />
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button type="button" variant="outline" className="shrink-0" aria-label="Choose a built-in model">
            Built-in <ChevronsUpDown className="opacity-50" />
          </Button>
        </PopoverTrigger>
        <PopoverContent align="end" className="w-80 p-0">
          <Command>
            <CommandInput placeholder="Search models" />
            <CommandList>
              <CommandEmpty>No built-in model matches.</CommandEmpty>
              <CommandGroup heading="Measured in the paper, work offline">
                {(meta?.models ?? []).map((m) => (
                  <CommandItem
                    key={m.repo}
                    value={m.repo}
                    onSelect={() => {
                      form.setValue('repo', m.repo, { shouldValidate: true })
                      setOpen(false)
                    }}
                  >
                    <Check className={cn('size-4', repo === m.repo ? 'opacity-100' : 'opacity-0')} />
                    <span className="truncate">{m.repo}</span>
                    <span className="ml-auto text-xs text-muted-foreground uppercase">{m.precision}</span>
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
    </div>
  )
}

function ConfigUpload({ form }: { form: UseFormReturn<FormValues> }) {
  const ref = useRef<HTMLInputElement>(null)
  return (
    <>
      <button
        type="button"
        className="underline underline-offset-2 hover:text-foreground"
        onClick={() => ref.current?.click()}
      >
        upload a config.json
      </button>
      <input
        ref={ref}
        type="file"
        accept="application/json,.json"
        className="sr-only"
        tabIndex={-1}
        onChange={async (e) => {
          const file = e.target.files?.[0]
          e.target.value = ''
          if (!file) return
          try {
            const config = JSON.parse(await file.text())
            if (typeof config !== 'object' || config === null || Array.isArray(config)) throw new Error()
            form.setValue('config', config, { shouldValidate: true })
            form.setValue('configName', file.name)
            form.setValue('modelSource', 'upload')
            form.clearErrors('repo')
          } catch {
            form.setError('config', { message: `${file.name} is not a JSON object` })
          }
        }}
      />
    </>
  )
}

function ProviderPicker({ form, providers }: { form: UseFormReturn<FormValues>; providers: string[] }) {
  const selected = form.watch('providers')
  const toggle = (p: string) =>
    form.setValue('providers', selected.includes(p) ? selected.filter((x) => x !== p) : [...selected, p])
  const label =
    selected.length === 0
      ? 'All providers'
      : selected.length <= 2
        ? selected.join(', ')
        : `${selected.length} providers`
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button type="button" variant="outline" className="w-full justify-between font-normal">
          <span className="truncate">{label}</span>
          <ChevronsUpDown className="opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-(--radix-popover-trigger-width) p-0">
        <Command>
          <CommandInput placeholder="Search providers" />
          <CommandList>
            <CommandEmpty>No provider matches.</CommandEmpty>
            <CommandGroup>
              <CommandItem value="__all" onSelect={() => form.setValue('providers', [])}>
                <Check className={cn('size-4', selected.length === 0 ? 'opacity-100' : 'opacity-0')} />
                All providers
              </CommandItem>
              {providers.map((p) => (
                <CommandItem key={p} value={p} onSelect={() => toggle(p)}>
                  <Check className={cn('size-4', selected.includes(p) ? 'opacity-100' : 'opacity-0')} />
                  {p}
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  )
}

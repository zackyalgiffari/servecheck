import { useState } from 'react'
import { Download, Printer } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { downloadReport, type ReportFormat } from '@/lib/api'
import type { EstimateRequest } from '@/lib/types'

export function ExportBar({ request }: { request: EstimateRequest }) {
  const [busy, setBusy] = useState<ReportFormat | null>(null)
  const run = async (f: ReportFormat) => {
    setBusy(f)
    try {
      await downloadReport(request, f)
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(null)
    }
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="mr-1 text-sm text-muted-foreground">Export this recommendation</span>
      <Button variant="outline" size="sm" disabled={busy !== null} onClick={() => run('md')}>
        <Download /> Markdown
      </Button>
      <Button variant="outline" size="sm" disabled={busy !== null} onClick={() => run('csv')}>
        <Download /> CSV
      </Button>
      <Button variant="outline" size="sm" disabled={busy !== null} onClick={() => run('html')}>
        <Printer /> Printable page
      </Button>
    </div>
  )
}

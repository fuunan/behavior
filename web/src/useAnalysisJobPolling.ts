import { useEffect } from 'react'
import { getAnalysisBatch, type AnalysisJob } from './api/analysisBatches'

const ACTIVE_JOB_STATUSES = new Set([
  'queued', 'running', 'tracking', 'analyzing', 'persisting',
])

export function useAnalysisJobPolling({
  job,
  onUpdate,
  intervalMs = 750,
}: {
  job?: AnalysisJob
  onUpdate: (job: AnalysisJob) => void
  intervalMs?: number
}) {
  useEffect(() => {
    if (!job || !ACTIVE_JOB_STATUSES.has(job.status)) return undefined
    let disposed = false

    const refresh = async () => {
      try {
        const batch = await getAnalysisBatch(job.batch_id)
        const nextJob = batch.jobs.find(item => item.id === job.id)
        if (!disposed && nextJob) onUpdate(nextJob)
      } catch {
        // Transient polling failures leave the last known state visible.
      }
    }

    void refresh()
    const timer = window.setInterval(() => void refresh(), intervalMs)
    return () => {
      disposed = true
      window.clearInterval(timer)
    }
  }, [job?.id, job?.batch_id, job?.status, intervalMs, onUpdate])
}

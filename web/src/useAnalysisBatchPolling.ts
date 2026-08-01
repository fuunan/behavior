import { useEffect, useRef } from 'react'
import { getAnalysisBatch, type AnalysisBatch } from './api/analysisBatches'

const TERMINAL_STATUSES = new Set(['completed', 'failed', 'canceled'])

export function useAnalysisBatchPolling({
  batchId,
  onBatch,
  onTerminal,
  onError,
  intervalMs = 500,
}: {
  batchId?: number
  onBatch: (batch: AnalysisBatch) => void
  onTerminal: (batch: AnalysisBatch) => void
  onError?: () => void
  intervalMs?: number
}) {
  const onBatchRef = useRef(onBatch)
  const onTerminalRef = useRef(onTerminal)
  const onErrorRef = useRef(onError)
  onBatchRef.current = onBatch
  onTerminalRef.current = onTerminal
  onErrorRef.current = onError

  useEffect(() => {
    if (!batchId) return undefined
    let disposed = false
    let timer: ReturnType<typeof setTimeout> | undefined

    const poll = async () => {
      try {
        const batch = await getAnalysisBatch(batchId)
        if (disposed) return
        onBatchRef.current(batch)
        if (batch.jobs.length > 0 && batch.jobs.every(job => TERMINAL_STATUSES.has(job.status))) {
          onTerminalRef.current(batch)
          return
        }
      } catch {
        if (!disposed) onErrorRef.current?.()
      }
      if (!disposed) timer = setTimeout(poll, intervalMs)
    }

    void poll()
    return () => {
      disposed = true
      if (timer) clearTimeout(timer)
    }
  }, [batchId, intervalMs])
}

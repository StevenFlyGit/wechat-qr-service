import { useEffect, useState } from 'react'
import { errorMessage, statusCode } from './api'

interface RemoteState<T> {
  load: (signal: AbortSignal) => Promise<T>
  data?: T
  error?: string
  status?: number
}

export function useRemote<T>(load: (signal: AbortSignal) => Promise<T>, enabled = true) {
  const [revision, setRevision] = useState(0)
  const [result, setResult] = useState<RemoteState<T> & { revision: number }>()
  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    load(controller.signal).then(data => {
      if (!controller.signal.aborted) setResult({ load, data, revision })
    }).catch(async error => {
      const message = await errorMessage(error)
      if (!controller.signal.aborted) {
        setResult({ load, error: message, status: statusCode(error), revision })
      }
    })
    return () => controller.abort()
  }, [load, enabled, revision])
  const current = enabled && result?.load === load && result.revision === revision ? result : undefined
  return { ...current, loading: enabled && !current, reload: () => setRevision(value => value + 1) }
}

export function apiErrorMessage(error: unknown, fallback: string): string {
  const candidate = error as {
    response?: { data?: { detail?: unknown } }
    message?: string
  } | undefined
  const detail = candidate?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object' && 'message' in detail) {
    const message = (detail as { message?: unknown }).message
    if (typeof message === 'string') return message
  }
  if (Array.isArray(detail)) {
    const messages = detail
      .map(item => (item && typeof item === 'object' && 'msg' in item
        ? (item as { msg?: unknown }).msg
        : item))
      .filter((item): item is string => typeof item === 'string')
    if (messages.length) return messages.join('; ')
  }
  return candidate?.message || fallback
}

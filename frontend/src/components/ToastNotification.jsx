import { useEffect } from 'react'

export default function ToastNotification({ message, kind = 'success', onDismiss }) {
  useEffect(() => {
    if (!message) return undefined
    const timeout = window.setTimeout(onDismiss, kind === 'error' ? 6500 : 4500)
    return () => window.clearTimeout(timeout)
  }, [message, kind, onDismiss])

  if (!message) return null

  return (
    <div className={`app-toast app-toast-${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      <span>{message}</span>
      <button aria-label="Dismiss notification" onClick={onDismiss} type="button">×</button>
    </div>
  )
}

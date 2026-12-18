import { AlertCircle, CheckCircle2, Loader2, RefreshCw } from 'lucide-react'
import { BACKEND_STATUS } from '../constants/config.js'

const STATUS_META = {
  [BACKEND_STATUS.CONNECTED]: {
    label: 'Connected',
    badgeClass: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  },
  [BACKEND_STATUS.WAKING]: {
    label: 'Waking up free AI server… Please wait.',
    badgeClass: 'border-amber-200 bg-amber-50 text-amber-800',
  },
  [BACKEND_STATUS.UNAVAILABLE]: {
    label: 'Connection unavailable',
    badgeClass: 'border-rose-200 bg-rose-50 text-rose-700',
  },
}

export function BackendStatusBadge({ status, onRetry }) {
  const meta = STATUS_META[status] || STATUS_META[BACKEND_STATUS.UNAVAILABLE]

  return (
    <div className="flex items-center gap-2">
      <div
        className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${meta.badgeClass}`}
        role="status"
        aria-live="polite"
      >
        {status === BACKEND_STATUS.CONNECTED && <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />}
        {status === BACKEND_STATUS.WAKING && (
          <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" />
        )}
        {status === BACKEND_STATUS.UNAVAILABLE && (
          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
        )}
        <span>{meta.label}</span>
      </div>

      {status === BACKEND_STATUS.UNAVAILABLE && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3 w-3" />
          Retry
        </button>
      )}
    </div>
  )
}

import { BookOpen, FileText, PanelRight } from 'lucide-react'
import { BackendStatusBadge } from './BackendStatusBadge.jsx'

export function HeaderBar({
  backendStatus,
  onRetryHealth,
  onOpenDocsDrawer,
  onOpenInspectorDrawer,
  activeDocumentName,
}) {
  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-slate-200 bg-white px-3 sm:px-5">
      <div className="flex min-w-0 items-center gap-2.5">
        <button
          type="button"
          onClick={onOpenDocsDrawer}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 lg:hidden"
          aria-label="Open documents sidebar"
        >
          <FileText className="h-4 w-4 text-indigo-600" />
          <span className="hidden sm:inline">Docs</span>
        </button>

        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <BookOpen className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <h1 className="truncate text-sm font-semibold text-slate-900 sm:text-base">
              DocScholar AI
            </h1>
            <p className="hidden truncate text-xs text-slate-500 sm:block">
              {activeDocumentName
                ? `Active: ${activeDocumentName}`
                : 'Grounded Document Q&A & LaTeX Generator'}
            </p>
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <BackendStatusBadge status={backendStatus} onRetry={onRetryHealth} />

        <button
          type="button"
          onClick={onOpenInspectorDrawer}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 lg:hidden"
          aria-label="Open sources and LaTeX panel"
        >
          <PanelRight className="h-4 w-4 text-indigo-600" />
          <span className="hidden sm:inline">Sources &amp; TeX</span>
        </button>
      </div>
    </header>
  )
}

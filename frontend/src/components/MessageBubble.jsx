import { AlertTriangle, CheckSquare, FileCheck2, HelpCircle, Square } from 'lucide-react'

const STATUS_BADGE = {
  grounded: {
    label: 'Document Grounded',
    className: 'border-emerald-200 bg-emerald-50 text-emerald-700',
    Icon: FileCheck2,
  },
  partial: {
    label: 'Partially Supported',
    className: 'border-amber-200 bg-amber-50 text-amber-800',
    Icon: AlertTriangle,
  },
  not_found: {
    label: 'Not Found in Document',
    className: 'border-slate-200 bg-slate-100 text-slate-700',
    Icon: HelpCircle,
  },
}

// Converts verified [Page N] markers into clickable buttons only when a matching retrieved chunk exists.
function renderAnswerWithCitations(answerText, citations, activeCitationId, onSelectCitation) {
  if (!citations || citations.length === 0) {
    return <span>{answerText}</span>
  }

  const byPage = new Map()
  citations.forEach((cit) => {
    if (!byPage.has(cit.page_number)) {
      byPage.set(cit.page_number, cit)
    }
  })

  const parts = answerText.split(/(\[Page\s+\d+\])/gi)
  return parts.map((part, index) => {
    const match = /^\[Page\s+(\d+)\]$/i.exec(part)
    if (!match) {
      return <span key={index}>{part}</span>
    }

    const pageNum = Number(match[1])
    const matchedCitation = byPage.get(pageNum)
    if (!matchedCitation) {
      return <span key={index}>{part}</span>
    }

    const isSelected = matchedCitation.citation_id === activeCitationId
    return (
      <button
        key={index}
        type="button"
        onClick={() => onSelectCitation(matchedCitation, citations)}
        className={`mx-0.5 inline-flex items-center rounded px-1.5 py-0.5 text-xs font-semibold transition-colors ${
          isSelected
            ? 'bg-indigo-600 text-white'
            : 'bg-indigo-50 text-indigo-700 hover:bg-indigo-100'
        }`}
        title={`Inspect source excerpt from Page ${pageNum}`}
      >
        {part}
      </button>
    )
  })
}

export function MessageBubble({
  qaPair,
  isSelectedForLatex,
  onToggleLatexSelection,
  activeCitationId,
  onSelectCitation,
}) {
  const statusInfo = STATUS_BADGE[qaPair.supported_status] || STATUS_BADGE.grounded
  const StatusIcon = statusInfo.Icon

  return (
    <article className="space-y-2.5 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <span className="text-[11px] font-semibold uppercase tracking-wide text-indigo-600">
            Question
          </span>
          <p className="mt-0.5 text-sm font-medium text-slate-900">{qaPair.question}</p>
        </div>

        <button
          type="button"
          onClick={() => onToggleLatexSelection(qaPair.id)}
          className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg border px-2 py-1 text-xs font-medium transition-colors ${
            isSelectedForLatex
              ? 'border-indigo-300 bg-indigo-50 text-indigo-700'
              : 'border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100'
          }`}
          aria-pressed={isSelectedForLatex}
          title="Select this Q&A pair for LaTeX export"
        >
          {isSelectedForLatex ? (
            <CheckSquare className="h-3.5 w-3.5 text-indigo-600" />
          ) : (
            <Square className="h-3.5 w-3.5 text-slate-400" />
          )}
          <span className="hidden sm:inline">Include in LaTeX</span>
        </button>
      </div>

      <div className="border-t border-slate-100 pt-3">
        <div className="mb-2 flex items-center justify-between gap-2">
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${statusInfo.className}`}
          >
            <StatusIcon className="h-3 w-3" />
            {statusInfo.label}
          </span>
        </div>

        <div className="text-sm leading-relaxed text-slate-700">
          {renderAnswerWithCitations(
            qaPair.answer,
            qaPair.citations,
            activeCitationId,
            onSelectCitation,
          )}
        </div>

        {qaPair.missing_info_note && (
          <div className="mt-3 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/70 p-2.5 text-xs text-amber-900">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-700" />
            <div>
              <span className="font-semibold">Missing / Unverified Evidence: </span>
              <span>{qaPair.missing_info_note}</span>
            </div>
          </div>
        )}

        {qaPair.citations && qaPair.citations.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-2.5">
            <span className="text-[11px] font-medium text-slate-500">Sources:</span>
            {qaPair.citations.map((citation) => {
              const isSelected = citation.citation_id === activeCitationId
              return (
                <button
                  key={citation.citation_id}
                  type="button"
                  onClick={() => onSelectCitation(citation, qaPair.citations)}
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium transition-colors ${
                    isSelected
                      ? 'border-indigo-600 bg-indigo-600 text-white'
                      : 'border-slate-200 bg-slate-50 text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700'
                  }`}
                >
                  Page {citation.page_number}
                </button>
              )
            })}
          </div>
        )}
      </div>
    </article>
  )
}

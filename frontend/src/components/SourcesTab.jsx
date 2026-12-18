import { BookOpenCheck, FileText, Hash } from 'lucide-react'

export function SourcesTab({ activeCitation, siblingCitations, onSelectCitation }) {
  if (!activeCitation) {
    return (
      <div className="flex h-full flex-col items-center justify-center p-6 text-center">
        <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-slate-100 text-slate-500">
          <BookOpenCheck className="h-5 w-5" />
        </div>
        <h3 className="text-sm font-semibold text-slate-800">Inspect Source Citations</h3>
        <p className="mt-1.5 text-xs leading-relaxed text-slate-500">
          Click any <span className="font-semibold text-indigo-600">[Page X]</span> badge inside an
          answer to view the exact retrieved PDF chunk text and metadata.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4 p-4">
      <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-3.5">
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1 rounded-md bg-indigo-600 px-2 py-0.5 text-xs font-semibold text-white">
            Page {activeCitation.page_number}
          </span>
          <span className="inline-flex items-center gap-1 font-mono text-[11px] text-slate-500">
            <Hash className="h-3 w-3" />
            {activeCitation.chunk_id}
          </span>
        </div>

        <div className="mt-2.5 flex items-center gap-1.5 text-xs font-medium text-slate-700">
          <FileText className="h-3.5 w-3.5 shrink-0 text-indigo-600" />
          <span className="truncate" title={activeCitation.document_name}>
            {activeCitation.document_name}
          </span>
        </div>

        <div className="mt-3 rounded-lg border border-slate-200 bg-white p-3">
          <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
            Source Chunk Excerpt
          </p>
          <p className="text-xs leading-relaxed text-slate-700">{activeCitation.snippet}</p>
        </div>
      </div>

      {siblingCitations && siblingCitations.length > 1 && (
        <div className="space-y-2">
          <h4 className="text-xs font-semibold text-slate-700">
            All Citations in This Answer ({siblingCitations.length})
          </h4>
          <div className="space-y-1.5">
            {siblingCitations.map((citation) => {
              const isCurrent = citation.citation_id === activeCitation.citation_id
              return (
                <button
                  key={citation.citation_id}
                  type="button"
                  onClick={() => onSelectCitation(citation, siblingCitations)}
                  className={`w-full rounded-lg border p-2.5 text-left transition-colors ${
                    isCurrent
                      ? 'border-indigo-400 bg-indigo-50/70'
                      : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between text-xs font-medium text-slate-800">
                    <span>Page {citation.page_number}</span>
                    <span className="font-mono text-[10px] text-slate-400">
                      {citation.chunk_id}
                    </span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-[11px] text-slate-500">
                    {citation.snippet}
                  </p>
                </button>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}

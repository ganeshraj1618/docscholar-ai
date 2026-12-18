import { BookOpenCheck, FileCode2, X } from 'lucide-react'
import { LatexExportTab } from './LatexExportTab.jsx'
import { SourcesTab } from './SourcesTab.jsx'

export function RightInspectorPanel({
  activeTab,
  onChangeTab,
  activeCitation,
  siblingCitations,
  onSelectCitation,
  activeDocument,
  messages,
  selectedPairIds,
  onGenerateLatex,
  isGeneratingLatex,
  latexResult,
  latexError,
  isMobileOpen,
  onCloseMobile,
}) {
  return (
    <>
      {isMobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/30 backdrop-blur-[1px] lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 right-0 z-40 flex w-96 max-w-[90vw] flex-col border-l border-slate-200 bg-white transition-transform duration-200 lg:static lg:z-auto lg:w-96 lg:translate-x-0 ${
          isMobileOpen ? 'translate-x-0' : 'translate-x-full'
        }`}
        aria-label="Sources and LaTeX Inspector"
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2.5">
          <div className="grid flex-1 grid-cols-2 gap-1 rounded-lg bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => onChangeTab('sources')}
              className={`inline-flex items-center justify-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold transition-colors ${
                activeTab === 'sources'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <BookOpenCheck className="h-3.5 w-3.5 text-indigo-600" />
              <span>Sources</span>
            </button>

            <button
              type="button"
              onClick={() => onChangeTab('latex')}
              className={`inline-flex items-center justify-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold transition-colors ${
                activeTab === 'latex'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <FileCode2 className="h-3.5 w-3.5 text-indigo-600" />
              <span>LaTeX Export</span>
            </button>
          </div>

          <button
            type="button"
            onClick={onCloseMobile}
            className="ml-2 rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 lg:hidden"
            aria-label="Close inspector panel"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto">
          {activeTab === 'sources' ? (
            <SourcesTab
              activeCitation={activeCitation}
              siblingCitations={siblingCitations}
              onSelectCitation={onSelectCitation}
            />
          ) : (
            <LatexExportTab
              activeDocument={activeDocument}
              messages={messages}
              selectedPairIds={selectedPairIds}
              onGenerateLatex={onGenerateLatex}
              isGeneratingLatex={isGeneratingLatex}
              latexResult={latexResult}
              latexError={latexError}
            />
          )}
        </div>
      </aside>
    </>
  )
}

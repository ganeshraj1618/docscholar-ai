import { useState } from 'react'
import {
  AlertCircle,
  Check,
  Copy,
  Download,
  FileCode2,
  Loader2,
  Sparkles,
} from 'lucide-react'
import { LATEX_TEMPLATES } from '../constants/config.js'

export function LatexExportTab({
  activeDocument,
  messages,
  selectedPairIds,
  onGenerateLatex,
  isGeneratingLatex,
  latexResult,
  latexError,
}) {
  const [templateId, setTemplateId] = useState(LATEX_TEMPLATES[0].id)
  const [exportScope, setExportScope] = useState('all')
  const [copied, setCopied] = useState(false)

  const selectedPairs = messages.filter((pair) => selectedPairIds.includes(pair.id))
  const targetPairs = exportScope === 'selected' ? selectedPairs : messages

  const handleGenerate = () => {
    if (!activeDocument || targetPairs.length === 0 || isGeneratingLatex) return
    onGenerateLatex({
      documentId: activeDocument.document_id,
      documentName: activeDocument.original_name,
      templateId,
      qaPairs: targetPairs,
    })
  }

  const handleCopy = async () => {
    if (!latexResult?.latex_source) return
    try {
      await navigator.clipboard.writeText(latexResult.latex_source)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      // Clipboard API may be blocked in restricted contexts.
    }
  }

  const handleDownload = () => {
    if (!latexResult?.latex_source) return
    const blob = new Blob([latexResult.latex_source], { type: 'application/x-tex;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = latexResult.filename || 'document_export.tex'
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  }

  if (!activeDocument) {
    return (
      <div className="p-6 text-center text-xs text-slate-500">
        Select an active document first to generate a LaTeX export.
      </div>
    )
  }

  return (
    <div className="space-y-4 p-4">
      <div className="space-y-2">
        <label className="block text-xs font-semibold text-slate-800">1. Export Scope</label>
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => setExportScope('all')}
            className={`rounded-lg border px-2.5 py-2 text-left text-xs transition-colors ${
              exportScope === 'all'
                ? 'border-indigo-500 bg-indigo-50 font-semibold text-indigo-700'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            Entire Chat ({messages.length})
          </button>
          <button
            type="button"
            onClick={() => setExportScope('selected')}
            className={`rounded-lg border px-2.5 py-2 text-left text-xs transition-colors ${
              exportScope === 'selected'
                ? 'border-indigo-500 bg-indigo-50 font-semibold text-indigo-700'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            Selected Q&amp;As ({selectedPairs.length})
          </button>
        </div>
      </div>

      <div className="space-y-2">
        <label className="block text-xs font-semibold text-slate-800">2. Academic Template</label>
        <div className="space-y-2">
          {LATEX_TEMPLATES.map((template) => {
            const isSelected = template.id === templateId
            return (
              <button
                key={template.id}
                type="button"
                onClick={() => setTemplateId(template.id)}
                className={`w-full rounded-xl border p-3 text-left transition-colors ${
                  isSelected
                    ? 'border-indigo-500 bg-indigo-50/70'
                    : 'border-slate-200 bg-white hover:border-slate-300'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-900">{template.label}</span>
                  {isSelected && <Check className="h-3.5 w-3.5 text-indigo-600" />}
                </div>
                <p className="mt-1 text-[11px] leading-relaxed text-slate-500">
                  {template.description}
                </p>
              </button>
            )
          })}
        </div>
      </div>

      <button
        type="button"
        disabled={targetPairs.length === 0 || isGeneratingLatex}
        onClick={handleGenerate}
        className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
      >
        {isGeneratingLatex ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : (
          <Sparkles className="h-4 w-4" />
        )}
        <span>
          {targetPairs.length === 0
            ? exportScope === 'selected' && messages.length > 0
              ? 'Select Q&A pairs in chat to export'
              : 'No Q&A pairs available to export'
            : `Generate .tex (${targetPairs.length} Q&A${targetPairs.length === 1 ? '' : 's'})`}
        </span>
      </button>

      {latexError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-700"
        >
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>{latexError}</span>
        </div>
      )}

      {latexResult && (
        <div className="space-y-2.5 rounded-xl border border-slate-200 bg-slate-50 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
              <FileCode2 className="h-4 w-4 text-indigo-600" />
              <span className="truncate">{latexResult.filename}</span>
            </div>
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-700">
              {latexResult.generation_label || 'TeX Preview'}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
              <span>{copied ? 'Copied' : 'Copy Source'}</span>
            </button>
            <button
              type="button"
              onClick={handleDownload}
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" />
              <span>Download .tex</span>
            </button>
          </div>

          <pre className="max-h-72 overflow-auto rounded-lg border border-slate-200 bg-white p-3 font-mono text-[11px] leading-relaxed text-slate-800">
            <code>{latexResult.latex_source}</code>
          </pre>
        </div>
      )}
    </div>
  )
}

import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  CheckCheck,
  FileWarning,
  Loader2,
  MessageSquareText,
  RefreshCw,
  Send,
  Sparkles,
} from 'lucide-react'
import { DOCUMENT_LIMITS } from '../constants/config.js'
import { MessageBubble } from './MessageBubble.jsx'

export function ChatPanel({
  activeDocument,
  messages,
  selectedPairIds,
  onToggleLatexSelection,
  onSelectAllForLatex,
  onClearLatexSelection,
  activeCitationId,
  onSelectCitation,
  onAskQuestion,
  isAsking,
  chatError,
  lastFailedQuestion,
  onRetryLastQuestion,
}) {
  const [questionInput, setQuestionInput] = useState('')
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, isAsking])

  const isMissingOnServer = activeDocument?.status === 'missing_on_server'
  const canSubmit =
    Boolean(activeDocument) &&
    !isMissingOnServer &&
    !isAsking &&
    questionInput.trim().length > 0

  const handleSubmit = (event) => {
    event.preventDefault()
    if (!canSubmit) return
    const trimmed = questionInput.trim()
    setQuestionInput('')
    onAskQuestion(trimmed)
  }

  if (!activeDocument) {
    return (
      <main className="flex flex-1 flex-col items-center justify-center bg-slate-50 p-6 text-center">
        <div className="max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-indigo-50 text-indigo-600">
            <MessageSquareText className="h-5 w-5" />
          </div>
          <h2 className="text-base font-semibold text-slate-900">No Active Document</h2>
          <p className="mt-1.5 text-sm text-slate-600">
            Upload a digital PDF or select an existing document from the left sidebar to begin
            asking grounded questions.
          </p>
        </div>
      </main>
    )
  }

  const starterQuestions = activeDocument.suggested_questions || [
    `What are the main findings in ${activeDocument.original_name}?`,
    'Which claims are supported by experimental evidence?',
  ]

  return (
    <main className="flex min-w-0 flex-1 flex-col bg-slate-50">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-4 py-2.5 sm:px-5">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold text-slate-900">
            {activeDocument.original_name}
          </h2>
          <p className="text-xs text-slate-500">
            {activeDocument.indexed_pages} of {activeDocument.page_count} pages indexed · Strict
            PDF grounding
          </p>
        </div>

        {messages.length > 0 && (
          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-500">{selectedPairIds.length} selected for LaTeX</span>
            <button
              type="button"
              onClick={onSelectAllForLatex}
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 font-medium text-slate-700 hover:bg-slate-100"
            >
              <CheckCheck className="h-3.5 w-3.5 text-indigo-600" />
              Select all
            </button>
            {selectedPairIds.length > 0 && (
              <button
                type="button"
                onClick={onClearLatexSelection}
                className="rounded-md px-2 py-1 font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-700"
              >
                Clear
              </button>
            )}
          </div>
        )}
      </div>

      {activeDocument.skipped_pages && activeDocument.skipped_pages.length > 0 && (
        <div className="flex items-center gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900 sm:px-5">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-700" />
          <span>
            Pages <strong>{activeDocument.skipped_pages.join(', ')}</strong> contained insufficient
            selectable text and were skipped. Answers below cite only the remaining indexed pages.
          </span>
        </div>
      )}

      {isMissingOnServer && (
        <div className="flex items-start gap-2.5 border-b border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800 sm:px-5">
          <FileWarning className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
          <div>
            <p className="font-semibold">Document unavailable on server (restart recovery)</p>
            <p className="mt-0.5">
              Your previous chat history is safely preserved in this browser, and you can still
              export existing answers to LaTeX. Re-upload this PDF in the sidebar to ask new
              questions.
            </p>
          </div>
        </div>
      )}

      <div className="flex-1 overflow-y-auto px-4 py-4 sm:px-6">
        <div className="mx-auto max-w-3xl space-y-4">
          {messages.length === 0 ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-5 text-center shadow-xs sm:p-6">
              <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-indigo-50 text-indigo-600">
                <Sparkles className="h-5 w-5" />
              </div>
              <h3 className="text-sm font-semibold text-slate-900">
                Ask a grounded question about this PDF
              </h3>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                Answers come strictly from retrieved chunks of{' '}
                <span className="font-medium text-slate-800">{activeDocument.original_name}</span>{' '}
                with clickable page citations.
              </p>

              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {starterQuestions.map((sample) => (
                  <button
                    key={sample}
                    type="button"
                    disabled={isAsking || isMissingOnServer}
                    onClick={() => onAskQuestion(sample)}
                    className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50"
                  >
                    {sample}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((qaPair) => (
              <MessageBubble
                key={qaPair.id}
                qaPair={qaPair}
                isSelectedForLatex={selectedPairIds.includes(qaPair.id)}
                onToggleLatexSelection={onToggleLatexSelection}
                activeCitationId={activeCitationId}
                onSelectCitation={onSelectCitation}
              />
            ))
          )}

          {isAsking && (
            <div className="flex items-center gap-2.5 rounded-2xl border border-indigo-100 bg-white p-4 text-xs font-medium text-slate-600 shadow-xs">
              <Loader2 className="h-4 w-4 animate-spin text-indigo-600" />
              <span>Searching document chunks and generating grounded response…</span>
            </div>
          )}

          {chatError && (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800"
            >
              <div className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
                <span>{chatError}</span>
              </div>
              {lastFailedQuestion && !isMissingOnServer && (
                <button
                  type="button"
                  disabled={isAsking}
                  onClick={onRetryLastQuestion}
                  className="inline-flex items-center gap-1 rounded-md border border-rose-300 bg-white px-2.5 py-1 font-medium text-rose-700 hover:bg-rose-100"
                >
                  <RefreshCw className="h-3 w-3" />
                  Retry
                </button>
              )}
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      </div>

      <div className="border-t border-slate-200 bg-white px-4 py-3 sm:px-6">
        <form onSubmit={handleSubmit} className="mx-auto max-w-3xl space-y-1.5">
          <div className="flex items-end gap-2 rounded-xl border border-slate-300 bg-white p-2 focus-within:border-indigo-500 focus-within:ring-2 focus-within:ring-indigo-100">
            <textarea
              rows={2}
              value={questionInput}
              disabled={isAsking || isMissingOnServer}
              onChange={(e) => setQuestionInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  handleSubmit(e)
                }
              }}
              placeholder={
                isMissingOnServer
                  ? 'Re-upload this PDF to continue asking questions…'
                  : 'Ask a question about the active PDF (Enter to send, Shift+Enter for new line)…'
              }
              className="max-h-32 min-h-[42px] flex-1 resize-none bg-transparent px-2 py-1 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none disabled:cursor-not-allowed disabled:text-slate-400"
            />
            <button
              type="submit"
              disabled={!canSubmit}
              className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 text-xs font-medium text-white transition-colors hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              {isAsking ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Send className="h-3.5 w-3.5" />
              )}
              <span>Ask</span>
            </button>
          </div>
          <p className="text-[11px] text-slate-400">
            Uses rolling last {DOCUMENT_LIMITS.rollingHistoryTurns} Q&amp;A turns for follow-ups ·
            Retrieves fresh chunks on every question
          </p>
        </form>
      </div>
    </main>
  )
}

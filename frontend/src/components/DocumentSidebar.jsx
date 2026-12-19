import { useRef, useState } from 'react'
import {
  AlertTriangle,
  FileText,
  Info,
  Loader2,
  ShieldAlert,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react'
import { DOCUMENT_LIMITS, PRIVACY_NOTICE_TEXT } from '../constants/config.js'

function formatMegabytes(bytes) {
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function DocumentSidebar({
  documents,
  activeDocumentId,
  onSelectDocument,
  onUploadFile,
  onDeleteDocument,
  isUploading,
  isDeleting,
  uploadError,
  isMobileOpen,
  onCloseMobile,
}) {
  const fileInputRef = useRef(null)
  const [isDragging, setIsDragging] = useState(false)

  const totalUsedBytes = documents.reduce((sum, doc) => sum + (doc.file_size_bytes || 0), 0)

  const handleFiles = (fileList) => {
    const file = fileList?.[0]
    if (!file || isUploading) return
    onUploadFile(file)
  }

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
        className={`fixed inset-y-0 left-0 z-40 flex w-80 max-w-[85vw] flex-col border-r border-slate-200 bg-white transition-transform duration-200 lg:static lg:z-auto lg:w-76 lg:translate-x-0 ${
          isMobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
        aria-label="Uploaded Documents"
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Documents</h2>
            <p className="text-xs text-slate-500">
              {documents.length}/{DOCUMENT_LIMITS.maxDocsPerSession} PDFs ·{' '}
              {formatMegabytes(totalUsedBytes)}/{DOCUMENT_LIMITS.maxSessionStorageMb} MB
            </p>
          </div>
                      <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 lg:hidden"
            aria-label="Close documents panel"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-3 border-b border-slate-200 p-3.5">
          <div
            onDragOver={(e) => {
              e.preventDefault()
              setIsDragging(true)
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(e) => {
              e.preventDefault()
              setIsDragging(false)
              handleFiles(e.dataTransfer.files)
            }}
            className={`rounded-xl border-2 border-dashed p-3.5 text-center transition-colors ${
              isDragging
                ? 'border-indigo-500 bg-indigo-50/70'
                : 'border-slate-200 bg-slate-50/60 hover:border-indigo-300'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,application/pdf"
              className="hidden"
              onChange={(e) => {
                handleFiles(e.target.files)
                e.target.value = ''
              }}
            />
            <div className="mx-auto mb-2 flex h-9 w-9 items-center justify-center rounded-full bg-indigo-50 text-indigo-600">
              {isUploading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <UploadCloud className="h-4 w-4" />
              )}
            </div>
            <p className="text-xs font-medium text-slate-700">
              {isUploading ? 'Processing PDF…' : 'Drop a PDF here or browse'}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-500">
              Digital PDFs only · Max {DOCUMENT_LIMITS.maxFileSizeMb} MB ·{' '}
              {DOCUMENT_LIMITS.maxPages} pages
            </p>
            <button
              type="button"
              disabled={isUploading}
              onClick={() => fileInputRef.current?.click()}
              className="mt-2.5 inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Choose PDF
            </button>
          </div>

          {uploadError && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-700"
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{uploadError}</span>
            </div>
          )}

          <div className="flex items-start gap-2 rounded-lg border border-amber-200/80 bg-amber-50/80 p-2.5 text-[11px] leading-relaxed text-amber-900">
            <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-700" />
            <span>{PRIVACY_NOTICE_TEXT}</span>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {documents.length === 0 ? (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-center text-xs text-slate-500">
              No PDFs uploaded yet. Upload a digital PDF above to start asking grounded questions.
            </div>
          ) : (
            documents.map((doc) => {
              const isActive = doc.document_id === activeDocumentId
              const isMissing = doc.status === 'missing_on_server'
              const hasSkipped = doc.skipped_pages && doc.skipped_pages.length > 0

              return (
                <div
                  key={doc.document_id}
                  onClick={() => {
                    onSelectDocument(doc.document_id)
                    onCloseMobile()
                  }}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      onSelectDocument(doc.document_id)
                      onCloseMobile()
                    }
                  }}
                  className={`group cursor-pointer rounded-xl border p-3 transition-colors ${
                    isActive
                      ? 'border-indigo-500 bg-indigo-50/60 shadow-xs'
                      : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/70'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex min-w-0 items-start gap-2">
                      <FileText
                        className={`mt-0.5 h-4 w-4 shrink-0 ${
                          isActive ? 'text-indigo-600' : 'text-slate-400'
                        }`}
                      />
                      <div className="min-w-0">
                        <p
                          className="truncate text-xs font-semibold text-slate-900"
                          title={doc.original_name}
                        >
                          {doc.original_name}
                        </p>
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          {doc.page_count} pages · {formatMegabytes(doc.file_size_bytes || 0)}
                        </p>
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        onDeleteDocument(doc.document_id)
                      }}
                      disabled={isDeleting || isUploading}
                      className="rounded p-1 text-slate-400 opacity-75 hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100 disabled:cursor-not-allowed disabled:opacity-40"
                      aria-label={`Remove ${doc.original_name}`}
                      title="Remove document"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  {hasSkipped && (
                    <div className="mt-2 flex items-start gap-1.5 rounded-md border border-amber-200 bg-amber-50 px-2 py-1 text-[11px] text-amber-800">
                      <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                      <span>
                        Skipped low-text page(s): {doc.skipped_pages.join(', ')} (
                        {doc.indexed_pages}/{doc.page_count} indexed)
                      </span>
                    </div>
                  )}

                  {isMissing && (
                    <div className="mt-2 flex items-center gap-1.5 rounded-md border border-rose-200 bg-rose-50 px-2 py-1 text-[11px] text-rose-700">
                      <Info className="h-3 w-3 shrink-0" />
                      <span>Unavailable after restart — re-upload to query</span>
                    </div>
                  )}
                </div>
              )
            })
          )}
        </div>
      </aside>
    </>
  )
}

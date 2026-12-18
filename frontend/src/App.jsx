import { useCallback, useEffect, useState } from 'react'
import { Info } from 'lucide-react'
import { ChatPanel } from './components/ChatPanel.jsx'
import { DocumentSidebar } from './components/DocumentSidebar.jsx'
import { HeaderBar } from './components/HeaderBar.jsx'
import { RightInspectorPanel } from './components/RightInspectorPanel.jsx'
import { BACKEND_STATUS, DOCUMENT_LIMITS } from './constants/config.js'
import { apiClient } from './services/apiClient.js'
import { validatePdfForUx } from './services/pdfValidation.js'
import {
  getOrCreateSessionToken,
  loadChatsFromStorage,
  saveChatsToStorage,
} from './services/sessionService.js'

export default function App() {
  const [sessionToken] = useState(() => getOrCreateSessionToken())
  const [backendStatus, setBackendStatus] = useState(BACKEND_STATUS.WAKING)
  const [apiNotice, setApiNotice] = useState('')

  const [documents, setDocuments] = useState([])
  const [activeDocumentId, setActiveDocumentId] = useState(null)
  const [chatsByDocId, setChatsByDocId] = useState(
    () => loadChatsFromStorage(sessionToken) || apiClient.getInitialChats(),
  )
  const [selectedLatexByDocId, setSelectedLatexByDocId] = useState({})

  const [isUploading, setIsUploading] = useState(false)
  const [uploadError, setUploadError] = useState('')

  const [isAsking, setIsAsking] = useState(false)
  const [chatError, setChatError] = useState('')
  const [lastFailedQuestion, setLastFailedQuestion] = useState('')

  const [rightTab, setRightTab] = useState('sources')
  const [activeCitation, setActiveCitation] = useState(null)
  const [siblingCitations, setSiblingCitations] = useState([])

  const [isGeneratingLatex, setIsGeneratingLatex] = useState(false)
  const [latexResult, setLatexResult] = useState(null)
  const [latexError, setLatexError] = useState('')

  const [isMobileDocsOpen, setIsMobileDocsOpen] = useState(false)
  const [isMobileInspectorOpen, setIsMobileInspectorOpen] = useState(false)

  const checkBackendHealth = useCallback(async () => {
    setBackendStatus(BACKEND_STATUS.WAKING)
    try {
      const result = await apiClient.checkHealth()
      setBackendStatus(result.status || BACKEND_STATUS.CONNECTED)
      setApiNotice(result.notice || '')
    } catch {
      setBackendStatus(BACKEND_STATUS.UNAVAILABLE)
    }
  }, [])

  // Initial non-blocking health check & document load (backendStatus initializes as WAKING).
  useEffect(() => {
    let isMounted = true

    apiClient
      .checkHealth()
      .then((result) => {
        if (!isMounted) return
        setBackendStatus(result.status || BACKEND_STATUS.CONNECTED)
        setApiNotice(result.notice || '')
      })
      .catch(() => {
        if (isMounted) {
          setBackendStatus(BACKEND_STATUS.UNAVAILABLE)
        }
      })

    apiClient
      .listDocuments(sessionToken)
      .then((docs) => {
        if (!isMounted) return
        setDocuments(docs)
        if (docs.length > 0) {
          setActiveDocumentId((prev) => prev || docs[0].document_id)
        }
      })
      .catch(() => {
        // Keep the UI interactive even when the backend is unavailable.
      })

    return () => {
      isMounted = false
    }
  }, [sessionToken])

  // Persist document-specific chat sessions isolated by sessionToken in localStorage.
  useEffect(() => {
    saveChatsToStorage(sessionToken, chatsByDocId)
  }, [sessionToken, chatsByDocId])

  const activeDocument =
    documents.find((doc) => doc.document_id === activeDocumentId) || null
  const activeMessages = activeDocument ? chatsByDocId[activeDocument.document_id] || [] : []
  const selectedPairIds = activeDocument
    ? selectedLatexByDocId[activeDocument.document_id] || []
    : []

  const handleSelectDocument = (documentId) => {
    setActiveDocumentId(documentId)
    setActiveCitation(null)
    setSiblingCitations([])
    setLatexResult(null)
    setLatexError('')
    setChatError('')
    setLastFailedQuestion('')
  }

  const handleUploadFile = async (file) => {
    setUploadError('')
    const uxError = validatePdfForUx(file, documents)
    if (uxError) {
      setUploadError(uxError)
      return
    }

    setIsUploading(true)
    try {
      const uploaded = await apiClient.uploadDocument(file, sessionToken)
      setDocuments((prev) => [
        uploaded,
        ...prev.filter((d) => d.document_id !== uploaded.document_id),
      ])
      setChatsByDocId((prev) => ({
        ...prev,
        [uploaded.document_id]: prev[uploaded.document_id] || [],
      }))
      handleSelectDocument(uploaded.document_id)
    } catch (error) {
      setUploadError(error.message || 'Failed to upload PDF.')
    } finally {
      setIsUploading(false)
    }
  }

  const handleDeleteDocument = async (documentId) => {
    await apiClient.deleteDocument(documentId, sessionToken)
    setDocuments((prev) => {
      const remaining = prev.filter((doc) => doc.document_id !== documentId)
      if (activeDocumentId === documentId) {
        setActiveDocumentId(remaining[0]?.document_id || null)
        setActiveCitation(null)
        setSiblingCitations([])
        setLatexResult(null)
      }
      return remaining
    })
    setChatsByDocId((prev) => {
      const next = { ...prev }
      delete next[documentId]
      return next
    })
    setSelectedLatexByDocId((prev) => {
      const next = { ...prev }
      delete next[documentId]
      return next
    })
  }

  const handleAskQuestion = async (questionText) => {
    if (!activeDocument || isAsking) return
    setChatError('')
    setLastFailedQuestion('')
    setIsAsking(true)

    const currentHistory = (chatsByDocId[activeDocument.document_id] || []).slice(
      -DOCUMENT_LIMITS.rollingHistoryTurns,
    )

    try {
      const qaResponse = await apiClient.askQuestion(
        {
          documentId: activeDocument.document_id,
          question: questionText,
          history: currentHistory,
        },
        sessionToken,
      )

      setChatsByDocId((prev) => ({
        ...prev,
        [activeDocument.document_id]: [
          ...(prev[activeDocument.document_id] || []),
          qaResponse,
        ],
      }))
    } catch (error) {
      if (error.code === 'DOCUMENT_NOT_FOUND_ON_SERVER') {
        setDocuments((prev) =>
          prev.map((doc) =>
            doc.document_id === activeDocument.document_id
              ? { ...doc, status: 'missing_on_server' }
              : doc,
          ),
        )
      }
      setChatError(error.message || 'Could not process your question.')
      setLastFailedQuestion(questionText)
    } finally {
      setIsAsking(false)
    }
  }

  const handleToggleLatexSelection = (pairId) => {
    if (!activeDocument) return
    const docId = activeDocument.document_id
    setSelectedLatexByDocId((prev) => {
      const current = prev[docId] || []
      const exists = current.includes(pairId)
      return {
        ...prev,
        [docId]: exists ? current.filter((id) => id !== pairId) : [...current, pairId],
      }
    })
  }

  const handleSelectAllForLatex = () => {
    if (!activeDocument) return
    setSelectedLatexByDocId((prev) => ({
      ...prev,
      [activeDocument.document_id]: activeMessages.map((msg) => msg.id),
    }))
  }

  const handleClearLatexSelection = () => {
    if (!activeDocument) return
    setSelectedLatexByDocId((prev) => ({
      ...prev,
      [activeDocument.document_id]: [],
    }))
  }

  const handleSelectCitation = (citation, allCitationsForAnswer) => {
    setActiveCitation(citation)
    setSiblingCitations(allCitationsForAnswer || [citation])
    setRightTab('sources')
    setIsMobileInspectorOpen(true)
  }

  const handleGenerateLatex = async (payload) => {
    setLatexError('')
    setIsGeneratingLatex(true)
    try {
      const result = await apiClient.generateLatex(payload, sessionToken)
      setLatexResult(result)
    } catch (error) {
      setLatexError(error.message || 'Failed to generate LaTeX.')
    } finally {
      setIsGeneratingLatex(false)
    }
  }

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-slate-50 text-slate-900">
      <HeaderBar
        backendStatus={backendStatus}
        onRetryHealth={checkBackendHealth}
        onOpenDocsDrawer={() => setIsMobileDocsOpen(true)}
        onOpenInspectorDrawer={() => setIsMobileInspectorOpen(true)}
        activeDocumentName={activeDocument?.original_name}
      />

      {apiNotice && (
        <div className="flex items-center justify-center gap-2 border-b border-indigo-100 bg-indigo-50/70 px-4 py-1.5 text-center text-xs text-indigo-900">
          <Info className="h-3.5 w-3.5 shrink-0 text-indigo-600" />
          <span>{apiNotice}</span>
        </div>
      )}

      <div className="flex min-h-0 flex-1 overflow-hidden">
        <DocumentSidebar
          documents={documents}
          activeDocumentId={activeDocumentId}
          onSelectDocument={handleSelectDocument}
          onUploadFile={handleUploadFile}
          onDeleteDocument={handleDeleteDocument}
          isUploading={isUploading}
          uploadError={uploadError}
          isMobileOpen={isMobileDocsOpen}
          onCloseMobile={() => setIsMobileDocsOpen(false)}
        />

        <ChatPanel
          activeDocument={activeDocument}
          messages={activeMessages}
          selectedPairIds={selectedPairIds}
          onToggleLatexSelection={handleToggleLatexSelection}
          onSelectAllForLatex={handleSelectAllForLatex}
          onClearLatexSelection={handleClearLatexSelection}
          activeCitationId={activeCitation?.citation_id}
          onSelectCitation={handleSelectCitation}
          onAskQuestion={handleAskQuestion}
          isAsking={isAsking}
          chatError={chatError}
          lastFailedQuestion={lastFailedQuestion}
          onRetryLastQuestion={() => handleAskQuestion(lastFailedQuestion)}
        />

        <RightInspectorPanel
          activeTab={rightTab}
          onChangeTab={setRightTab}
          activeCitation={activeCitation}
          siblingCitations={siblingCitations}
          onSelectCitation={handleSelectCitation}
          activeDocument={activeDocument}
          messages={activeMessages}
          selectedPairIds={selectedPairIds}
          onGenerateLatex={handleGenerateLatex}
          isGeneratingLatex={isGeneratingLatex}
          latexResult={latexResult}
          latexError={latexError}
          isMobileOpen={isMobileInspectorOpen}
          onCloseMobile={() => setIsMobileInspectorOpen(false)}
        />
      </div>
    </div>
  )
}

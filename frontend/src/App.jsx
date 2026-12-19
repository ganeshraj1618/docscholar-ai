import { useCallback, useEffect, useRef, useState } from 'react'
import { Info } from 'lucide-react'
import { ChatPanel } from './components/ChatPanel.jsx'
import { DocumentSidebar } from './components/DocumentSidebar.jsx'
import { HeaderBar } from './components/HeaderBar.jsx'
import { BACKEND_STATUS, DOCUMENT_LIMITS } from './constants/config.js'
import { apiClient } from './services/apiClient.js'
import { validatePdfForUx } from './services/pdfValidation.js'
import { getOrCreateSessionToken, loadChatsFromStorage, saveChatsToStorage } from './services/sessionService.js'

export default function App() {
  const [sessionToken] = useState(() => getOrCreateSessionToken())
  const [backendStatus, setBackendStatus] = useState(BACKEND_STATUS.WAKING)
  const [apiNotice, setApiNotice] = useState('')
  const [documents, setDocuments] = useState([])
  const [activeDocumentId, setActiveDocumentId] = useState(null)
  const [chatsByDocId, setChatsByDocId] = useState(() => loadChatsFromStorage(sessionToken) || {})
  const [isUploading, setIsUploading] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const [isDeleting, setIsDeleting] = useState(false)
  const [isAsking, setIsAsking] = useState(false)
  const askingRef = useRef(false)
  const [chatError, setChatError] = useState('')
  const [lastFailedQuestion, setLastFailedQuestion] = useState('')
  const [isMobileDocsOpen, setIsMobileDocsOpen] = useState(false)

  const checkBackendHealth = useCallback(async () => {
    setBackendStatus(BACKEND_STATUS.WAKING)
    try {
      const result = await apiClient.checkHealth()
      setBackendStatus(result.status)
    } catch {
      setBackendStatus(BACKEND_STATUS.UNAVAILABLE)
    }
  }, [])

  useEffect(() => {
    let mounted = true
    apiClient.checkHealth().then((result) => {
      if (mounted) setBackendStatus(result.status)
    }).catch(() => {
      if (mounted) setBackendStatus(BACKEND_STATUS.UNAVAILABLE)
    })
    apiClient.listDocuments(sessionToken).then((docs) => {
      if (!mounted) return
      setDocuments(docs)
      setActiveDocumentId((current) => docs.some((doc) => doc.document_id === current)
        ? current : docs[0]?.document_id || null)
    }).catch((error) => {
      if (mounted) setApiNotice(error.message)
    })
    return () => { mounted = false }
  }, [sessionToken])

  useEffect(() => {
    saveChatsToStorage(sessionToken, chatsByDocId)
  }, [sessionToken, chatsByDocId])

  const activeDocument = documents.find((doc) => doc.document_id === activeDocumentId) || null
  const activeMessages = activeDocument ? chatsByDocId[activeDocument.document_id] || [] : []

  const handleUploadFile = async (file) => {
    if (isUploading) return
    setUploadError('')
    const uxError = validatePdfForUx(file, documents)
    if (uxError) { setUploadError(uxError); return }
    setIsUploading(true)
    try {
      const uploaded = await apiClient.uploadDocument(file, sessionToken)
      setDocuments((current) => [uploaded, ...current.filter((doc) => doc.document_id !== uploaded.document_id)])
      setActiveDocumentId(uploaded.document_id)
      setChatError('')
      setApiNotice('')
    } catch (error) {
      setUploadError(error.message || 'Failed to upload PDF.')
    } finally {
      setIsUploading(false)
    }
  }

  const handleDeleteDocument = async (documentId) => {
    if (isDeleting || isAsking) return
    setIsDeleting(true)
    setUploadError('')
    try {
      await apiClient.deleteDocument(documentId, sessionToken)
      setDocuments((current) => current.filter((doc) => doc.document_id !== documentId))
      setActiveDocumentId((current) => current === documentId
        ? documents.find((doc) => doc.document_id !== documentId)?.document_id || null : current)
      setChatsByDocId((current) => {
        const next = { ...current }
        delete next[documentId]
        return next
      })
    } catch (error) {
      setUploadError(error.message || 'Could not delete document.')
    } finally {
      setIsDeleting(false)
    }
  }

  const handleAskQuestion = async (questionText) => {
    if (!activeDocument || askingRef.current) return
    const documentId = activeDocument.document_id
    askingRef.current = true
    setIsAsking(true)
    setChatError('')
    setLastFailedQuestion('')
    const history = (chatsByDocId[documentId] || []).slice(-DOCUMENT_LIMITS.rollingHistoryTurns)
    try {
      const response = await apiClient.askQuestion({ documentId, question: questionText, history }, sessionToken)
      setChatsByDocId((current) => ({
        ...current,
        [documentId]: [...(current[documentId] || []), response],
      }))
    } catch (error) {
      if (error.status === 404 || error.code === 'DOCUMENT_EXPIRED') {
        setDocuments((current) => current.map((doc) => doc.document_id === documentId
          ? { ...doc, status: 'missing_on_server' } : doc))
      }
      setChatError(error.message || 'Could not process your question.')
      setLastFailedQuestion(questionText)
    } finally {
      askingRef.current = false
      setIsAsking(false)
    }
  }

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-slate-50 text-slate-900">
      <HeaderBar
        backendStatus={backendStatus}
        onRetryHealth={checkBackendHealth}
        onOpenDocsDrawer={() => setIsMobileDocsOpen(true)}
        activeDocumentName={activeDocument?.original_name}
      />
      {apiNotice && (
        <div role="alert" className="flex items-center justify-center gap-2 border-b border-indigo-100 bg-indigo-50/70 px-4 py-1.5 text-center text-xs text-indigo-900">
          <Info className="h-3.5 w-3.5 shrink-0 text-indigo-600" />
          <span>{apiNotice}</span>
        </div>
      )}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <DocumentSidebar
          documents={documents}
          activeDocumentId={activeDocumentId}
          onSelectDocument={(id) => { setActiveDocumentId(id); setChatError(''); setLastFailedQuestion('') }}
          onUploadFile={handleUploadFile}
          onDeleteDocument={handleDeleteDocument}
          isUploading={isUploading}
          isDeleting={isDeleting}
          uploadError={uploadError}
          isMobileOpen={isMobileDocsOpen}
          onCloseMobile={() => setIsMobileDocsOpen(false)}
        />
        <ChatPanel
          activeDocument={activeDocument}
          messages={activeMessages}
          onAskQuestion={handleAskQuestion}
          isAsking={isAsking}
          chatError={chatError}
          lastFailedQuestion={lastFailedQuestion}
          onRetryLastQuestion={() => handleAskQuestion(lastFailedQuestion)}
        />
      </div>
    </div>
  )
}

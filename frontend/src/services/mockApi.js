// Phase 1 mock implementation of the backend API contract.
// Clearly isolated from React components; replaced by httpApi.js in Phase 6 without UI rewrites.

import { BACKEND_STATUS, DOCUMENT_LIMITS } from '../constants/config.js'
import { INITIAL_MOCK_CHATS, INITIAL_MOCK_CHUNKS, INITIAL_MOCK_DOCUMENTS } from './mockData.js'

const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function generateId(prefix) {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}-${crypto.randomUUID()}`
  }
  const bytes = new Uint8Array(8)
  crypto.getRandomValues(bytes)
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  return `${prefix}-${hex}`
}

let mockDocuments = [...INITIAL_MOCK_DOCUMENTS]
const mockChunksByDoc = structuredClone(INITIAL_MOCK_CHUNKS)

function getMockStatusFromUrl() {
  if (typeof window === 'undefined') return BACKEND_STATUS.CONNECTED
  const param = new URLSearchParams(window.location.search).get('mockStatus')
  if (param === BACKEND_STATUS.WAKING || param === BACKEND_STATUS.UNAVAILABLE) {
    return param
  }
  return BACKEND_STATUS.CONNECTED
}

export async function checkHealth() {
  const status = getMockStatusFromUrl()
  await delay(status === BACKEND_STATUS.WAKING ? 700 : 160)

  if (status === BACKEND_STATUS.UNAVAILABLE) {
    return {
      status: BACKEND_STATUS.UNAVAILABLE,
      mode: 'mock',
      notice:
        'Phase 1 Demo Mode: Using simulated PDF data, mock citations, and preview LaTeX output. Backend and Gemini AI are not connected yet.',
    }
  }

  return {
    status,
    mode: 'mock',
    notice:
      'Phase 1 Demo Mode: Using simulated PDF data, mock citations, and preview LaTeX output. Backend and Gemini AI are not connected yet.',
  }
}

export function getInitialChats() {
  return structuredClone(INITIAL_MOCK_CHATS)
}

export async function listDocuments() {
  await delay(100)
  return [...mockDocuments]
}

async function readMagicBytes(file) {
  const headerSlice = file.slice(0, 5)
  const buffer = await headerSlice.arrayBuffer()
  return String.fromCharCode(...new Uint8Array(buffer))
}

export async function uploadDocument(file) {
  await delay(450)

  if (getMockStatusFromUrl() === BACKEND_STATUS.UNAVAILABLE) {
    throw new Error('Mock backend unavailable. Retry once connected.')
  }

  // Simulate backend signature & PDF structure validation checks for Phase 1 UX preview.
  const magic = await readMagicBytes(file)
  if (magic !== '%PDF-') {
    throw new Error('Invalid PDF signature: file header does not start with %PDF-.')
  }

  const lower = file.name.toLowerCase()
  if (lower.includes('locked') || lower.includes('encrypted')) {
    throw new Error('Password-protected PDFs are not supported. Please upload an unlocked PDF.')
  }
  if (lower.includes('scanned')) {
    throw new Error(
      'This PDF appears to be scanned or image-only with no selectable text. OCR is planned for a future version.',
    )
  }
  if (lower.includes('over100') || lower.includes('101')) {
    throw new Error(`PDF exceeds the maximum limit of ${DOCUMENT_LIMITS.maxPages} pages.`)
  }

  const skippedPages = lower.includes('partial') ? [1, 4] : []
  const pageCount = lower.includes('partial') ? 10 : 12
  const docId = generateId('doc')

  const newDoc = {
    document_id: docId,
    original_name: file.name,
    file_size_bytes: file.size,
    page_count: pageCount,
    indexed_pages: pageCount - skippedPages.length,
    skipped_pages: skippedPages,
    status: 'ready',
    uploaded_at: new Date().toISOString(),
    suggested_questions: [
      `Summarize the key concepts covered in ${file.name}.`,
      'What limitations or missing evidence appear in this upload?',
    ],
  }

  mockChunksByDoc[docId] = [
    {
      chunk_id: `${docId}-p2-c1`,
      document_id: docId,
      document_name: file.name,
      page_number: 2,
      keywords: ['summary', 'key', 'concepts', 'architecture', 'overview', 'introduction', 'method'],
      content: `[Simulated Phase 1 Chunk — ${file.name}, Page 2]: Mock excerpt representing introductory concepts and methodology for UI preview before Phase 2 PyMuPDF integration.`,
    },
    {
      chunk_id: `${docId}-p5-c1`,
      document_id: docId,
      document_name: file.name,
      page_number: 5,
      keywords: ['results', 'evaluation', 'limitations', 'future', 'conclusion', 'accuracy'],
      content: `[Simulated Phase 1 Chunk — ${file.name}, Page 5]: Mock excerpt representing evaluation findings and limitations for citation inspection preview.`,
    },
  ]

  mockDocuments = [newDoc, ...mockDocuments]
  return newDoc
}

export async function deleteDocument(documentId) {
  await delay(120)
  mockDocuments = mockDocuments.filter((doc) => doc.document_id !== documentId)
  delete mockChunksByDoc[documentId]
  return { deleted: true, document_id: documentId }
}

function tokenizeQuery(text) {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, ' ')
    .split(/\s+/)
    .filter((word) => word.length > 2)
}

function findRelevantChunks(documentId, question, history) {
  const chunks = mockChunksByDoc[documentId] || []
  const followUpHints = ['that', 'this', 'more', 'explain', 'example', 'second', 'compare', 'why']
  const questionTokens = tokenizeQuery(question)
  const needsHistory =
    questionTokens.some((token) => followUpHints.includes(token)) && history.length > 0

  const recentContextTokens = needsHistory
    ? tokenizeQuery(
      history
        .slice(-DOCUMENT_LIMITS.rollingHistoryTurns)
        .map((item) => item.question)
        .join(' '),
    )
    : []
  const combinedTokens = new Set([...questionTokens, ...recentContextTokens])

  return chunks
    .map((chunk) => {
      const haystack = `${chunk.content.toLowerCase()} ${chunk.keywords.join(' ')}`
      let hits = 0
      combinedTokens.forEach((token) => {
        if (haystack.includes(token)) hits += 1
      })
      return { chunk, hits }
    })
    .filter((item) => item.hits > 0)
    .sort((a, b) => b.hits - a.hits)
    .slice(0, 4)
    .map((item) => item.chunk)
}

export async function askQuestion({ documentId, question, history }) {
  await delay(550)

  if (getMockStatusFromUrl() === BACKEND_STATUS.UNAVAILABLE) {
    throw new Error('Cannot reach backend service. Check status and retry.')
  }

  const doc = mockDocuments.find((item) => item.document_id === documentId)
  if (!doc || doc.status === 'missing_on_server') {
    const err = new Error(
      'This document is no longer available on the server. Re-upload the PDF to ask new questions; your chat history is preserved.',
    )
    err.code = 'DOCUMENT_NOT_FOUND_ON_SERVER'
    throw err
  }

  const lower = question.toLowerCase()
  if (lower.includes('429') || lower.includes('quota')) {
    throw new Error('AI rate limit reached (simulated HTTP 429). Please wait and retry.')
  }

  if (lower.includes('skipped') && doc.skipped_pages.length > 0) {
    return {
      id: generateId('qa'),
      question,
      answer: `Pages ${doc.skipped_pages.join(', ')} of ${doc.original_name} contained insufficient selectable text and were skipped, while the remaining ${doc.indexed_pages} pages were indexed.`,
      supported_status: 'grounded',
      missing_info_note: '',
      citations: [],
      created_at: new Date().toISOString(),
    }
  }

  const matchedChunks = findRelevantChunks(documentId, question, history)
  if (matchedChunks.length === 0) {
    return {
      id: generateId('qa'),
      question,
      answer: 'I could not find this information in the uploaded document.',
      supported_status: 'not_found',
      missing_info_note:
        'No matching text chunks met the retrieval threshold in the active PDF.',
      citations: [],
      created_at: new Date().toISOString(),
    }
  }

  const citations = matchedChunks.map((chunk, idx) => ({
    citation_id: generateId(`cit-${idx}`),
    chunk_id: chunk.chunk_id,
    document_id: chunk.document_id,
    document_name: chunk.document_name,
    page_number: chunk.page_number,
    snippet: chunk.content,
  }))

  const asksUnsupportedSpecifics =
    /gpt[\s-]*5\b/i.test(question) || lower.includes('benchmark') || lower.includes('2030')

  if (asksUnsupportedSpecifics) {
    const supportedSummary = matchedChunks
      .map((chunk) => `${chunk.content} [Page ${chunk.page_number}]`)
      .join(' ')

    return {
      id: generateId('qa'),
      question,
      answer: `Supported by mock document context: ${supportedSummary}`,
      supported_status: 'partial',
      missing_info_note:
        'The uploaded document discusses GPT-family generators and RAG concepts generally, but does not contain specific details, capabilities, or benchmark results for GPT-5 or the unverified parts of your query.',
      citations,
      created_at: new Date().toISOString(),
    }
  }

  const synthesized = matchedChunks
    .map((chunk) => `${chunk.content} [Page ${chunk.page_number}]`)
    .join(' ')

  return {
    id: generateId('qa'),
    question,
    answer: synthesized,
    supported_status: 'grounded',
    missing_info_note: '',
    citations,
    created_at: new Date().toISOString(),
  }
}

export function escapeLatexText(rawText) {
  if (!rawText) return ''
  return rawText
    .replace(/\\/g, '\\textbackslash{}')
    .replace(/\{/g, '\\{')
    .replace(/\}/g, '\\}')
    .replace(/%/g, '\\%')
    .replace(/\$/g, '\\$')
    .replace(/&/g, '\\&')
    .replace(/#/g, '\\#')
    .replace(/_/g, '\\_')
    .replace(/~/g, '\\textasciitilde{}')
    .replace(/\^/g, '\\textasciicircum{}')
}

export async function generateLatex({ documentName, templateId, qaPairs }) {
  await delay(250)

  if (!qaPairs || qaPairs.length === 0) {
    throw new Error('Select at least one Q&A pair before generating LaTeX.')
  }

  const safeDoc = escapeLatexText(documentName)
  const missingEntries = qaPairs.filter(
    (item) => item.supported_status === 'partial' || item.supported_status === 'not_found',
  )

  const qaSections = qaPairs
    .map((pair, index) => {
      const citationList =
        pair.citations && pair.citations.length > 0
          ? pair.citations
            .map((c) => `${escapeLatexText(c.document_name)} (Page ${c.page_number})`)
            .join('; ')
          : 'No document citation available'

      const missingLine = pair.missing_info_note
        ? `\n\\textbf{Missing / Unverified Note:} ${escapeLatexText(pair.missing_info_note)}\n`
        : ''

      return `\\subsection*{Question ${index + 1}: ${escapeLatexText(pair.question)}}
\\textbf{Status:} ${escapeLatexText(pair.supported_status.replace('_', ' ').toUpperCase())} \\\\
\\textbf{Answer:} ${escapeLatexText(pair.answer)} \\\\
\\textbf{Sources:} ${citationList}${missingLine}`
    })
    .join('\n\n')

  const missingSection =
    missingEntries.length > 0
      ? `\\section*{Missing / Unverified Information}
\\begin{itemize}
${missingEntries
        .map(
          (entry) =>
            `  \\item \\textbf{${escapeLatexText(entry.question)}:} ${escapeLatexText(
              entry.missing_info_note || 'Information not found in uploaded document.',
            )}`,
        )
        .join('\n')}
\\end{itemize}`
      : `\\section*{Missing / Unverified Information}
All exported questions were supported by retrieved evidence from ${safeDoc}.`

  const isSummary = templateId === 'structured_summary'
  const titleText = isSummary
    ? `Structured Summary Report: ${safeDoc}`
    : `Q\\&A Study Guide: ${safeDoc}`

  const overviewSection = isSummary
    ? `\\section*{Document Overview \\& Organized Findings}
\\textit{Note: Phase 1 mock preview — structured organization derived deterministically from ${qaPairs.length} Q\\&A pair(s).}

`
    : ''

  const latexSource = `\\documentclass[11pt,a4paper]{article}
\\usepackage[utf8]{inputenc}
\\usepackage[T1]{fontenc}
\\usepackage{geometry}
\\geometry{margin=1in}
\\usepackage{hyperref}

\\title{${titleText}}
\\author{DocScholar AI}
\\date{\\today}

\\begin{document}
\\maketitle

\\noindent\\textbf{Source Document:} ${safeDoc} \\\\
\\textbf{Template:} ${isSummary ? 'Structured Summary Report' : 'Q\\&A Study Guide'}

${overviewSection}\\section*{Questions \\& Answers}
${qaSections}

${missingSection}

\\end{document}
`

  const baseSlug = documentName
    .replace(/\.pdf$/i, '')
    .replace(/[^a-zA-Z0-9_-]+/g, '_')
    .toLowerCase()

  return {
    latex_source: latexSource,
    filename: `${baseSlug}_${isSummary ? 'summary_report' : 'qa_study_guide'}.tex`,
    generation_label: 'Simulated TeX Preview',
  }
}

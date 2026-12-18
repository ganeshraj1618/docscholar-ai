// Application-wide constants and environment configuration.
// Phase 1 runs against mockApi by default; Phase 6 connects httpApi via VITE_API_BASE_URL.

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

export const USE_MOCK_API = import.meta.env.VITE_USE_MOCK !== 'false'

export const DOCUMENT_LIMITS = {
  maxFileSizeMb: 10,
  maxFileSizeBytes: 10 * 1024 * 1024,
  maxPages: 100,
  maxDocsPerSession: 10,
  maxSessionStorageMb: 50,
  maxSessionStorageBytes: 50 * 1024 * 1024,
  rollingHistoryTurns: 4,
}

export const PRIVACY_NOTICE_TEXT =
  'Privacy notice: This is an educational AI demo. Do not upload confidential, sensitive, or personally identifiable documents. Uploaded files may be processed by external AI services.'

export const BACKEND_STATUS = {
  CONNECTED: 'connected',
  WAKING: 'waking',
  UNAVAILABLE: 'unavailable',
}

export const LATEX_TEMPLATES = [
  {
    id: 'qa_study_guide',
    label: 'Q&A Study Guide',
    description:
      'Deterministic Python formatting of selected questions, grounded answers, citations, and evidence gaps.',
  },
  {
    id: 'structured_summary',
    label: 'Structured Summary Report',
    description:
      'Academic report layout with document overview, key takeaways, cited Q&A analysis, and missing information.',
  },
]

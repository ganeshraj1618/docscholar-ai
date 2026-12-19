// Application-wide constants and environment configuration.
// Local FastAPI address can be overridden through VITE_API_BASE_URL.

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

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

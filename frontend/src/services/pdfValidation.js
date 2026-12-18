// Frontend UX pre-validation for PDF selection.
// NOTE: This is strictly for immediate user feedback; real security and file validation
// (magic bytes, streaming size limits, page limits) are enforced independently by the backend in Phase 2.

import { DOCUMENT_LIMITS } from '../constants/config.js'

export function validatePdfForUx(file, existingDocuments) {
  if (!file) {
    return 'Please select a PDF file.'
  }

  const isPdfExtension = file.name.toLowerCase().endsWith('.pdf')
  if (!isPdfExtension) {
    return 'Only PDF (.pdf) files are accepted.'
  }

  if (file.size === 0) {
    return 'The selected file is empty.'
  }

  if (file.size > DOCUMENT_LIMITS.maxFileSizeBytes) {
    return `File exceeds the ${DOCUMENT_LIMITS.maxFileSizeMb} MB limit.`
  }

  if (existingDocuments.length >= DOCUMENT_LIMITS.maxDocsPerSession) {
    return `Session limit reached (maximum ${DOCUMENT_LIMITS.maxDocsPerSession} active PDFs).`
  }

  const currentTotalBytes = existingDocuments.reduce(
    (sum, doc) => sum + (doc.file_size_bytes || 0),
    0,
  )
  if (currentTotalBytes + file.size > DOCUMENT_LIMITS.maxSessionStorageBytes) {
    return `Aggregate session storage limit (${DOCUMENT_LIMITS.maxSessionStorageMb} MB) exceeded.`
  }

  return null
}

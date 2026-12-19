import { API_BASE_URL } from '../constants/config.js'

const baseUrl = API_BASE_URL.replace(/\/+$/, '')

async function request(path, { sessionToken, ...options } = {}) {
  let response
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...options,
      headers: {
        ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
        ...(sessionToken ? { 'X-Session-Token': sessionToken } : {}),
        ...options.headers,
      },
    })
  } catch {
    throw new Error('Cannot reach the backend. Check that FastAPI is running on localhost.')
  }

  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = body?.detail
    const error = new Error(
      detail?.message ||
        (response.status === 429
          ? 'Too many requests. Please wait and retry.'
          : `Request failed (${response.status}).`),
    )
    error.code = detail?.error_code || ''
    error.status = response.status
    throw error
  }
  return body
}

function mapDocument(doc) {
  return {
    ...doc,
    indexed_pages: doc.indexed_pages ?? doc.usable_pages ?? 0,
    skipped_pages: Array.isArray(doc.skipped_pages) ? doc.skipped_pages : (doc.skipped_page_numbers ?? []),
  }
}

export const apiClient = {
  async checkHealth() {
    const result = await request('/health')
    return { status: result.status === 'ok' ? 'connected' : 'unavailable' }
  },
  getInitialChats: () => ({}),
  async listDocuments(sessionToken) {
    const docs = await request('/api/documents', { sessionToken })
    return docs.map(mapDocument)
  },
  async uploadDocument(file, sessionToken) {
    const body = new FormData()
    body.append('file', file)
    return mapDocument(await request('/api/documents/upload', {
      sessionToken, method: 'POST', body,
    }))
  },
  deleteDocument(documentId, sessionToken) {
    return request(`/api/documents/${encodeURIComponent(documentId)}`, {
      sessionToken, method: 'DELETE',
    })
  },
  async askQuestion({ documentId, question, history }, sessionToken) {
    const result = await request('/api/questions/ask', {
      sessionToken,
      method: 'POST',
      body: JSON.stringify({
        document_id: documentId,
        question,
        history: history.map(({ question: priorQuestion, answer }) => ({
          question: priorQuestion.slice(0, 1000),
          answer: answer.slice(0, 2000),
        })),
      }),
    })
    return { id: crypto.randomUUID(), question, answer: result.answer, model: result.model }
  },
}

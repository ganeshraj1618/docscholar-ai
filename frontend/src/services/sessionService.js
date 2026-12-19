// Manages anonymous browser session identity and localStorage chat persistence.
// Kept isolated from React components so state persists across page refreshes cleanly.

const SESSION_TOKEN_KEY = 'docscholar_session_token'
const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

function generateCryptoToken() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }

  // Fallback for older browser contexts without crypto.randomUUID
  const bytes = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

export function getOrCreateSessionToken() {
  try {
    const existing = localStorage.getItem(SESSION_TOKEN_KEY)
    if (existing && UUID_V4.test(existing)) {
      return existing
    }
    const freshToken = generateCryptoToken()
    localStorage.setItem(SESSION_TOKEN_KEY, freshToken)
    return freshToken
  } catch {
    return generateCryptoToken()
  }
}

function chatsStorageKey(sessionToken) {
  return `docscholar_chats_${sessionToken}`
}

export function loadChatsFromStorage(sessionToken) {
  try {
    const raw = localStorage.getItem(chatsStorageKey(sessionToken))
    if (!raw) return null
    const parsed = JSON.parse(raw)
    return typeof parsed === 'object' && parsed !== null ? parsed : null
  } catch {
    return null
  }
}

export function saveChatsToStorage(sessionToken, chatsByDocumentId) {
  try {
    localStorage.setItem(
      chatsStorageKey(sessionToken),
      JSON.stringify(chatsByDocumentId),
    )
  } catch {
    // Ignore quota errors in private browsing modes without crashing the UI.
  }
}

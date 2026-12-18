// Consistent API client interface consumed by React components.
// Keeps UI components completely independent of whether mockApi or Phase 6 httpApi is active.

import { USE_MOCK_API } from '../constants/config.js'
import * as mockApi from './mockApi.js'

// Phase 6 will add httpApi.js and switch this binding when USE_MOCK_API is false.
const activeApi = USE_MOCK_API ? mockApi : mockApi

export const apiClient = {
  checkHealth: () => activeApi.checkHealth(),
  getInitialChats: () => activeApi.getInitialChats(),
  listDocuments: (sessionToken) => activeApi.listDocuments(sessionToken),
  uploadDocument: (file, sessionToken) => activeApi.uploadDocument(file, sessionToken),
  deleteDocument: (documentId, sessionToken) =>
    activeApi.deleteDocument(documentId, sessionToken),
  askQuestion: (payload, sessionToken) => activeApi.askQuestion(payload, sessionToken),
  generateLatex: (payload, sessionToken) => activeApi.generateLatex(payload, sessionToken),
}

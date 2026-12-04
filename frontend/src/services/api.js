
const API_BASE_URL = 'http://127.0.0.1:8000'

export async function apiRequest(endpoint, options = {}) {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
    ...options,
  })

  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    throw new Error(error.detail || `API Error: ${response.status}`)
  }

  return response.json()
}

export const chatAPI = {
  getSessions: (params = {}) => {
  const filteredParams = Object.fromEntries(
    Object.entries(params).filter(
      ([, value]) => value !== undefined && value !== null && value !== ''
    )
  )

  const query = new URLSearchParams(filteredParams)

  return apiRequest(`/chat/sessions?${query.toString()}`)
},

  getSession: (sessionId) =>
    apiRequest(`/chat/sessions/${sessionId}`),

  sendMessage: (message, sessionId = null) =>
    apiRequest('/chat', {
      method: 'POST',
      body: JSON.stringify({
        message,
        session_id: sessionId,
      }),
    }),

  deleteSession: (sessionId) =>
    apiRequest(`/chat/sessions/${sessionId}`, {
      method: 'DELETE',
    }),

  renameSession: (sessionId, title) =>
    apiRequest(`/chat/sessions/${sessionId}/rename`, {
      method: 'PATCH',
      body: JSON.stringify({ title }),
    }),
}


import { useState } from 'react'
import { chatAPI } from '../services/api'

export function useChatSend() {
  const [sending, setSending] = useState(false)
  const [sendError, setSendError] = useState(null)

  const sendMessage = async (message, sessionId = null) => {
    try {
      setSending(true)
      setSendError(null)

      const response = await chatAPI.sendMessage(message, sessionId)

      return response
    } catch (error) {
      setSendError(error.message)
      throw error
    } finally {
      setSending(false)
    }
  }

  return {
    sendMessage,
    sending,
    sendError
  }
}

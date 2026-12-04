
import { useState, useEffect, useCallback } from 'react'
import { chatAPI } from '../services/api'

export function useChatMessages(sessionId) {
  const [messages, setMessages] = useState([])
  const [loadingMessages, setLoadingMessages] = useState(false)
  const [messageError, setMessageError] = useState(null)

  const refreshMessages = useCallback(async () => {
    if (!sessionId) {
      setMessages([])
      return
    }

    try {
      setLoadingMessages(true)
      setMessageError(null)

      const data = await chatAPI.getSession(sessionId)

      setMessages(data.messages || [])
    } catch (error) {
      setMessageError(error.message)
    } finally {
      setLoadingMessages(false)
    }
  }, [sessionId])

  useEffect(() => {
    refreshMessages()
  }, [refreshMessages])

  return {
    messages,
    loadingMessages,
    messageError,
    setMessages,
    refreshMessages
  }
}

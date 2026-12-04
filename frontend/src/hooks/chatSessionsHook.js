
import { useState, useEffect, useCallback } from 'react'
import { chatAPI } from '../services/api'

export function useChatSessions(search = '') {
  const [sessions, setSessions] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const fetchSessions = useCallback(async () => {
    try {
      setLoading(true)
      setError(null)

      const data = await chatAPI.getSessions({
        page: 1,
        page_size: 50,
        sort_by: 'updated_at',
        sort_order: 'DESC',
        search: search || undefined,
      })

      setSessions(data.sessions || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [search])

  useEffect(() => {
    fetchSessions()
  }, [fetchSessions])

  return {
    sessions,
    loading,
    error,
    refreshSessions: fetchSessions,
  }
}

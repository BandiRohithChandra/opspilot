
import { useState } from 'react'
import {
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Search,
  Settings,
  MessageSquare,
  Sparkles,
  ChevronDown,
  Database
} from 'lucide-react'

import './styles/app.css'
import { useChatSessions } from './hooks/chatSessionsHook'
import { useChatMessages } from './hooks/chatMessagesHook'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Send, Loader2 } from 'lucide-react'
import { useChatSend } from './hooks/chatSendHook'



function App() {
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedSessionId, setSelectedSessionId] = useState(null)
  const [inputMessage, setInputMessage] = useState('')

  const {
    sendMessage,
    sending,
    sendError
  } = useChatSend()

  const {
  messages,
  loadingMessages,
  messageError,
  refreshMessages
} = useChatMessages(selectedSessionId)

  const {
    sessions,
    loading,
    error,
    refreshSessions
  } = useChatSessions(searchQuery)


  const handleSendMessage = async (textOverride) => {
  const message = (
    typeof textOverride === 'string' ? textOverride : inputMessage
  ).trim()

  if (!message || sending) return

  try {
    setInputMessage('')

    const response = await sendMessage(
      message,
      selectedSessionId
    )

    if (response.session_id && response.session_id !== selectedSessionId) {
      setSelectedSessionId(response.session_id)
    } else {
      await refreshMessages()
    }

    await refreshSessions()

  } catch (error) {
    setInputMessage(message)
    console.error('Message sending failed:', error)
  }
}



  return (
    <div className="app-container">

      {/* Sidebar */}
      <aside className={`sidebar ${sidebarOpen ? '' : 'sidebar-closed'}`}>

        {/* Brand */}
        <div className="sidebar-header">
          <div className="brand">
            <div className="brand-icon">
              <Sparkles size={21} />
            </div>

            <div>
              <h2>OpsPilot</h2>
              <span>AI Operations Assistant</span>
            </div>
          </div>
        </div>

        {/* Sidebar Actions */}
        <div className="sidebar-actions">

          <button
  className="new-chat-button"
  onClick={() => {
    setSelectedSessionId(null)
    setInputMessage('')
  }}
>
            <Plus size={17} />
            <span>New conversation</span>
          </button>

          <div className="sidebar-search">
            <Search size={17} />

            <input
              type="text"
              placeholder="Search conversations..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />

            {searchQuery && (
              <button
                className="clear-search"
                onClick={() => setSearchQuery('')}
                aria-label="Clear search"
              >
                ×
              </button>
            )}
          </div>

        </div>

        {/* Conversation History */}
        <div className="chat-history">

          <p className="section-label">CONVERSATIONS</p>

          {loading && (
            <p className="history-message">
              Loading conversations...
            </p>
          )}

          {error && (
            <div className="history-error">
              <p>{error}</p>

              <button onClick={refreshSessions}>
                Retry
              </button>
            </div>
          )}

          {!loading && !error && sessions.length === 0 && (
            <p className="history-message">
              {searchQuery
                ? 'No matching conversations found.'
                : 'No conversations yet. Start a new chat!'
              }
            </p>
          )}

          {!loading && !error && sessions.map((session) => (
            <button
                className={`history-item ${
                  selectedSessionId === session.session_id ? 'active' : ''
                }`}
                key={session.session_id}
                title={session.title}
                type="button"
                onClick={() => setSelectedSessionId(session.session_id)}
              >
              <MessageSquare size={16} />

              <span>{session.title}</span>
            </button>
          ))}

        </div>

        {/* Sidebar Footer */}
        <div className="sidebar-footer">

          <button className="settings-button">
            <Settings size={17} />
            <span>Settings</span>
          </button>

          <div className="user-profile">
            <div className="user-avatar">R</div>

            <div className="user-info">
              <strong>Workspace Admin</strong>
              <span>Personal workspace</span>
            </div>

            <ChevronDown size={16} />
          </div>

        </div>

      </aside>

      {/* Main Workspace */}
      <main className="main-content">

        {/* Top Navigation */}
        <header className="topbar">

          <button
            className="icon-button"
            onClick={() => setSidebarOpen(!sidebarOpen)}
            aria-label="Toggle sidebar"
          >
            {sidebarOpen
              ? <PanelLeftClose size={19} />
              : <PanelLeftOpen size={19} />
            }
          </button>

          <div className="breadcrumb">
            <span>Workspace</span>
            <span className="breadcrumb-divider">/</span>
            <strong>AI Assistant</strong>
          </div>

          <div className="topbar-status">
            <span className="status-dot"></span>
            ERP Connected
            <Database size={15} />
          </div>

        </header>

        {/* Welcome Workspace */}
        
        <section className="chat-workspace">

          {!selectedSessionId ? (
            <div className="welcome-content">

              <div className="welcome-icon">
                <Sparkles size={30} />
              </div>

              <span className="welcome-tag">
                YOUR AI OPERATIONS PARTNER
              </span>

              <h1>
                Intelligence for your
                <span> entire operation.</span>
              </h1>

              <p>
                Ask questions about your ERP inventory, identify stock
                shortages, and turn operational data into actionable insights.
              </p>

              <div className="suggestion-grid">

                <button
                  className="suggestion-card"
                  type="button"
                  onClick={() => handleSendMessage('Give me an overall inventory summary')}
                >
                  <Database size={19} />
                  <strong>Inventory overview</strong>
                  <span>Get a summary of current stock levels</span>
                </button>

                <button
                    className="suggestion-card"
                    type="button"
                    onClick={() => handleSendMessage('Which items will still be short after incoming stock arrives? Show the top 5.')}
                  >
                  <Search size={19} />
                  <strong>Find stock shortages</strong>
                  <span>Identify items that need attention</span>
                </button>

              </div>
            </div>
          ) : (
            <div className="messages-container">

              {loadingMessages && (
                <p className="history-message">Loading messages...</p>
              )}

              {messageError && (
                <p className="history-error">{messageError}</p>
              )}

              {!loadingMessages && !messageError && messages.length === 0 && (
                <p className="history-message">
                  No messages in this conversation.
                </p>
              )}

              {!loadingMessages && messages.map((message, index) => (
                <div
                  key={index}
                  className={`message-row ${
                    message.role === 'user' ? 'user-message' : 'assistant-message'
                  }`}
                >
                  <div className="message-avatar">
                    {message.role === 'user' ? 'R' : <Sparkles size={17} />}
                  </div>

                  <div className="message-content">
                    <span className="message-author">
                      {message.role === 'user' ? 'You' : 'OpsPilot AI'}
                    </span>

                    <div className="message-text">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>
                        {message.message}
                      </ReactMarkdown>
                    </div>
                  </div>
                </div>
              ))}

            </div>
          
  )}

  {/* Message Composer */}
  <div className="composer-wrapper">

    {sendError && (
      <p className="composer-error">{sendError}</p>
    )}

    <div className="message-composer">

      <textarea
        value={inputMessage}
        onChange={(e) => setInputMessage(e.target.value)}
        placeholder="Ask OpsPilot about your inventory..."
        rows={1}
        disabled={sending}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault()
            handleSendMessage()
          }
        }}
      />

      <button
        className="send-button"
        onClick={handleSendMessage}
        disabled={!inputMessage.trim() || sending}
        aria-label="Send message"
      >
        {sending
          ? <Loader2 size={19} className="spin" />
          : <Send size={19} />
        }
      </button>

    </div>

    <p className="composer-disclaimer">
      OpsPilot AI can make mistakes. Verify important inventory decisions.
    </p>

  </div>

</section>



      </main>

    </div>
  )
}

export default App

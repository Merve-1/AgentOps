
import { useEffect, useState } from 'react'
import './App.css'

interface AgentResponse {
  answer: string
  steps: number
  blocked: boolean
  tools_used: string[]
}

interface Message {
  role: 'user' | 'assistant'
  content: string
  details?: AgentResponse
}

// crypto.randomUUID() only exists on HTTPS/localhost; plain-HTTP LAN access needs a fallback
function newSessionId(): string {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  return Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('')
}

function App() {
  const [messages, setMessages] = useState<Message[]>([
    {
      role: 'assistant',
      content: "Hello! I'm your AgentOps assistant. What would you like me to do?"
    }
  ])

  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [health, setHealth] = useState('Checking...')
  const [ready, setReady] = useState('Checking...')
  const [sessionId] = useState(newSessionId)

  useEffect(() => {
    async function checkService() {
      try {
        const [healthRes, readyRes] = await Promise.all([
          fetch('/api/healthz'),
          fetch('/api/readyz')
        ])

        setHealth(healthRes.ok ? 'Online' : 'Unavailable')
        setReady(readyRes.ok ? 'Ready' : 'Unavailable')
      } catch {
        setHealth('Offline')
        setReady('Unavailable')
      }
    }

    checkService()
  }, [])

  async function sendMessage(e: React.FormEvent) {
    e.preventDefault()

    const message = input.trim()
    if (!message || loading) return

    setMessages(prev => [
      ...prev,
      { role: 'user', content: message }
    ])

    setInput('')
    setLoading(true)

    try {
      const response = await fetch('/api/v1/agent/run', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          input: message,
          session_id: sessionId
        })
      })

      if (!response.ok) {
        const error = await response.json().catch(() => ({}))
        throw new Error(
          error.detail || `Request failed: ${response.status}`
        )
      }

      const result: AgentResponse = await response.json()

      setMessages(prev => [
        ...prev,
        {
          role: 'assistant',
          content: result.answer,
          details: result
        }
      ])
    } catch (error) {
      setMessages(prev => [
        ...prev,
        {
          role: 'assistant',
          content: error instanceof Error
            ? error.message
            : 'Something went wrong.'
        }
      ])
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">A</div>
          <span>AgentOps</span>
        </div>

        <p className="nav-label">WORKSPACE</p>

        <button className="nav-item active">
          ◈ &nbsp; AI Playground
        </button>

        <button className="nav-item" disabled>
          ◷ &nbsp; Execution History
        </button>

        <button className="nav-item" disabled>
          ◉ &nbsp; Monitoring
        </button>

        <div className="sidebar-bottom">
          <div className="profile">
            <div className="avatar">AI</div>
            <div>
              <strong>AgentOps</strong>
              <small>Local environment</small>
            </div>
          </div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <span className="breadcrumb">Workspace / </span>
            <strong>AI Playground</strong>
          </div>

          <div className="status">
            <span className="status-dot" />
            {health}
          </div>
        </header>

        <section className="workspace">
          <div className="heading">
            <span className="eyebrow">AGENT INTERFACE</span>
            <h1>Meet your AI Agent.</h1>
            <p>
              Send a task and let your agent handle the execution.
            </p>
          </div>

          <div className="service-info">
            <div>
              <small>API STATUS</small>
              <strong>{health}</strong>
            </div>
            <div>
              <small>AGENT STATUS</small>
              <strong>{ready}</strong>
            </div>
            <div>
              <small>SESSION</small>
              <strong>{sessionId.slice(0, 8)}</strong>
            </div>
          </div>

          <div className="chat-panel">
            <div className="chat-header">
              <div className="avatar">AI</div>
              <div>
                <strong>Agent Assistant</strong>
                <small>Powered by AgentOps</small>
              </div>
              <span className="online-tag">● Active</span>
            </div>

            <div className="messages">
              {messages.map((message, index) => (
                <div
                  key={index}
                  className={`message ${message.role}`}
                >
                  <div className="message-avatar">
                    {message.role === 'assistant' ? 'AI' : 'YOU'}
                  </div>

                  <div className="message-content">
                    <div className="message-name">
                      {message.role === 'assistant' ? 'Agent' : 'You'}
                    </div>

                    <div className="message-text">
                      {message.content}
                    </div>

                    {message.details && (
                      <div className="execution-details">
                        <div>
                          <span>Execution steps</span>
                          <strong>{message.details.steps}</strong>
                        </div>

                        <div>
                          <span>Blocked</span>
                          <strong>
                            {message.details.blocked ? 'Yes' : 'No'}
                          </strong>
                        </div>

                        <div>
                          <span>Tools used</span>
                          <strong>
                            {message.details.tools_used.length
                              ? message.details.tools_used.join(', ')
                              : 'None'}
                          </strong>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              ))}

              {loading && (
                <div className="loading">
                  <span />
                  <span />
                  <span />
                  Agent is thinking...
                </div>
              )}
            </div>

            <form className="chat-input" onSubmit={sendMessage}>
              <input
                value={input}
                onChange={e => setInput(e.target.value)}
                placeholder="Ask your agent to do something..."
                disabled={loading}
              />

              <button type="submit" disabled={loading || !input.trim()}>
                {loading ? 'Running...' : 'Send ↗'}
              </button>
            </form>

            <div className="input-hint">
              Your requests are processed by your configured agent.
            </div>
          </div>
        </section>
      </main>
    </div>
  )
}

export default App

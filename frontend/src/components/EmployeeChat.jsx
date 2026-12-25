import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Link } from 'react-router-dom'
import api, { getErrorMessage } from '../services/api'

const recommendationsByState = {
  start: [
    { label: 'Apply for planned leave', icon: 'calendar' },
    { label: 'Check my leave balance', icon: 'balance' },
    { label: 'Show my upcoming leaves', icon: 'upcoming' },
    { label: 'What are the conditions for sick leave?', icon: 'policy' },
    { label: 'Who is my reporting manager?', icon: 'manager' },
    { label: 'Show my available leave types', icon: 'types' },
  ],
  active: [
    { label: 'Check my leave balance', icon: 'balance' },
    { label: 'Show my request status', icon: 'status' },
    { label: 'List available leave types', icon: 'types' },
  ],
  submitted: [
    { label: 'Check application status', icon: 'status' },
    { label: 'View leave history', icon: 'history' },
    { label: 'Check remaining leave balance', icon: 'balance' },
  ],
}

function SuggestionIcon({ name }) {
  const paths = {
    calendar: <><rect x="3.5" y="5" width="17" height="16" rx="2" /><path d="M8 3v4M16 3v4M4 10h16M8 14h.01M12 14h.01M16 14h.01" /></>,
    balance: <><rect x="3" y="5" width="18" height="15" rx="2" /><path d="M3 9h18M16 14h2" /></>,
    upcoming: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    policy: <><path d="M5 3.5h10l4 4V21H5z" /><path d="M14 3v5h5M8 12h8M8 16h8" /></>,
    manager: <><circle cx="9" cy="8" r="3" /><path d="M3 20v-2a6 6 0 0 1 12 0v2M17 8h4M19 6v4" /></>,
    types: <><path d="M5 5h14M5 12h14M5 19h14" /><circle cx="3" cy="5" r=".5" /><circle cx="3" cy="12" r=".5" /><circle cx="3" cy="19" r=".5" /></>,
    status: <><circle cx="12" cy="12" r="9" /><path d="m8 12 2.5 2.5L16 9" /></>,
    history: <><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5M12 7v5l3 2" /></>,
  }

  return (
    <svg aria-hidden="true" className="chat-suggestion-icon" fill="none" viewBox="0 0 24 24">
      <g stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7">
        {paths[name]}
      </g>
    </svg>
  )
}

function AssistantMarkdown({ content }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        a: ({ href, children }) => {
          const external = /^https?:\/\//i.test(href ?? '')
          return (
            <a href={href} rel={external ? 'noreferrer' : undefined} target={external ? '_blank' : undefined}>
              {children}
            </a>
          )
        },
        table: ({ children }) => (
          <div className="chat-table-scroll"><table>{children}</table></div>
        ),
      }}
    >
      {content}
    </ReactMarkdown>
  )
}

function chatStatusLabel(status) {
  if (status.loading) return 'Checking local AI…'
  if (status.error) return 'Ollama status unavailable'
  if (status.data?.ollama_available && status.data?.model_available) return 'Ollama ready'
  if (status.data?.ollama_available) return 'Ollama model missing'
  return 'Ollama offline · local rules ready'
}

export default function EmployeeChat({ standalone = false }) {
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState(null)
  const [confirmationId, setConfirmationId] = useState(null)
  const [submittedRequestId, setSubmittedRequestId] = useState(null)
  const [documentIds, setDocumentIds] = useState([])
  const [leaveTypes, setLeaveTypes] = useState([])
  const [editingDraft, setEditingDraft] = useState(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [waitingForReply, setWaitingForReply] = useState(false)
  const [minimized, setMinimized] = useState(false)
  const [serviceStatus, setServiceStatus] = useState({ loading: true, data: null, error: '' })
  const [showScrollControl, setShowScrollControl] = useState(false)
  const transcriptRef = useRef(null)
  const shouldAutoScrollRef = useRef(true)
  const messageInputRef = useRef(null)

  useEffect(() => {
    let active = true
    api.get('/chat/history')
      .then(({ data }) => {
        if (!active) return
        setMessages(data.messages)
        setDraft(data.pending_application)
        setConfirmationId(data.confirmation_id)
        setSubmittedRequestId(data.submitted_request_id)
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError))
      })
    api.get('/leave-types')
      .then(({ data }) => {
        if (active) setLeaveTypes(data)
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError))
      })
    api.get('/chat/status')
      .then(({ data }) => {
        if (active) setServiceStatus({ loading: false, data, error: '' })
      })
      .catch((requestError) => {
        if (active) {
          setServiceStatus({
            loading: false,
            data: null,
            error: getErrorMessage(requestError),
          })
        }
      })
    return () => { active = false }
  }, [])

  useEffect(() => {
    const transcript = transcriptRef.current
    if (!transcript) return
    if (shouldAutoScrollRef.current) {
      transcript.scrollTop = transcript.scrollHeight
      setShowScrollControl(false)
    } else {
      setShowScrollControl(true)
    }
  }, [messages, draft, busy])

  function handleTranscriptScroll(event) {
    const transcript = event.currentTarget
    const atBottom = transcript.scrollHeight - transcript.scrollTop - transcript.clientHeight < 56
    shouldAutoScrollRef.current = atBottom
    setShowScrollControl(!atBottom)
  }

  function scrollToLatest() {
    const transcript = transcriptRef.current
    if (!transcript) return
    shouldAutoScrollRef.current = true
    transcript.scrollTo({ top: transcript.scrollHeight, behavior: 'smooth' })
    setShowScrollControl(false)
  }

  async function sendText(text) {
    if (busy || !text.trim()) return
    setError('')
    setNotice('')
    setBusy(true)
    setWaitingForReply(true)
    const sentMessage = text.trim()
    setMessage('')
    try {
      const { data } = await api.post('/chat/message', { message: sentMessage })
      setMessages((current) => [
        ...current,
        { role: 'user', content: sentMessage },
        { role: 'assistant', content: data.reply },
      ])
      setDraft(data.pending_application)
      setSubmittedRequestId(data.submitted_request_id ?? null)
      if (data.confirmation_id !== confirmationId) setDocumentIds([])
      setConfirmationId(data.confirmation_id)
    } catch (requestError) {
      setMessage(sentMessage)
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
      setWaitingForReply(false)
      messageInputRef.current?.focus()
    }
  }

  async function sendMessage(event) {
    event.preventDefault()
    await sendText(message)
  }

  function handleInputKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      sendText(message)
    }
  }

  async function resetConversation(action) {
    if (busy) return
    const prompt = action === 'new'
      ? 'Start a new chat? This clears the current thread and discards any unsubmitted request. Submitted leave requests will not be changed.'
      : 'Clear this conversation and discard any unsubmitted chat application? Submitted leave requests will not be changed.'
    if (!window.confirm(prompt)) return
    setError('')
    setNotice('')
    setBusy(true)
    try {
      const { data } = await api.post('/chat/clear')
      setMessages(data.messages)
      setDraft(null)
      setConfirmationId(null)
      setSubmittedRequestId(null)
      setDocumentIds([])
      setEditingDraft(null)
      setNotice(action === 'new' ? 'A fresh chat is ready.' : 'Conversation cleared.')
      shouldAutoScrollRef.current = true
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
      messageInputRef.current?.focus()
    }
  }

  async function uploadDocuments(event) {
    const files = Array.from(event.target.files || [])
    event.target.value = ''
    if (!files.length) return
    if (files.length + documentIds.length > 5) {
      setError('You can attach up to five documents to one request.')
      return
    }
    setError('')
    setBusy(true)
    try {
      for (const file of files) {
        const formData = new FormData()
        formData.append('file', file)
        const { data } = await api.post('/documents/upload', formData)
        setDocumentIds((current) => [...current, data.id])
      }
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  async function confirmDraft() {
    if (!confirmationId || busy) return
    setError('')
    setBusy(true)
    try {
      const { data } = await api.post('/chat/confirm', {
        confirmation_id: confirmationId,
        supporting_document_ids: documentIds,
      })
      setMessages((current) => [...current, { role: 'assistant', content: data.reply }])
      setSubmittedRequestId(data.submitted_request_id)
      setDraft(null)
      setConfirmationId(null)
      setDocumentIds([])
      setEditingDraft(null)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  async function cancelDraft() {
    if (busy) return
    setError('')
    setBusy(true)
    try {
      const { data } = await api.post('/chat/cancel')
      setMessages((current) => [...current, { role: 'assistant', content: data.reply }])
      setDraft(null)
      setConfirmationId(null)
      setDocumentIds([])
      setEditingDraft(null)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  function beginEditingDraft() {
    if (!draft) return
    const matchingType = leaveTypes.find(
      (type) => type.name.toLowerCase() === draft.leave_type?.toLowerCase(),
    )
    setEditingDraft({
      leave_type_id: String(draft.leave_type_id ?? matchingType?.id ?? ''),
      start_date: draft.start_date ?? '',
      end_date: draft.end_date ?? '',
      reason: draft.reason ?? '',
    })
  }

  function updateDraftField(field, value) {
    setEditingDraft((current) => ({ ...current, [field]: value }))
  }

  async function saveDraftEdits(event) {
    event.preventDefault()
    if (!confirmationId || !editingDraft || busy) return
    setError('')
    setNotice('')
    setBusy(true)
    try {
      const { data } = await api.patch('/chat/draft', {
        confirmation_id: confirmationId,
        leave_type_id: Number(editingDraft.leave_type_id),
        start_date: editingDraft.start_date,
        end_date: editingDraft.end_date,
        reason: editingDraft.reason,
      })
      setDraft(data.pending_application)
      setMessages(data.messages)
      setEditingDraft(null)
      setNotice('The request details were validated and updated.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  const applicationWasSubmitted = submittedRequestId != null || messages.some((item) => (
    item.role === 'assistant' && /request #\d+ submitted for manager review/i.test(item.content)
  ))
  const recommendations = applicationWasSubmitted
    ? recommendationsByState.submitted
    : messages.length === 0
      ? recommendationsByState.start
      : recommendationsByState.active

  return (
    <section className={`content-card${standalone ? '' : ' mt-4'} chat-card${standalone ? ' is-standalone' : ''}${minimized ? ' is-minimized' : ''}`}>
      <div className="chat-heading">
        <span aria-hidden="true" className="chat-assistant-icon">✦</span>
        <div className="chat-title-copy">
          <div className="eyebrow">EMPLOYEE SUPPORT</div>
          {standalone ? <h1>AI Leave Assistant</h1> : <h2>AI Leave Assistant</h2>}
          <p>Check your balances or prepare a request. Nothing is submitted until you confirm.</p>
          <span
            aria-live="polite"
            className={`chat-service-status${serviceStatus.data?.ollama_available && serviceStatus.data?.model_available ? ' is-ready' : ''}`}
            title={serviceStatus.error || serviceStatus.data?.message || ''}
          >
            <span aria-hidden="true" className="chat-status-dot" />
            {chatStatusLabel(serviceStatus)}
          </span>
        </div>
        <div className="chat-heading-actions">
          {standalone && (
            <button
              className="btn btn-sm btn-outline-secondary"
              disabled={busy || (!messages.length && !draft)}
              onClick={() => resetConversation('new')}
              type="button"
            >
              New chat
            </button>
          )}
          <button
            aria-label="Clear conversation"
            className="btn btn-sm btn-outline-secondary"
            disabled={(!messages.length && !draft) || busy}
            onClick={() => resetConversation('clear')}
            title="Clear conversation"
            type="button"
          >
            {standalone ? 'Clear conversation' : 'Clear'}
          </button>
          {!standalone && (
            <button
              aria-expanded={!minimized}
              aria-label={minimized ? 'Restore assistant' : 'Minimize assistant'}
              className="btn btn-sm btn-outline-secondary"
              onClick={() => setMinimized((current) => !current)}
              type="button"
            >
              {minimized ? 'Show' : 'Minimize'}
            </button>
          )}
        </div>
      </div>
      <div className={`chat-content${standalone ? ' is-standalone' : ''}`}>
        {error && <div className="alert alert-danger" role="alert">{error}</div>}
        {notice && <div className="alert alert-success chat-success" role="status">{notice}</div>}
        <div className="chat-transcript-wrap">
          <div
            aria-label="Conversation with leave assistant"
            aria-live="polite"
            className="chat-transcript"
            onScroll={handleTranscriptScroll}
            ref={transcriptRef}
            role="log"
          >
            {messages.length === 0 && (
              <div className="chat-welcome">
                <strong>How can I help with your leave?</strong>
                <span>Try “Show my 2026 leave balances” or “I need casual leave”.</span>
              </div>
            )}
            {messages.map((item, index) => (
              <div className={`chat-message chat-message-${item.role}`} key={`${index}-${item.role}`}>
                <span>{item.role === 'user' ? 'You' : 'Leave assistant'}</span>
                {item.role === 'assistant'
                  ? <div className="chat-markdown"><AssistantMarkdown content={item.content} /></div>
                  : <p className="chat-user-content">{item.content}</p>}
              </div>
            ))}
            {waitingForReply && <div aria-label="Assistant is responding" className="chat-typing" role="status">Assistant is thinking</div>}
          </div>
          {showScrollControl && (
            <button className="chat-scroll-latest" onClick={scrollToLatest} type="button">
              Jump to latest
            </button>
          )}
        </div>
        {draft && (
          <div
            aria-label={standalone ? 'Current leave application' : undefined}
            className={`chat-request-card${standalone ? ' chat-application-card' : ''}`}
            role={standalone ? 'region' : undefined}
          >
            {standalone && (
              <div className="chat-application-panel-heading">
                <div>
                  <div className="eyebrow">CURRENT APPLICATION</div>
                  <h3>Review your request</h3>
                </div>
                <Link className="btn btn-sm btn-outline-secondary" to="/history">View history</Link>
              </div>
            )}
            <div className="chat-request-heading">
              <span className="eyebrow">{draft.ready_to_submit === false ? 'APPLICATION IN PROGRESS' : 'REVIEW BEFORE SUBMITTING'}</span>
              <strong>{draft.leave_type || 'Choose a leave category'}</strong>
            </div>
            {editingDraft ? (
              <form className="chat-draft-edit-form" onSubmit={saveDraftEdits}>
                <label className="form-label" htmlFor="chat-draft-leave-type">Leave type</label>
                <select
                  className="form-select"
                  disabled={busy}
                  id="chat-draft-leave-type"
                  onChange={(event) => updateDraftField('leave_type_id', event.target.value)}
                  required
                  value={editingDraft.leave_type_id}
                >
                  <option value="">Select a leave type</option>
                  {leaveTypes.map((type) => (
                    <option key={type.id} value={type.id}>{type.name}</option>
                  ))}
                </select>
                <div className="chat-draft-dates">
                  <div>
                    <label className="form-label" htmlFor="chat-draft-start">Start date</label>
                    <input
                      className="form-control"
                      disabled={busy}
                      id="chat-draft-start"
                      onChange={(event) => updateDraftField('start_date', event.target.value)}
                      required
                      type="date"
                      value={editingDraft.start_date}
                    />
                  </div>
                  <div>
                    <label className="form-label" htmlFor="chat-draft-end">End date</label>
                    <input
                      className="form-control"
                      disabled={busy}
                      id="chat-draft-end"
                      onChange={(event) => updateDraftField('end_date', event.target.value)}
                      required
                      type="date"
                      value={editingDraft.end_date}
                    />
                  </div>
                </div>
                <label className="form-label" htmlFor="chat-draft-reason">Reason</label>
                <textarea
                  className="form-control"
                  disabled={busy}
                  id="chat-draft-reason"
                  maxLength={500}
                  onChange={(event) => updateDraftField('reason', event.target.value)}
                  required
                  rows={2}
                  value={editingDraft.reason}
                />
                <div className="d-flex flex-wrap gap-2 mt-3">
                  <button className="btn btn-primary btn-sm" disabled={busy} type="submit">
                    {busy ? 'Validating…' : 'Save reviewed request'}
                  </button>
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={busy}
                    onClick={() => setEditingDraft(null)}
                    type="button"
                  >
                    Cancel editing
                  </button>
                </div>
              </form>
            ) : (
              <>
                {draft.start_date && <div className="chat-request-detail">Dates: {draft.start_date}{draft.end_date ? ` to ${draft.end_date}` : ''}</div>}
                {draft.total_days != null && <div className="chat-request-detail">Duration: {draft.total_days} leave day{draft.total_days === 1 ? '' : 's'}</div>}
                {draft.reason && <div className="chat-request-detail">Reason: {draft.reason}</div>}
                {draft.balance_deduction > 0 && draft.available_balance != null && (
                  <div className="chat-request-detail">
                    Balance: {draft.available_balance} days available before this request; {draft.balance_deduction} day{draft.balance_deduction === 1 ? '' : 's'} will be deducted if approved, leaving {draft.projected_balance} days.
                  </div>
                )}
                {draft.event_entitlement_deduction > 0 && (
                  <div className="chat-request-detail">
                    Event entitlement: {draft.available_event_entitlement} days available; {draft.event_entitlement_deduction} day{draft.event_entitlement_deduction === 1 ? '' : 's'} will be used if approved, leaving {draft.projected_event_entitlement} days.
                  </div>
                )}
                {draft.balance_deduction === 0 && draft.event_entitlement_deduction === 0 && (
                  <div className="chat-request-detail">No annual leave balance is deducted for this policy.</div>
                )}
                <div className="chat-request-detail">
                  Reporting manager: {draft.reporting_manager || 'No manager assigned'}
                </div>
                {draft.policy_conditions && (
                  <details className="chat-policy-details">
                    <summary>Policy conditions</summary>
                    <p>{draft.policy_conditions}</p>
                  </details>
                )}
                {draft.ready_to_submit === false && draft.missing_fields?.length > 0 && (
                  <div className="chat-missing-fields">Still needed: {draft.missing_fields.join(', ')}.</div>
                )}
                {draft.ready_to_submit !== false && draft.requires_document && (
                  <div className="chat-document-upload">
                    <label className="form-label" htmlFor="chat-document">Required supporting document</label>
                    <input
                      accept=".pdf,.jpg,.jpeg,.png"
                      className="form-control"
                      disabled={busy}
                      id="chat-document"
                      multiple
                      onChange={uploadDocuments}
                      type="file"
                    />
                    <small>Attach the requested document here before confirming. PDF, JPEG, or PNG; 10 MB per file. {documentIds.length} uploaded.</small>
                  </div>
                )}
                <div className="d-flex flex-wrap gap-2 mt-3">
                  {draft.ready_to_submit !== false && (
                    <>
                      <button
                        className="btn btn-primary btn-sm"
                        disabled={busy || !confirmationId || (draft.requires_document && documentIds.length === 0)}
                        onClick={confirmDraft}
                        type="button"
                      >
                        Confirm and submit
                      </button>
                      <button className="btn btn-outline-secondary btn-sm" disabled={busy} onClick={beginEditingDraft} type="button">
                        Edit details
                      </button>
                    </>
                  )}
                  <button className="btn btn-outline-secondary btn-sm" disabled={busy} onClick={cancelDraft} type="button">
                    Cancel application
                  </button>
                </div>
              </>
            )}
          </div>
        )}
        {standalone && !draft && (
          <aside aria-label="Application status" className="chat-application-empty" role="region">
            <div className="chat-application-panel-heading">
              <div>
                <div className="eyebrow">APPLICATION WORKSPACE</div>
                <h3>{applicationWasSubmitted ? 'Request submitted' : 'No active request'}</h3>
              </div>
              <Link className="btn btn-sm btn-outline-secondary" to="/history">View history</Link>
            </div>
            {applicationWasSubmitted ? (
              <div className="chat-application-status" role="status">
                <strong>Submitted for review</strong>
                <p>
                  {submittedRequestId != null
                    ? `Request #${submittedRequestId} is awaiting review.`
                    : 'Your request is awaiting manager review.'}
                </p>
                <div className="chat-application-links">
                  <Link className="btn btn-primary" to="/history">View application history</Link>
                  <Link className="btn btn-outline-secondary" to="/calendar">Open leave calendar</Link>
                  <Link className="btn btn-outline-secondary" to="/employee">View leave balances</Link>
                </div>
              </div>
            ) : (
              <div className="chat-application-status">
                <strong>Your request will appear here</strong>
                <p>Describe the leave you need in the chat. Review dates, balance, and any required documents here before submitting.</p>
                <p>Submitted applications remain available in your leave history.</p>
              </div>
            )}
          </aside>
        )}
        {applicationWasSubmitted && !standalone && (
          <div aria-label="Submitted leave request links" className="chat-post-submit-links">
            {submittedRequestId != null && (
              <span className="chat-submitted-request">Request #{submittedRequestId} is awaiting review.</span>
            )}
            <Link className="btn btn-sm btn-outline-secondary" to="/history">View submitted request</Link>
            <Link className="btn btn-sm btn-outline-secondary" to="/calendar">Open leave calendar</Link>
            <Link className="btn btn-sm btn-outline-secondary" to="/employee">View leave balances</Link>
          </div>
        )}
        <div aria-label="Suggested questions" className="chat-recommendations">
          {recommendations.map((question) => (
            <button
              className="btn btn-sm btn-outline-secondary"
              disabled={busy}
              key={question.label}
              onClick={() => sendText(question.label)}
              type="button"
            >
              <SuggestionIcon name={question.icon} />
              {question.label}
            </button>
          ))}
        </div>
        <form className="chat-compose" onSubmit={sendMessage}>
          <textarea
            aria-label="Message the leave assistant"
            className="form-control"
            maxLength={2000}
            onChange={(event) => setMessage(event.target.value)}
            onKeyDown={handleInputKeyDown}
            placeholder="Describe what you need, or ask about your leave"
            ref={messageInputRef}
            rows={2}
            value={message}
          />
          <button className="btn btn-primary" disabled={busy || !message.trim()} type="submit">
            {busy ? 'Working…' : 'Send'}
          </button>
        </form>
      </div>
    </section>
  )
}

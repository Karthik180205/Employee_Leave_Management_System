import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import api, { getErrorMessage } from '../services/api'
import PageExport from '../components/PageExport'

const today = new Date()
const todayString = [
  today.getFullYear(),
  String(today.getMonth() + 1).padStart(2, '0'),
  String(today.getDate()).padStart(2, '0'),
].join('-')

function inclusiveDays(startDate, endDate) {
  if (!startDate || !endDate) return 0
  const start = Date.parse(`${startDate}T00:00:00Z`)
  const end = Date.parse(`${endDate}T00:00:00Z`)
  return end < start ? 0 : Math.floor((end - start) / 86_400_000) + 1
}

export default function ApplyLeave() {
  const navigate = useNavigate()
  const [leaveTypes, setLeaveTypes] = useState([])
  const [balance, setBalance] = useState(null)
  const [leaveTypeId, setLeaveTypeId] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [reason, setReason] = useState('')
  const [documentIds, setDocumentIds] = useState([])
  const [isUploading, setIsUploading] = useState(false)
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const days = useMemo(() => inclusiveDays(startDate, endDate), [startDate, endDate])
  const selectedPolicy = leaveTypes.find((type) => String(type.id) === leaveTypeId)
  const selectedYear = startDate ? startDate.slice(0, 4) : ''
  const selectedBalance = selectedPolicy?.balance_pool_key
    ? balance?.balances.find((item) => (
      item.pool_key === selectedPolicy.balance_pool_key
      && item.period_start.slice(0, 4) === selectedYear
    ))
    : null

  useEffect(() => {
    let active = true
    Promise.all([api.get('/leave-types'), api.get('/leave-balance')])
      .then(([typesResponse, balanceResponse]) => {
        if (!active) return
        setLeaveTypes(typesResponse.data)
        setBalance(balanceResponse.data)
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => { active = false }
  }, [])

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    if (new Date(`${startDate}T00:00:00`) < new Date(new Date().setHours(0, 0, 0, 0))) {
      setError('Start date must be today or later.')
      return
    }
    if (days < 1) {
      setError('End date must be on or after the start date.')
      return
    }
    if (startDate.slice(0, 4) !== endDate.slice(0, 4)) {
      setError('A leave request must fall within one calendar-year entitlement period.')
      return
    }

    setIsSubmitting(true)
    try {
      const { data } = await api.post('/leaves', {
        leave_type_id: Number(leaveTypeId),
        start_date: startDate,
        end_date: endDate,
        reason,
        supporting_document_ids: documentIds,
      })
      navigate('/history', {
        state: { confirmation: `Request #${data.id} submitted and is pending manager review.` },
      })
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setIsSubmitting(false)
    }
  }

  async function handleDocumentChange(event) {
    const files = Array.from(event.target.files || [])
    event.target.value = ''
    if (!files.length) return
    setError('')
    setIsUploading(true)
    try {
      for (const file of files) {
        const formData = new FormData()
        formData.append('file', file)
        const { data } = await api.post('/documents/upload', formData)
        setDocumentIds((current) => [...new Set([...current, data.id])])
      }
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setIsUploading(false)
    }
  }

  return (
    <div className="form-page">
      <div className="page-heading">
        <div>
          <div className="eyebrow">TIME OFF</div>
          <h1>Apply for leave</h1>
          <p>Tell us when you’ll be away. Your request will go to your manager.</p>
        </div>
        <div className="page-heading-actions"><PageExport /></div>
      </div>
      <div className="row g-4">
        <div className="col-lg-8">
          <section className="content-card">
            {error && <div className="alert alert-danger" role="alert">{error}</div>}
            {isLoading ? <div className="page-loading" role="status">Loading leave options…</div> : (
              <form onSubmit={handleSubmit}>
                <div className="mb-3">
                  <label className="form-label" htmlFor="leave-type">Leave type</label>
                  <select
                    className="form-select"
                    id="leave-type"
                    onChange={(event) => setLeaveTypeId(event.target.value)}
                    required
                    value={leaveTypeId}
                  >
                    <option value="">Choose a leave type</option>
                    {leaveTypes.map((type) => (
                      <option key={type.id} value={type.id}>{type.name}</option>
                    ))}
                  </select>
                </div>
                <div className="row g-3 mb-3">
                  <div className="col-sm-6">
                    <label className="form-label" htmlFor="start-date">Start date</label>
                    <input
                      className="form-control"
                      id="start-date"
                      min={todayString}
                      onChange={(event) => setStartDate(event.target.value)}
                      required
                      type="date"
                      value={startDate}
                    />
                  </div>
                  <div className="col-sm-6">
                    <label className="form-label" htmlFor="end-date">End date</label>
                    <input
                      className="form-control"
                      id="end-date"
                      min={startDate || todayString}
                      onChange={(event) => setEndDate(event.target.value)}
                      required
                      type="date"
                      value={endDate}
                    />
                  </div>
                </div>
                <div className="duration-box mb-3" aria-live="polite">
                  <span>Calculated duration</span>
                  <strong>{days} {days === 1 ? 'day' : 'days'}</strong>
                  <small>Estimated calendar days; policy rules determine the final duration</small>
                </div>
                <div className="mb-4">
                  <label className="form-label" htmlFor="reason">Reason for leave</label>
                  <textarea
                    className="form-control"
                    id="reason"
                    maxLength={500}
                    onChange={(event) => setReason(event.target.value)}
                    placeholder="Add a short note for your manager"
                    required
                    rows={4}
                    value={reason}
                  />
                  <div className="form-text text-end">{reason.trim().length}/500 characters</div>
                </div>
                <div className="mb-4">
                  <label className="form-label" htmlFor="supporting-document">Supporting documents</label>
                  <input
                    accept=".pdf,.jpg,.jpeg,.png"
                    className="form-control"
                    id="supporting-document"
                    multiple
                    onChange={handleDocumentChange}
                    type="file"
                  />
                  <div className="form-text">PDF, JPEG, or PNG; 10 MB maximum per file. {documentIds.length} uploaded.</div>
                </div>
                <div className="d-flex flex-wrap gap-2">
                  <button className="btn btn-primary" disabled={isSubmitting || isUploading} type="submit">
                    {isUploading ? 'Uploading…' : isSubmitting ? 'Submitting…' : 'Submit request'}
                  </button>
                  <Link className="btn btn-outline-secondary" to="/employee">Cancel</Link>
                </div>
              </form>
            )}
          </section>
        </div>
        <aside className="col-lg-4">
          <div className="balance-note">
            <div className="eyebrow">YOUR BALANCE</div>
            {selectedPolicy?.entitlement_type === 'UNPAID' ? (
              <>
                <strong>Unpaid</strong>
                <p>No annual balance cap. The request still requires manager review.</p>
              </>
            ) : selectedPolicy?.entitlement_type === 'ELIGIBILITY' && !selectedBalance ? (
              <p>HR must confirm your eligibility and assign an entitlement before this leave can be requested.</p>
            ) : selectedBalance ? (
              <>
                <strong>{selectedBalance.available_leaves}<small> days left</small></strong>
                <p>{selectedBalance.used_leaves} of {selectedBalance.total_leaves} days used in {selectedYear}.</p>
              </>
            ) : selectedPolicy ? (
              <p>No balance is assigned for {selectedYear || 'this year'}. Contact HR to set your entitlement.</p>
            ) : balance ? (
              <>
                <strong>{balance.available_leaves}<small> days left</small></strong>
                <p>{balance.used_leaves} of {balance.total_leaves} allocated days used this calendar year. Pending requests do not reserve days.</p>
              </>
            ) : <p>{isLoading ? 'Loading your balance…' : 'Balance information is unavailable.'}</p>}
          </div>
        </aside>
      </div>
    </div>
  )
}

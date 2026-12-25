import { useCallback, useEffect, useState } from 'react'
import { useAuth } from '../context/useAuth'
import { getErrorMessage } from '../services/api'
import api from '../services/api'
import PageExport from '../components/PageExport'

const categories = [
  ['GENERAL', 'General Feedback'],
  ['APPLICATION_ISSUE', 'Application Issue'],
  ['AI_CHATBOT', 'AI Chatbot Feedback'],
  ['UI_UX', 'UI/UX Feedback'],
  ['FEATURE_SUGGESTION', 'Feature Suggestion'],
  ['LEAVE_MANAGEMENT', 'Leave Management Feedback'],
  ['OTHER', 'Other'],
]

const statuses = [
  ['SUBMITTED', 'Submitted'],
  ['UNDER_REVIEW', 'Under review'],
  ['RESOLVED', 'Resolved'],
]

function categoryLabel(value) {
  return categories.find(([key]) => key === value)?.[1] ?? value
}

function statusLabel(value) {
  return statuses.find(([key]) => key === value)?.[1] ?? value
}

function displayDate(value) {
  return new Date(value).toLocaleString()
}

export default function Feedback() {
  const { user } = useAuth()
  const [category, setCategory] = useState('GENERAL')
  const [rating, setRating] = useState(0)
  const [subject, setSubject] = useState('')
  const [description, setDescription] = useState('')
  const [myFeedback, setMyFeedback] = useState([])
  const [allFeedback, setAllFeedback] = useState([])
  const [categoryFilter, setCategoryFilter] = useState('')
  const [ratingFilter, setRatingFilter] = useState('')
  const [roleFilter, setRoleFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [reviewStatus, setReviewStatus] = useState({})
  const [reviewResponse, setReviewResponse] = useState({})
  const [processingId, setProcessingId] = useState(null)
  const [loadedQueryKey, setLoadedQueryKey] = useState(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const isHr = user.role === 'HR'
  const queryKey = JSON.stringify([isHr, categoryFilter, ratingFilter, roleFilter, statusFilter])
  const isLoading = loadedQueryKey !== queryKey

  const fetchFeedback = useCallback(async () => {
    const ownRequest = api.get('/feedback/my')
    const allRequest = isHr
      ? api.get('/hr/feedback', {
        params: {
          ...(categoryFilter && { category: categoryFilter }),
          ...(ratingFilter && { rating: Number(ratingFilter) }),
          ...(roleFilter && { user_role: roleFilter }),
          ...(statusFilter && { status: statusFilter }),
        },
      })
      : Promise.resolve(null)
    const [ownResponse, allResponse] = await Promise.all([ownRequest, allRequest])
    return { myFeedback: ownResponse.data, allFeedback: allResponse?.data }
  }, [isHr, categoryFilter, ratingFilter, roleFilter, statusFilter])

  useEffect(() => {
    let active = true
    fetchFeedback()
      .then(({ myFeedback: ownEntries, allFeedback: allEntries }) => {
        if (!active) return
        setMyFeedback(ownEntries)
        if (allEntries) setAllFeedback(allEntries)
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoadedQueryKey(queryKey)
      })
    return () => { active = false }
  }, [fetchFeedback, queryKey])

  async function submit(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    if (rating < 1 || rating > 5) {
      setError('Please select an overall experience rating from 1 to 5 stars.')
      return
    }
    setIsSubmitting(true)
    try {
      await api.post('/feedback', {
        category,
        rating,
        subject: subject.trim(),
        description: description.trim(),
      })
      setCategory('GENERAL')
      setRating(0)
      setSubject('')
      setDescription('')
      const { myFeedback: ownEntries, allFeedback: allEntries } = await fetchFeedback()
      setMyFeedback(ownEntries)
      if (allEntries) setAllFeedback(allEntries)
      setNotice('Thank you. Your feedback has been submitted.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setIsSubmitting(false)
    }
  }

  async function saveReview(entry) {
    setError('')
    setNotice('')
    setProcessingId(entry.id)
    try {
      const body = {
        status: reviewStatus[entry.id] ?? entry.status,
        hr_response: (reviewResponse[entry.id] ?? entry.hr_response ?? '').trim() || null,
      }
      await api.patch(`/hr/feedback/${entry.id}`, body)
      const { myFeedback: ownEntries, allFeedback: allEntries } = await fetchFeedback()
      setMyFeedback(ownEntries)
      if (allEntries) setAllFeedback(allEntries)
      setNotice(`Feedback #${entry.id} review saved.`)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setProcessingId(null)
    }
  }

  return (
    <section className="feedback-page">
      <div className="page-heading">
        <div>
          <div className="eyebrow">YOUR VOICE</div>
          <h1>Feedback</h1>
          <p>Share your experience so the leave portal can continue to improve.</p>
        </div>
        <div className="page-heading-actions"><PageExport /></div>
      </div>

      {error && <div className="alert alert-danger" role="alert">{error}</div>}
      {notice && <div className="alert alert-success" role="status">{notice}</div>}

      <section className="content-card feedback-form-card">
        <div className="section-heading">
          <div><h2>Submit feedback</h2><p>Feedback is visible to you and authorized HR reviewers.</p></div>
        </div>
        <form className="feedback-form" onSubmit={submit}>
          <div className="row g-3">
            <div className="col-md-6">
              <label className="form-label" htmlFor="feedback-category">Feedback category</label>
              <select className="form-select" id="feedback-category" onChange={(event) => setCategory(event.target.value)} value={category}>
                {categories.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </div>
            <div className="col-md-6">
              <span className="form-label d-block" id="feedback-rating-label">Overall experience rating</span>
              <div aria-labelledby="feedback-rating-label" className="feedback-rating" role="radiogroup">
                {[1, 2, 3, 4, 5].map((value) => (
                  <button
                    aria-checked={rating === value}
                    aria-label={`${value} ${value === 1 ? 'star' : 'stars'}`}
                    className={rating >= value ? 'is-selected' : ''}
                    key={value}
                    onClick={() => setRating(value)}
                    role="radio"
                    type="button"
                  >
                    {rating >= value ? '★' : '☆'}
                  </button>
                ))}
                <span>{rating ? `${rating} of 5` : 'Select a rating'}</span>
              </div>
            </div>
            <div className="col-12">
              <label className="form-label" htmlFor="feedback-subject">Subject</label>
              <input
                className="form-control"
                id="feedback-subject"
                maxLength={160}
                minLength={3}
                onChange={(event) => setSubject(event.target.value)}
                required
                value={subject}
              />
            </div>
            <div className="col-12">
              <label className="form-label" htmlFor="feedback-description">Feedback description</label>
              <textarea
                className="form-control"
                id="feedback-description"
                maxLength={4000}
                minLength={5}
                onChange={(event) => setDescription(event.target.value)}
                required
                rows={5}
                value={description}
              />
              <div className="form-text text-end">{description.length}/4000 characters</div>
            </div>
            <div className="col-12 d-flex flex-wrap gap-2">
              <button className="btn btn-primary" disabled={isSubmitting} type="submit">
                {isSubmitting ? 'Submitting…' : 'Submit feedback'}
              </button>
              <button
                className="btn btn-outline-secondary"
                disabled={isSubmitting || (!subject && !description && rating === 0)}
                onClick={() => {
                  setCategory('GENERAL')
                  setRating(0)
                  setSubject('')
                  setDescription('')
                  setError('')
                }}
                type="button"
              >
                Clear
              </button>
            </div>
          </div>
        </form>
      </section>

      <section className="content-card mt-4">
        <div className="section-heading">
          <div><h2>Your feedback history</h2><p>Review status and any HR response.</p></div>
        </div>
        {isLoading ? <div className="page-loading" role="status">Loading feedback…</div> : myFeedback.length === 0 ? (
          <div className="empty-state">You have not submitted feedback yet.</div>
        ) : (
          <div className="table-responsive">
            <table className="table align-middle feedback-table">
              <thead><tr><th>Submitted</th><th>Category</th><th>Rating</th><th>Subject and description</th><th>Status</th><th>HR response</th></tr></thead>
              <tbody>{myFeedback.map((entry) => (
                <tr key={entry.id}>
                  <td>{displayDate(entry.created_at)}</td>
                  <td>{categoryLabel(entry.category)}</td>
                  <td>{entry.rating} / 5</td>
                  <td><strong>{entry.subject}</strong><p className="mb-0 small text-secondary">{entry.description}</p></td>
                  <td><span className={`feedback-status feedback-${entry.status.toLowerCase()}`}>{statusLabel(entry.status)}</span></td>
                  <td>{entry.hr_response || 'No response yet.'}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
        <table data-export-csv hidden>
          <thead><tr><th>Submitted</th><th>Category</th><th>Rating</th><th>Subject</th><th>Description</th><th>Status</th><th>HR response</th></tr></thead>
          <tbody>{myFeedback.map((entry) => (
            <tr key={entry.id}>
              <td>{displayDate(entry.created_at)}</td>
              <td>{categoryLabel(entry.category)}</td>
              <td>{entry.rating}</td>
              <td>{entry.subject}</td>
              <td>{entry.description}</td>
              <td>{statusLabel(entry.status)}</td>
              <td>{entry.hr_response ?? ''}</td>
            </tr>
          ))}</tbody>
        </table>
      </section>

      {isHr && (
        <section className="content-card mt-4">
          <div className="section-heading">
            <div><h2>Feedback review</h2><p>Review submissions and add a response for the author.</p></div>
          </div>
          <div className="feedback-filters" data-export-ignore>
            <label>
              <span>Category</span>
              <select className="form-select form-select-sm" onChange={(event) => setCategoryFilter(event.target.value)} value={categoryFilter}>
                <option value="">All categories</option>
                {categories.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label>
              <span>Rating</span>
              <select className="form-select form-select-sm" onChange={(event) => setRatingFilter(event.target.value)} value={ratingFilter}>
                <option value="">All ratings</option>
                {[5, 4, 3, 2, 1].map((value) => <option key={value} value={value}>{value} / 5</option>)}
              </select>
            </label>
            <label>
              <span>User role</span>
              <select className="form-select form-select-sm" onChange={(event) => setRoleFilter(event.target.value)} value={roleFilter}>
                <option value="">All roles</option>
                <option value="EMPLOYEE">Employee</option>
                <option value="MANAGER">Manager</option>
                <option value="HR">Human Resources</option>
              </select>
            </label>
            <label>
              <span>Status</span>
              <select className="form-select form-select-sm" onChange={(event) => setStatusFilter(event.target.value)} value={statusFilter}>
                <option value="">All statuses</option>
                {statuses.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <button
              className="btn btn-sm btn-outline-secondary"
              disabled={!categoryFilter && !ratingFilter && !roleFilter && !statusFilter}
              onClick={() => {
                setCategoryFilter('')
                setRatingFilter('')
                setRoleFilter('')
                setStatusFilter('')
              }}
              type="button"
            >
              Clear filters
            </button>
            <span aria-live="polite">{allFeedback.length} matching submissions</span>
          </div>
          {isLoading ? <div className="page-loading" role="status">Loading feedback for review…</div> : allFeedback.length === 0 ? (
            <div className="empty-state">No feedback matches these filters.</div>
          ) : (
            <div className="table-responsive">
              <table className="table align-middle feedback-table">
                <thead><tr><th>User</th><th>Submitted</th><th>Category</th><th>Rating</th><th>Feedback</th><th>Status and response</th><th>Action</th></tr></thead>
                <tbody>{allFeedback.map((entry) => (
                  <tr key={entry.id}>
                    <td>{entry.user_name}<small className="d-block text-secondary">{entry.user_role}</small></td>
                    <td>{displayDate(entry.created_at)}</td>
                    <td>{categoryLabel(entry.category)}</td>
                    <td>{entry.rating} / 5</td>
                    <td><strong>{entry.subject}</strong><p className="mb-0 small text-secondary">{entry.description}</p></td>
                    <td className="feedback-review-fields">
                      <select
                        aria-label={`Status for feedback ${entry.id}`}
                        className="form-select form-select-sm"
                        onChange={(event) => setReviewStatus((current) => ({ ...current, [entry.id]: event.target.value }))}
                        value={reviewStatus[entry.id] ?? entry.status}
                      >
                        {statuses.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                      </select>
                      <textarea
                        aria-label={`HR response to feedback ${entry.id}`}
                        className="form-control form-control-sm mt-2"
                        maxLength={4000}
                        onChange={(event) => setReviewResponse((current) => ({ ...current, [entry.id]: event.target.value }))}
                        placeholder="Optional response"
                        rows={2}
                        value={reviewResponse[entry.id] ?? entry.hr_response ?? ''}
                      />
                    </td>
                    <td>
                      <button className="btn btn-sm btn-outline-primary" disabled={processingId === entry.id} onClick={() => saveReview(entry)} type="button">
                        {processingId === entry.id ? 'Saving…' : 'Save review'}
                      </button>
                    </td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
          <table data-export-csv hidden>
            <thead><tr><th>User</th><th>Role</th><th>Submitted</th><th>Category</th><th>Rating</th><th>Subject</th><th>Description</th><th>Status</th><th>HR response</th></tr></thead>
            <tbody>{allFeedback.map((entry) => (
              <tr key={entry.id}>
                <td>{entry.user_name}</td>
                <td>{entry.user_role}</td>
                <td>{displayDate(entry.created_at)}</td>
                <td>{categoryLabel(entry.category)}</td>
                <td>{entry.rating}</td>
                <td>{entry.subject}</td>
                <td>{entry.description}</td>
                <td>{statusLabel(entry.status)}</td>
                <td>{entry.hr_response ?? ''}</td>
              </tr>
            ))}</tbody>
          </table>
        </section>
      )}
    </section>
  )
}

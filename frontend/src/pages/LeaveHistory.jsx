import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import LeaveTable from '../components/LeaveTable'
import PageExport from '../components/PageExport'
import api, { getErrorMessage } from '../services/api'

export default function LeaveHistory() {
  const location = useLocation()
  const [requests, setRequests] = useState([])
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let active = true
    api.get('/leaves/my')
      .then(({ data }) => {
        if (active) setRequests(data)
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => { active = false }
  }, [])

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">YOUR RECORDS</div>
          <h1>Leave history</h1>
          <p>Review your requests and their latest status.</p>
        </div>
        <div className="page-heading-actions"><PageExport /></div>
      </div>
      {location.state?.confirmation && (
        <div className="alert alert-success" role="status">{location.state.confirmation}</div>
      )}
      {error && <div className="alert alert-danger" role="alert">{error}</div>}
      <section className="content-card">
        {isLoading ? <div className="page-loading" role="status">Loading your history…</div> : (
          <LeaveTable requests={requests} />
        )}
      </section>
    </>
  )
}

import { useCallback, useEffect, useState } from 'react'
import LeaveTable from '../components/LeaveTable'
import SummaryCard from '../components/SummaryCard'
import ToastNotification from '../components/ToastNotification'
import PageExport from '../components/PageExport'
import { useAuth } from '../context/useAuth'
import api, { getErrorMessage } from '../services/api'

export default function ManagerDashboard() {
  const { user } = useAuth()
  const [requests, setRequests] = useState(null)
  const [delegations, setDelegations] = useState([])
  const [backupManagers, setBackupManagers] = useState([])
  const [backupManagerId, setBackupManagerId] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [processingId, setProcessingId] = useState(null)
  const dismissError = useCallback(() => setError(''), [])
  const dismissNotice = useCallback(() => setNotice(''), [])

  const loadRequests = useCallback(async () => {
    const [team, delegationList, backups] = await Promise.all([
      api.get('/leaves/team'),
      api.get('/manager/delegations'),
      api.get('/manager/backup-managers'),
    ])
    setRequests(team.data)
    setDelegations(delegationList.data)
    setBackupManagers(backups.data)
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([
      api.get('/leaves/team'),
      api.get('/manager/delegations'),
      api.get('/manager/backup-managers'),
    ])
      .then(([team, delegationList, backups]) => {
        if (!active) return
        setRequests(team.data)
        setDelegations(delegationList.data)
        setBackupManagers(backups.data)
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => { active = false }
  }, [])

  async function activateDelegation(delegation) {
    setError('')
    setNotice('')
    try {
      await api.post('/manager/delegations', {
        manager_id: user.id,
        backup_manager_id: delegation.backup_manager_id,
        start_date: delegation.start_date,
        end_date: delegation.end_date,
      })
      await loadRequests()
      setNotice('Manager delegation is active.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function endDelegation(delegation) {
    setError('')
    setNotice('')
    try {
      await api.put(`/manager/delegations/${delegation.id}/end`)
      await loadRequests()
      setNotice('Manager delegation ended.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function scheduleDelegation(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    try {
      await api.post('/manager/delegations', {
        manager_id: user.id,
        backup_manager_id: Number(backupManagerId),
        start_date: startDate,
        end_date: endDate,
      })
      setBackupManagerId('')
      setStartDate('')
      setEndDate('')
      await loadRequests()
      setNotice('Manager delegation scheduled and activated.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function handleDecision(request, action) {
    const verb = action === 'approve' ? 'approve' : 'reject'
    let reason
    if (action === 'reject') {
      reason = window.prompt(`Reason for rejecting request #${request.id}:`)
      if (!reason?.trim()) return
    }
    if (!window.confirm(`Are you sure you want to ${verb} request #${request.id}?`)) return

    setError('')
    setNotice('')
    setProcessingId(request.id)
    try {
      const { data } = await api.put(
        `/leaves/${request.id}/${action}`,
        action === 'reject' ? { reason: reason.trim() } : undefined,
      )
      await loadRequests()
      setNotice(`Request #${data.id} ${data.status.toLowerCase()}.`)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setProcessingId(null)
    }
  }

  const counts = requests && {
    total: requests.length,
    pending: requests.filter((request) => request.status === 'PENDING').length,
    approved: requests.filter((request) => request.status === 'MANAGER_APPROVED').length,
    rejected: requests.filter((request) => request.status === 'MANAGER_REJECTED' || request.status === 'HR_REJECTED').length,
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">MANAGER DASHBOARD</div>
          <h1>Team leave requests</h1>
          <p>Review and decide requests from your direct reports.</p>
        </div>
        <div className="page-heading-actions"><PageExport /></div>
      </div>
      <div className="row g-3 mb-4">
        {[
          ['Total requests', counts?.total ?? '—', 'team'],
          ['Pending review', counts?.pending ?? '—', 'pending'],
          ['Approved', counts?.approved ?? '—', 'approved'],
          ['Rejected', counts?.rejected ?? '—', 'rejected'],
        ].map(([label, count, icon]) => (
          <div className="col-6 col-xl-3" key={label}>
            <SummaryCard className="summary-card-compact" icon={icon} label={label}>
              <strong>{count}</strong>
            </SummaryCard>
          </div>
        ))}
      </div>
      <ToastNotification kind="error" message={error} onDismiss={dismissError} />
      <ToastNotification message={notice} onDismiss={dismissNotice} />
      <section className="content-card">
        <div className="section-heading">
          <div>
            <h2>Requests from your team</h2>
            <p>Pending requests need your review.</p>
          </div>
        </div>
        {isLoading ? (
          <div className="page-loading" role="status">Loading team requests…</div>
        ) : requests ? (
          <LeaveTable
            onDecision={handleDecision}
            processingId={processingId}
            requests={requests}
            showEmployee
          />
        ) : (
          <div className="empty-state">Team requests are unavailable right now.</div>
        )}
      </section>
      <section className="content-card mt-4">
        <div className="section-heading">
          <div><h2>Manager delegation</h2><p>Use an HR-assigned backup manager while you are away.</p></div>
        </div>
        <form className="row g-3 align-items-end mb-4" onSubmit={scheduleDelegation}>
          <div className="col-md-4">
            <label className="form-label" htmlFor="delegation-backup">Backup manager</label>
            <select className="form-select" id="delegation-backup" onChange={(event) => setBackupManagerId(event.target.value)} required value={backupManagerId}>
              <option value="">Choose assigned backup</option>
              {backupManagers.map((item) => <option key={item.id} value={item.backup_manager_id}>Manager #{item.backup_manager_id}</option>)}
            </select>
          </div>
          <div className="col-md-3"><label className="form-label" htmlFor="delegation-start">Start date</label><input className="form-control" id="delegation-start" onChange={(event) => setStartDate(event.target.value)} required type="date" value={startDate} /></div>
          <div className="col-md-3"><label className="form-label" htmlFor="delegation-end">End date</label><input className="form-control" id="delegation-end" onChange={(event) => setEndDate(event.target.value)} required type="date" value={endDate} /></div>
          <div className="col-md-2"><button className="btn btn-primary w-100" disabled={!backupManagers.length} type="submit">Activate</button></div>
        </form>
        <div className="table-responsive">
          <table className="table align-middle">
            <thead><tr><th>Backup manager</th><th>Period</th><th>State</th><th /></tr></thead>
            <tbody>{delegations.filter((item) => item.manager_id === user.id).map((item) => (
              <tr key={item.id}>
                <td>Manager #{item.backup_manager_id}</td>
                <td>{item.start_date} – {item.end_date}</td>
                <td>{item.active && !item.ended_at ? 'Active' : item.ended_at ? 'Ended' : 'Scheduled'}</td>
                <td className="d-flex gap-2">
                  {!item.active && !item.ended_at && <button className="btn btn-sm btn-outline-primary" onClick={() => activateDelegation(item)} type="button">Activate</button>}
                  {item.active && !item.ended_at && <button className="btn btn-sm btn-outline-danger" onClick={() => endDelegation(item)} type="button">End</button>}
                </td>
              </tr>
            ))}</tbody>
          </table>
          {!delegations.some((item) => item.manager_id === user.id) && <div className="empty-state">No delegation is scheduled.</div>}
        </div>
      </section>
    </>
  )
}

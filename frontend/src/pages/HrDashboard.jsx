import { Fragment, useCallback, useEffect, useState } from 'react'
import SummaryCard from '../components/SummaryCard'
import ToastNotification from '../components/ToastNotification'
import PageExport from '../components/PageExport'
import api, { getErrorMessage } from '../services/api'

const emptyPolicy = {
  name: '',
  code: '',
  description: '',
  annual_entitlement: '',
  max_days_per_request: '',
  balance_pool_key: '',
  minimum_advance_working_days: 0,
  minimum_service_days: '',
  paid: true,
  requires_document: false,
  documentation_threshold_days: '',
  retrospective_allowed: false,
  carry_forward_allowed: false,
  maximum_carry_forward_days: '',
  accrues_over_time: false,
  balance_deduction: true,
  entitlement_type: 'ANNUAL',
  count_weekends: true,
  count_holidays: true,
  event_limit_per_year: '',
  active: true,
}
const calendarYear = new Date().getFullYear()

export default function HrDashboard() {
  const [dashboard, setDashboard] = useState(null)
  const [employees, setEmployees] = useState([])
  const [requests, setRequests] = useState([])
  const [policies, setPolicies] = useState([])
  const [backups, setBackups] = useState([])
  const [sessions, setSessions] = useState([])
  const [holidays, setHolidays] = useState([])
  const [holidayDate, setHolidayDate] = useState('')
  const [holidayName, setHolidayName] = useState('')
  const [policy, setPolicy] = useState(emptyPolicy)
  const [editingPolicyId, setEditingPolicyId] = useState(null)
  const [backupManagerId, setBackupManagerId] = useState('')
  const [backupId, setBackupId] = useState('')
  const [requestManagerIds, setRequestManagerIds] = useState({})
  const [balanceEmployeeId, setBalanceEmployeeId] = useState('')
  const [balancePolicyId, setBalancePolicyId] = useState('')
  const [balanceDays, setBalanceDays] = useState('')
  const [balancePeriodStart, setBalancePeriodStart] = useState(`${calendarYear}-01-01`)
  const [balancePeriodEnd, setBalancePeriodEnd] = useState(`${calendarYear}-12-31`)
  const [requestSearch, setRequestSearch] = useState('')
  const [requestStatus, setRequestStatus] = useState('')
  const [requestLeaveType, setRequestLeaveType] = useState('')
  const [requestManager, setRequestManager] = useState('')
  const [requestFromDate, setRequestFromDate] = useState('')
  const [requestToDate, setRequestToDate] = useState('')
  const [requestSort, setRequestSort] = useState('start_date')
  const [requestPage, setRequestPage] = useState(1)
  const [expandedRequestId, setExpandedRequestId] = useState(null)
  const [employeeSearch, setEmployeeSearch] = useState('')
  const [employeeManager, setEmployeeManager] = useState('')
  const [employeeSort, setEmployeeSort] = useState('name')
  const [employeePage, setEmployeePage] = useState(1)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [loading, setLoading] = useState(true)
  const dismissError = useCallback(() => setError(''), [])
  const dismissNotice = useCallback(() => setNotice(''), [])

  const load = useCallback(async () => {
    const [summary, employeeList, leaveList, policyList, backupList, sessionList, holidayList] = await Promise.all([
      api.get('/hr/dashboard'),
      api.get('/hr/employees'),
      api.get('/hr/leaves'),
      api.get('/hr/leave-policies'),
      api.get('/hr/backup-assignments'),
      api.get('/hr/sessions'),
      api.get('/hr/holidays'),
    ])
    setDashboard(summary.data)
    setEmployees(employeeList.data)
    setRequests(leaveList.data)
    setPolicies(policyList.data)
    setBackups(backupList.data)
    setSessions(sessionList.data)
    setHolidays(holidayList.data)
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([
      api.get('/hr/dashboard'),
      api.get('/hr/employees'),
      api.get('/hr/leaves'),
      api.get('/hr/leave-policies'),
      api.get('/hr/backup-assignments'),
      api.get('/hr/sessions'),
      api.get('/hr/holidays'),
    ])
      .then(([summary, employeeList, leaveList, policyList, backupList, sessionList, holidayList]) => {
        if (!active) return
        setDashboard(summary.data)
        setEmployees(employeeList.data)
        setRequests(leaveList.data)
        setPolicies(policyList.data)
        setBackups(backupList.data)
        setSessions(sessionList.data)
        setHolidays(holidayList.data)
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  async function refresh() {
    setError('')
    try {
      await load()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function updateManager(employee, managerId) {
    setError('')
    setNotice('')
    try {
      await api.put(`/hr/employees/${employee.id}/manager`, {
        manager_id: managerId ? Number(managerId) : null,
      })
      await refresh()
      setNotice(`Reporting manager updated for ${employee.name}.`)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function reviewRequest(request) {
    const reason = window.prompt(`Reason for HR rejection of request #${request.id}:`)
    if (!reason?.trim()) return
    setError('')
    setNotice('')
    try {
      await api.put(`/hr/leaves/${request.id}/reject`, { reason: reason.trim() })
      await refresh()
      setNotice(`Request #${request.id} was rejected by HR.`)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function assignRequest(request) {
    const managerId = requestManagerIds[request.id]
    if (!managerId) return
    setError('')
    setNotice('')
    try {
      await api.put(`/hr/leaves/${request.id}/assign-manager`, {
        manager_id: Number(managerId),
      })
      await refresh()
      setNotice(`Request #${request.id} was assigned for manager review.`)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function savePolicy(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    const body = {
      ...policy,
      annual_entitlement: policy.annual_entitlement === '' ? null : Number(policy.annual_entitlement),
      max_days_per_request: policy.max_days_per_request === '' ? null : Number(policy.max_days_per_request),
      minimum_advance_working_days: Number(policy.minimum_advance_working_days || 0),
      minimum_service_days: policy.minimum_service_days === '' ? null : Number(policy.minimum_service_days),
      paid: Boolean(policy.paid),
      eligibility_criteria: policy.eligibility_criteria ?? null,
      requires_document: Boolean(policy.requires_document),
      documentation_threshold_days: policy.documentation_threshold_days === '' ? null : Number(policy.documentation_threshold_days),
      retrospective_allowed: Boolean(policy.retrospective_allowed),
      carry_forward_allowed: Boolean(policy.carry_forward_allowed),
      maximum_carry_forward_days: policy.maximum_carry_forward_days === '' ? null : Number(policy.maximum_carry_forward_days),
      accrues_over_time: Boolean(policy.accrues_over_time),
      balance_deduction: Boolean(policy.balance_deduction),
      entitlement_type: policy.entitlement_type,
      count_weekends: Boolean(policy.count_weekends),
      count_holidays: Boolean(policy.count_holidays),
      event_limit_per_year: policy.event_limit_per_year === '' ? null : Number(policy.event_limit_per_year),
    }
    try {
      if (editingPolicyId) {
        await api.put(`/hr/leave-policies/${editingPolicyId}`, body)
      } else {
        await api.post('/hr/leave-policies', body)
      }
      setPolicy(emptyPolicy)
      setEditingPolicyId(null)
      await refresh()
      setNotice('Leave policy saved.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function saveBackup(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    try {
      await api.post('/hr/backup-assignments', {
        manager_id: Number(backupManagerId),
        backup_manager_id: Number(backupId),
      })
      setBackupManagerId('')
      setBackupId('')
      await refresh()
      setNotice('Backup manager assignment saved.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function assignBalance(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    try {
      await api.put(`/hr/employees/${balanceEmployeeId}/leave-balances`, {
        leave_type_id: Number(balancePolicyId),
        total_leaves: Number(balanceDays),
        period_start: balancePeriodStart,
        period_end: balancePeriodEnd,
      })
      setNotice('Employee leave balance updated.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function revokeSession(session) {
    const reason = window.prompt(`Reason for revoking ${session.user_name}'s session:`)
    if (!reason?.trim()) return
    setError('')
    setNotice('')
    try {
      await api.post(`/hr/sessions/${session.session_id}/revoke`, { reason: reason.trim() })
      await refresh()
      setNotice(`Session for ${session.user_name} was revoked.`)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function addHoliday(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    try {
      await api.post('/hr/holidays', {
        holiday_date: holidayDate,
        name: holidayName.trim(),
        active: true,
      })
      setHolidayDate('')
      setHolidayName('')
      await refresh()
      setNotice('Holiday added to the organization calendar.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function toggleHoliday(holiday) {
    setError('')
    setNotice('')
    try {
      await api.put(`/hr/holidays/${holiday.id}`, {
        holiday_date: holiday.holiday_date,
        name: holiday.name,
        active: !holiday.active,
      })
      await refresh()
      setNotice(`Holiday ${holiday.active ? 'deactivated' : 'activated'}.`)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  const managers = employees.filter((employee) => employee.role === 'MANAGER')
  const requestStatuses = [...new Set(requests.map((request) => request.status))].sort()
  const requestLeaveTypes = [...new Set(requests.map((request) => request.leave_type.name))].sort()
  const filteredRequests = requests
    .filter((request) => {
      const query = requestSearch.trim().toLocaleLowerCase()
      const matchesSearch = !query || [
        request.employee_name,
        request.leave_type.name,
        request.reason,
        request.status.replaceAll('_', ' '),
      ].some((value) => value?.toLocaleLowerCase().includes(query))
      const matchesDates = (
        (!requestFromDate || request.end_date >= requestFromDate)
        && (!requestToDate || request.start_date <= requestToDate)
      )
      return matchesSearch
        && (!requestStatus || request.status === requestStatus)
        && (!requestLeaveType || request.leave_type.name === requestLeaveType)
        && (!requestManager
          || (requestManager === 'unassigned'
            ? !request.assigned_manager_id
            : String(request.assigned_manager_id) === requestManager))
        && matchesDates
    })
    .sort((left, right) => {
      const values = {
        start_date: [left.start_date, right.start_date],
        employee: [left.employee_name, right.employee_name],
        leave_type: [left.leave_type.name, right.leave_type.name],
        status: [left.status, right.status],
        total_days: [left.total_days, right.total_days],
      }[requestSort]
      return typeof values[0] === 'number'
        ? values[0] - values[1]
        : String(values[0]).localeCompare(String(values[1]), undefined, { numeric: true })
    })
  const filteredEmployees = employees
    .filter((employee) => {
      if (employee.role !== 'EMPLOYEE') return false
      const query = employeeSearch.trim().toLocaleLowerCase()
      const managerName = managers.find((manager) => manager.id === employee.manager_id)?.name ?? ''
      return (!query || `${employee.name} ${employee.email} ${managerName}`.toLocaleLowerCase().includes(query))
        && (!employeeManager
          || (employeeManager === 'unassigned'
            ? !employee.manager_id
            : String(employee.manager_id) === employeeManager))
    })
    .sort((left, right) => {
      if (employeeSort === 'manager') {
        const leftManager = managers.find((manager) => manager.id === left.manager_id)?.name ?? ''
        const rightManager = managers.find((manager) => manager.id === right.manager_id)?.name ?? ''
        return leftManager.localeCompare(rightManager) || left.name.localeCompare(right.name)
      }
      return left.name.localeCompare(right.name)
    })
  const pageSize = 10
  const requestPageCount = Math.max(1, Math.ceil(filteredRequests.length / pageSize))
  const employeePageCount = Math.max(1, Math.ceil(filteredEmployees.length / pageSize))
  const visibleRequests = filteredRequests.slice((requestPage - 1) * pageSize, requestPage * pageSize)
  const visibleEmployees = filteredEmployees.slice((employeePage - 1) * pageSize, employeePage * pageSize)

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">HUMAN RESOURCES</div>
          <h1>Organization leave administration</h1>
          <p>Review requests, maintain leave policies, and manage reporting assignments.</p>
        </div>
        <div className="page-heading-actions"><PageExport /></div>
      </div>
      <ToastNotification kind="error" message={error} onDismiss={dismissError} />
      <ToastNotification message={notice} onDismiss={dismissNotice} />
      {loading ? <div className="page-loading" role="status">Loading HR workspace…</div> : (
        <>
          <div className="row g-3 mb-4">
            {[
              ['Employees', dashboard?.total_employees, 'employees'],
              ['Managers', dashboard?.total_managers, 'manager'],
              ['Pending requests', dashboard?.pending_requests, 'pending'],
              ['Awaiting manager assignment', dashboard?.requests_requiring_assignment, 'assignment'],
            ].map(([label, count, icon]) => (
              <div className="col-6 col-xl-3" key={label}>
                <SummaryCard className="summary-card-compact" icon={icon} label={label}>
                  <strong>{count ?? 0}</strong>
                </SummaryCard>
              </div>
            ))}
          </div>

          <section className="content-card mb-4">
            <div className="section-heading">
              <div><h2>Organization requests</h2><p>HR may reject requests already approved by a manager.</p></div>
            </div>
            <div className="leave-table-tools" data-export-ignore>
              <input
                aria-label="Search organization requests"
                className="form-control form-control-sm"
                onChange={(event) => {
                  setRequestSearch(event.target.value)
                  setRequestPage(1)
                }}
                placeholder="Search employee or request"
                type="search"
                value={requestSearch}
              />
              <select
                aria-label="Filter organization requests by status"
                className="form-select form-select-sm"
                onChange={(event) => {
                  setRequestStatus(event.target.value)
                  setRequestPage(1)
                }}
                value={requestStatus}
              >
                <option value="">All statuses</option>
                {requestStatuses.map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}
              </select>
              <select
                aria-label="Filter organization requests by leave type"
                className="form-select form-select-sm"
                onChange={(event) => {
                  setRequestLeaveType(event.target.value)
                  setRequestPage(1)
                }}
                value={requestLeaveType}
              >
                <option value="">All leave types</option>
                {requestLeaveTypes.map((type) => <option key={type} value={type}>{type}</option>)}
              </select>
              <select
                aria-label="Filter organization requests by reporting manager"
                className="form-select form-select-sm"
                onChange={(event) => {
                  setRequestManager(event.target.value)
                  setRequestPage(1)
                }}
                value={requestManager}
              >
                <option value="">All reporting managers</option>
                <option value="unassigned">Unassigned</option>
                {managers.map((manager) => <option key={manager.id} value={manager.id}>{manager.name}</option>)}
              </select>
              <label>
                <span className="visually-hidden">Requests on or after</span>
                <input
                  aria-label="Requests on or after"
                  className="form-control form-control-sm"
                  onChange={(event) => {
                    setRequestFromDate(event.target.value)
                    setRequestPage(1)
                  }}
                  type="date"
                  value={requestFromDate}
                />
              </label>
              <label>
                <span className="visually-hidden">Requests on or before</span>
                <input
                  aria-label="Requests on or before"
                  className="form-control form-control-sm"
                  onChange={(event) => {
                    setRequestToDate(event.target.value)
                    setRequestPage(1)
                  }}
                  type="date"
                  value={requestToDate}
                />
              </label>
              <select
                aria-label="Sort organization requests by"
                className="form-select form-select-sm"
                onChange={(event) => setRequestSort(event.target.value)}
                value={requestSort}
              >
                <option value="start_date">Sort: leave date</option>
                <option value="employee">Sort: employee</option>
                <option value="leave_type">Sort: leave type</option>
                <option value="status">Sort: status</option>
                <option value="total_days">Sort: duration</option>
              </select>
              <button
                className="btn btn-sm btn-outline-secondary"
                disabled={!requestSearch && !requestStatus && !requestLeaveType && !requestManager && !requestFromDate && !requestToDate}
                onClick={() => {
                  setRequestSearch('')
                  setRequestStatus('')
                  setRequestLeaveType('')
                  setRequestManager('')
                  setRequestFromDate('')
                  setRequestToDate('')
                  setRequestPage(1)
                }}
                type="button"
              >
                Clear filters
              </button>
              <span aria-live="polite" className="leave-table-count">
                {filteredRequests.length} matching {filteredRequests.length === 1 ? 'request' : 'requests'}
              </span>
            </div>
            <table data-export-csv hidden>
              <thead><tr><th>Request</th><th>Employee</th><th>Leave type</th><th>Start date</th><th>End date</th><th>Days</th><th>Reason</th><th>Status</th><th>Assigned manager</th></tr></thead>
              <tbody>{filteredRequests.map((request) => (
                <tr key={request.id}>
                  <td>{request.id}</td>
                  <td>{request.employee_name}</td>
                  <td>{request.leave_type.name}</td>
                  <td>{request.start_date}</td>
                  <td>{request.end_date}</td>
                  <td>{request.total_days}</td>
                  <td>{request.reason}</td>
                  <td>{request.status.replaceAll('_', ' ')}</td>
                  <td>{managers.find((manager) => manager.id === request.assigned_manager_id)?.name ?? 'Unassigned'}</td>
                </tr>
              ))}</tbody>
            </table>
            <div className="table-responsive">
              <table className="table align-middle leave-table">
                <thead><tr><th>Employee</th><th>Leave type</th><th>Dates</th><th>Days</th><th>Status</th><th>Timeline</th><th>Actions</th></tr></thead>
                <tbody>
                  {visibleRequests.map((request) => (
                    <Fragment key={request.id}>
                    <tr>
                      <td>{request.employee_name}</td>
                      <td>{request.leave_type.name}</td>
                      <td>{request.start_date} – {request.end_date}</td>
                      <td>{request.total_days}</td>
                      <td><span className="status-badge">{request.status.replaceAll('_', ' ')}</span></td>
                      <td>
                        <button
                          aria-expanded={expandedRequestId === request.id}
                          className="btn btn-sm btn-link p-0"
                          onClick={() => setExpandedRequestId((current) => current === request.id ? null : request.id)}
                          type="button"
                        >
                          {expandedRequestId === request.id ? 'Hide' : 'View'}
                        </button>
                      </td>
                      <td>
                        {request.requires_manager_assignment && request.status === 'PENDING' && (
                          <div className="d-flex gap-2">
                            <select
                              aria-label={`Assign request ${request.id} to manager`}
                              className="form-select form-select-sm"
                              onChange={(event) => setRequestManagerIds({
                                ...requestManagerIds,
                                [request.id]: event.target.value,
                              })}
                              value={requestManagerIds[request.id] ?? ''}
                            >
                              <option value="">Choose manager</option>
                              {managers.map((manager) => <option key={manager.id} value={manager.id}>{manager.name}</option>)}
                            </select>
                            <button className="btn btn-sm btn-outline-primary" onClick={() => assignRequest(request)} type="button">Assign</button>
                          </div>
                        )}
                        {request.status === 'MANAGER_APPROVED' && (
                          <button className="btn btn-sm btn-outline-danger" onClick={() => reviewRequest(request)} type="button">HR reject</button>
                        )}
                      </td>
                    </tr>
                    {expandedRequestId === request.id && (
                      <tr className="leave-timeline-row" key={`timeline-${request.id}`}>
                        <td colSpan={7}>
                          <ol className="leave-timeline">
                            <li>
                              <strong>Submitted</strong>
                              <span>{new Date(request.created_at).toLocaleString()}</span>
                            </li>
                            {request.manager_decided_at && (
                              <li>
                                <strong>Manager {request.status === 'MANAGER_REJECTED' ? 'rejected' : 'approved'}</strong>
                                <span>{request.manager_decider_name || `Manager #${request.manager_decided_by}`} · {new Date(request.manager_decided_at).toLocaleString()}</span>
                                {request.manager_rejection_reason && <span>Reason: {request.manager_rejection_reason}</span>}
                              </li>
                            )}
                            {request.hr_reviewed_at && (
                              <li>
                                <strong>HR rejected</strong>
                                <span>{request.hr_reviewer_name || `HR #${request.hr_reviewed_by}`} · {new Date(request.hr_reviewed_at).toLocaleString()}</span>
                                {request.hr_rejection_reason && <span>Reason: {request.hr_rejection_reason}</span>}
                              </li>
                            )}
                          </ol>
                        </td>
                      </tr>
                    )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
              {!requests.length && <div className="empty-state">No leave requests have been submitted.</div>}
              {!!requests.length && !filteredRequests.length && <div className="empty-state">No requests match these filters.</div>}
            </div>
            {requestPageCount > 1 && (
              <nav aria-label="Organization request pagination" className="leave-table-pagination" data-export-ignore>
                <button className="btn btn-sm btn-outline-secondary" disabled={requestPage === 1} onClick={() => setRequestPage((current) => current - 1)} type="button">Previous</button>
                <span aria-live="polite">Page {requestPage} of {requestPageCount}</span>
                <button className="btn btn-sm btn-outline-secondary" disabled={requestPage === requestPageCount} onClick={() => setRequestPage((current) => current + 1)} type="button">Next</button>
              </nav>
            )}
          </section>

          <section className="content-card mb-4">
            <div className="section-heading"><div><h2>Employee reporting lines</h2><p>New requests route to the selected manager.</p></div></div>
            <div className="leave-table-tools" data-export-ignore>
              <input
                aria-label="Search employees or reporting managers"
                className="form-control form-control-sm"
                onChange={(event) => {
                  setEmployeeSearch(event.target.value)
                  setEmployeePage(1)
                }}
                placeholder="Search employee or manager"
                type="search"
                value={employeeSearch}
              />
              <select
                aria-label="Filter employees by reporting manager"
                className="form-select form-select-sm"
                onChange={(event) => {
                  setEmployeeManager(event.target.value)
                  setEmployeePage(1)
                }}
                value={employeeManager}
              >
                <option value="">All reporting managers</option>
                <option value="unassigned">Unassigned</option>
                {managers.map((manager) => <option key={manager.id} value={manager.id}>{manager.name}</option>)}
              </select>
              <select
                aria-label="Sort employees by"
                className="form-select form-select-sm"
                onChange={(event) => setEmployeeSort(event.target.value)}
                value={employeeSort}
              >
                <option value="name">Sort: employee</option>
                <option value="manager">Sort: reporting manager</option>
              </select>
              <button
                className="btn btn-sm btn-outline-secondary"
                disabled={!employeeSearch && !employeeManager}
                onClick={() => {
                  setEmployeeSearch('')
                  setEmployeeManager('')
                  setEmployeePage(1)
                }}
                type="button"
              >
                Clear filters
              </button>
              <span aria-live="polite" className="leave-table-count">
                {filteredEmployees.length} matching {filteredEmployees.length === 1 ? 'employee' : 'employees'}
              </span>
            </div>
            <table data-export-csv hidden>
              <thead><tr><th>Employee</th><th>Email</th><th>Reporting manager</th></tr></thead>
              <tbody>{filteredEmployees.map((employee) => (
                <tr key={employee.id}>
                  <td>{employee.name}</td>
                  <td>{employee.email}</td>
                  <td>{managers.find((manager) => manager.id === employee.manager_id)?.name ?? 'Unassigned'}</td>
                </tr>
              ))}</tbody>
            </table>
            <div className="table-responsive">
              <table className="table align-middle">
                <thead><tr><th>Employee</th><th>Email</th><th>Manager</th></tr></thead>
                <tbody>{visibleEmployees.map((employee) => (
                  <tr key={employee.id}>
                    <td>{employee.name}</td>
                    <td>{employee.email}</td>
                    <td>
                      <select
                        aria-label={`Reporting manager for ${employee.name}`}
                        className="form-select"
                        onChange={(event) => updateManager(employee, event.target.value)}
                        value={employee.manager_id ?? ''}
                      >
                        <option value="">Unassigned</option>
                        {managers.map((manager) => <option key={manager.id} value={manager.id}>{manager.name}</option>)}
                      </select>
                    </td>
                  </tr>
                ))}</tbody>
              </table>
              {!filteredEmployees.length && <div className="empty-state">No employees match these filters.</div>}
            </div>
            {employeePageCount > 1 && (
              <nav aria-label="Employee pagination" className="leave-table-pagination" data-export-ignore>
                <button className="btn btn-sm btn-outline-secondary" disabled={employeePage === 1} onClick={() => setEmployeePage((current) => current - 1)} type="button">Previous</button>
                <span aria-live="polite">Page {employeePage} of {employeePageCount}</span>
                <button className="btn btn-sm btn-outline-secondary" disabled={employeePage === employeePageCount} onClick={() => setEmployeePage((current) => current + 1)} type="button">Next</button>
              </nav>
            )}
          </section>

          <section className="content-card mb-4">
            <div className="section-heading"><div><h2>Leave policies</h2><p>Manage calendar-year entitlement and balance-pool settings.</p></div></div>
            <div className="table-responsive">
              <table className="table align-middle">
                <thead><tr><th>Policy</th><th>Code</th><th>Annual days</th><th>Balance pool</th><th>State</th><th /></tr></thead>
                <tbody>{policies.map((item) => (
                  <tr key={item.id}>
                    <td>{item.name}</td><td>{item.code}</td><td>{item.annual_entitlement ?? '—'}</td>
                    <td>{item.balance_pool_key ?? 'No balance deduction'}</td><td>{item.active ? 'Active' : 'Inactive'}</td>
                    <td><button className="btn btn-sm btn-outline-secondary" onClick={() => {
                      setEditingPolicyId(item.id)
                      setPolicy({
                        ...item,
                        name: item.name,
                        code: item.code,
                        description: item.description,
                        annual_entitlement: item.annual_entitlement ?? '',
                        max_days_per_request: item.max_days_per_request ?? '',
                        balance_pool_key: item.balance_pool_key ?? '',
                        active: item.active,
                      })
                    }} type="button">Edit</button></td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
            <form className="row g-3 border-top pt-4 mt-2" onSubmit={savePolicy}>
              <div className="col-md-3"><label className="form-label" htmlFor="policy-name">Policy name</label><input className="form-control" id="policy-name" onChange={(e) => setPolicy({ ...policy, name: e.target.value })} required value={policy.name} /></div>
              <div className="col-md-2"><label className="form-label" htmlFor="policy-code">Code</label><input className="form-control" id="policy-code" onChange={(e) => setPolicy({ ...policy, code: e.target.value.toUpperCase() })} pattern="[A-Z0-9_]+" required value={policy.code} /></div>
              <div className="col-md-2"><label className="form-label" htmlFor="policy-days">Annual days</label><input className="form-control" id="policy-days" min="0" onChange={(e) => setPolicy({ ...policy, annual_entitlement: e.target.value })} type="number" value={policy.annual_entitlement} /></div>
              <div className="col-md-2"><label className="form-label" htmlFor="policy-max">Maximum per request</label><input className="form-control" id="policy-max" min="1" onChange={(e) => setPolicy({ ...policy, max_days_per_request: e.target.value })} type="number" value={policy.max_days_per_request} /></div>
              <div className="col-md-3"><label className="form-label" htmlFor="policy-pool">Balance pool key</label><input className="form-control" id="policy-pool" onChange={(e) => setPolicy({ ...policy, balance_pool_key: e.target.value.toUpperCase() })} value={policy.balance_pool_key} /></div>
              <div className="col-md-3"><label className="form-label" htmlFor="policy-entitlement">Entitlement type</label><select className="form-select" id="policy-entitlement" onChange={(e) => setPolicy({ ...policy, entitlement_type: e.target.value })} value={policy.entitlement_type}><option value="ANNUAL">Annual</option><option value="EVENT">Event-based</option><option value="EARNED">Earned</option><option value="UNPAID">Unpaid</option><option value="ELIGIBILITY">Eligibility-based</option></select></div>
              <div className="col-md-3"><label className="form-label" htmlFor="policy-notice">Minimum advance working days</label><input className="form-control" id="policy-notice" min="0" onChange={(e) => setPolicy({ ...policy, minimum_advance_working_days: e.target.value })} type="number" value={policy.minimum_advance_working_days} /></div>
              <div className="col-md-3"><label className="form-label" htmlFor="policy-service">Minimum service days</label><input className="form-control" id="policy-service" min="0" onChange={(e) => setPolicy({ ...policy, minimum_service_days: e.target.value })} type="number" value={policy.minimum_service_days} /></div>
              <div className="col-md-3"><label className="form-label" htmlFor="policy-event-limit">Events per year</label><input className="form-control" id="policy-event-limit" min="1" onChange={(e) => setPolicy({ ...policy, event_limit_per_year: e.target.value })} type="number" value={policy.event_limit_per_year} /></div>
              <div className="col-md-3"><label className="form-label" htmlFor="policy-doc-days">Document threshold days</label><input className="form-control" id="policy-doc-days" min="1" onChange={(e) => setPolicy({ ...policy, documentation_threshold_days: e.target.value })} type="number" value={policy.documentation_threshold_days} /></div>
              <div className="col-md-3"><label className="form-label" htmlFor="policy-carry">Maximum carry-forward days</label><input className="form-control" id="policy-carry" min="0" onChange={(e) => setPolicy({ ...policy, maximum_carry_forward_days: e.target.value })} type="number" value={policy.maximum_carry_forward_days} /></div>
              <div className="col-12 d-flex flex-wrap gap-3">
                {[
                  ['paid', 'Paid leave'],
                  ['requires_document', 'Requires supporting document'],
                  ['retrospective_allowed', 'Allow retrospective requests'],
                  ['carry_forward_allowed', 'Allow carry forward'],
                  ['accrues_over_time', 'Accrues over time'],
                  ['balance_deduction', 'Deduct from balance'],
                  ['count_weekends', 'Count weekends'],
                  ['count_holidays', 'Count holidays'],
                  ['active', 'Policy is active'],
                ].map(([key, label]) => (
                  <label className="form-check" key={key}>
                    <input checked={Boolean(policy[key])} className="form-check-input" onChange={(e) => setPolicy({ ...policy, [key]: e.target.checked })} type="checkbox" />
                    <span className="form-check-label">{label}</span>
                  </label>
                ))}
              </div>
              <div className="col-12 d-flex gap-2"><button className="btn btn-primary" type="submit">{editingPolicyId ? 'Update policy' : 'Create policy'}</button>{editingPolicyId && <button className="btn btn-outline-secondary" onClick={() => { setEditingPolicyId(null); setPolicy(emptyPolicy) }} type="button">Cancel edit</button>}</div>
            </form>
          </section>

          <section className="content-card mb-4">
            <div className="section-heading"><div><h2>Employee entitlements</h2><p>Assign a policy balance for a specific calendar-year period.</p></div></div>
            <form className="row g-3 align-items-end" onSubmit={assignBalance}>
              <div className="col-md-3"><label className="form-label" htmlFor="balance-employee">Employee</label><select className="form-select" id="balance-employee" onChange={(e) => setBalanceEmployeeId(e.target.value)} required value={balanceEmployeeId}><option value="">Choose employee</option>{employees.filter((item) => item.role === 'EMPLOYEE').map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></div>
              <div className="col-md-3"><label className="form-label" htmlFor="balance-policy">Leave policy</label><select className="form-select" id="balance-policy" onChange={(e) => setBalancePolicyId(e.target.value)} required value={balancePolicyId}><option value="">Choose policy</option>{policies.filter((item) => item.active && item.balance_pool_key).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></div>
              <div className="col-md-2"><label className="form-label" htmlFor="balance-days">Entitled days</label><input className="form-control" id="balance-days" min="0" onChange={(e) => setBalanceDays(e.target.value)} required type="number" value={balanceDays} /></div>
              <div className="col-md-2"><label className="form-label" htmlFor="balance-start">Period starts</label><input className="form-control" id="balance-start" onChange={(e) => setBalancePeriodStart(e.target.value)} required type="date" value={balancePeriodStart} /></div>
              <div className="col-md-2"><label className="form-label" htmlFor="balance-end">Period ends</label><input className="form-control" id="balance-end" onChange={(e) => setBalancePeriodEnd(e.target.value)} required type="date" value={balancePeriodEnd} /></div>
              <div className="col-12"><button className="btn btn-primary" type="submit">Save entitlement</button></div>
            </form>
          </section>

          <section className="content-card">
            <div className="section-heading"><div><h2>Backup managers</h2><p>Configure eligible backup approvers before a manager schedules delegation.</p></div></div>
            <form className="row g-3 align-items-end mb-4" onSubmit={saveBackup}>
              <div className="col-md-5"><label className="form-label" htmlFor="primary-manager">Primary manager</label><select className="form-select" id="primary-manager" onChange={(e) => setBackupManagerId(e.target.value)} required value={backupManagerId}><option value="">Choose manager</option>{managers.map((manager) => <option key={manager.id} value={manager.id}>{manager.name}</option>)}</select></div>
              <div className="col-md-5"><label className="form-label" htmlFor="backup-manager">Backup manager</label><select className="form-select" id="backup-manager" onChange={(e) => setBackupId(e.target.value)} required value={backupId}><option value="">Choose manager</option>{managers.filter((manager) => String(manager.id) !== backupManagerId).map((manager) => <option key={manager.id} value={manager.id}>{manager.name}</option>)}</select></div>
              <div className="col-md-2"><button className="btn btn-primary w-100" type="submit">Assign</button></div>
            </form>
            <ul className="list-group list-group-flush">
              {backups.map((item) => (
                <li className="list-group-item" key={item.id}>
                  {employees.find((employee) => employee.id === item.manager_id)?.name ?? `Manager ${item.manager_id}`}
                  {' → '}
                  {employees.find((employee) => employee.id === item.backup_manager_id)?.name ?? `Manager ${item.backup_manager_id}`}
                  {' · '}{item.is_active ? 'Active' : 'Inactive'}
                </li>
              ))}
            </ul>
          </section>

          <section className="content-card mt-4">
            <div className="section-heading"><div><h2>Organization holidays</h2><p>Active holidays affect policy-based leave duration calculations.</p></div></div>
            <form className="row g-3 align-items-end mb-3" onSubmit={addHoliday}>
              <div className="col-md-4"><label className="form-label" htmlFor="holiday-date">Date</label><input className="form-control" id="holiday-date" onChange={(event) => setHolidayDate(event.target.value)} required type="date" value={holidayDate} /></div>
              <div className="col-md-6"><label className="form-label" htmlFor="holiday-name">Holiday name</label><input className="form-control" id="holiday-name" maxLength="120" onChange={(event) => setHolidayName(event.target.value)} required value={holidayName} /></div>
              <div className="col-md-2"><button className="btn btn-primary w-100" type="submit">Add holiday</button></div>
            </form>
            <div className="table-responsive">
              <table className="table align-middle"><thead><tr><th>Date</th><th>Name</th><th>State</th><th /></tr></thead>
                <tbody>{holidays.map((holiday) => (
                  <tr key={holiday.id}>
                    <td>{holiday.holiday_date}</td><td>{holiday.name}</td><td>{holiday.active ? 'Active' : 'Inactive'}</td>
                    <td><button className="btn btn-sm btn-outline-secondary" onClick={() => toggleHoliday(holiday)} type="button">{holiday.active ? 'Deactivate' : 'Activate'}</button></td>
                  </tr>
                ))}</tbody>
              </table>
              {!holidays.length && <div className="empty-state">No holidays configured.</div>}
            </div>
          </section>

          <section className="content-card mt-4">
            <div className="section-heading"><div><h2>Active sessions</h2><p>Revoke abandoned or compromised sessions with an audit reason.</p></div></div>
            <div className="table-responsive">
              <table className="table align-middle">
                <thead><tr><th>User</th><th>Role</th><th>Started</th><th>Last activity</th><th /></tr></thead>
                <tbody>{sessions.map((session) => (
                  <tr key={session.session_id}>
                    <td>{session.user_name}</td><td>{session.user_role}</td>
                    <td>{new Date(session.created_at).toLocaleString()}</td>
                    <td>{new Date(session.last_activity_at).toLocaleString()}</td>
                    <td><button className="btn btn-sm btn-outline-danger" onClick={() => revokeSession(session)} type="button">Revoke</button></td>
                  </tr>
                ))}</tbody>
              </table>
              {!sessions.length && <div className="empty-state">No active sessions to show.</div>}
            </div>
          </section>
        </>
      )}
    </>
  )
}

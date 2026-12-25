import { useMemo, useState } from 'react'
import StatusBadge from './StatusBadge'

function formatDate(value) {
  return new Date(`${value}T00:00:00`).toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

export default function LeaveTable({
  requests,
  showEmployee = false,
  onDecision,
  processingId,
  filterable = true,
}) {
  const [query, setQuery] = useState('')
  const [leaveTypeFilter, setLeaveTypeFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [startDateFilter, setStartDateFilter] = useState('')
  const [endDateFilter, setEndDateFilter] = useState('')
  const [sortBy, setSortBy] = useState('start_date')
  const [sortDescending, setSortDescending] = useState(true)
  const [page, setPage] = useState(1)
  const pageSize = 10
  const leaveTypes = [...new Set(requests.map((request) => request.leave_type.name))].sort()
  const statuses = [...new Set(requests.map((request) => request.status))].sort()
  const filteredRequests = useMemo(() => {
    const normalizedQuery = query.trim().toLocaleLowerCase()
    const filtered = requests.filter((request) => {
      const matchesQuery = !normalizedQuery || [
        request.employee_name,
        request.leave_type.name,
        request.reason,
        request.status.replaceAll('_', ' '),
      ].some((value) => value?.toLocaleLowerCase().includes(normalizedQuery))
      const matchesDates = (
        (!startDateFilter || request.end_date >= startDateFilter)
        && (!endDateFilter || request.start_date <= endDateFilter)
      )
      return matchesQuery
        && (!leaveTypeFilter || request.leave_type.name === leaveTypeFilter)
        && (!statusFilter || request.status === statusFilter)
        && matchesDates
    })
    const getValue = (request) => ({
      created_at: request.created_at,
      employee: request.employee_name ?? '',
      leave_type: request.leave_type.name,
      start_date: request.start_date,
      status: request.status,
      total_days: request.total_days,
    })[sortBy]
    return filtered.sort((left, right) => {
      const leftValue = getValue(left)
      const rightValue = getValue(right)
      const comparison = typeof leftValue === 'number'
        ? leftValue - rightValue
        : String(leftValue).localeCompare(String(rightValue), undefined, { numeric: true })
      return sortDescending ? -comparison : comparison
    })
  }, [requests, query, leaveTypeFilter, statusFilter, startDateFilter, endDateFilter, sortBy, sortDescending])

  if (!requests.length) {
    return <div className="empty-state">No leave requests to show yet.</div>
  }

  const pageCount = Math.max(1, Math.ceil(filteredRequests.length / pageSize))
  const visibleRequests = filteredRequests.slice((page - 1) * pageSize, page * pageSize)
  const hasFilters = Boolean(
    query || leaveTypeFilter || statusFilter || startDateFilter || endDateFilter,
  )

  return (
    <>
      {filterable && (
        <div className="leave-table-tools" data-export-ignore>
          <label className="leave-table-search">
            <span className="visually-hidden">Search leave requests</span>
            <input
              aria-label="Search leave requests"
              className="form-control form-control-sm"
              onChange={(event) => {
                setQuery(event.target.value)
                setPage(1)
              }}
              placeholder={showEmployee ? 'Search employee or request' : 'Search leave requests'}
              type="search"
              value={query}
            />
          </label>
          <select
            aria-label="Filter by leave type"
            className="form-select form-select-sm"
            onChange={(event) => {
              setLeaveTypeFilter(event.target.value)
              setPage(1)
            }}
            value={leaveTypeFilter}
          >
            <option value="">All leave types</option>
            {leaveTypes.map((type) => <option key={type} value={type}>{type}</option>)}
          </select>
          <select
            aria-label="Filter by leave status"
            className="form-select form-select-sm"
            onChange={(event) => {
              setStatusFilter(event.target.value)
              setPage(1)
            }}
            value={statusFilter}
          >
            <option value="">All statuses</option>
            {statuses.map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}
          </select>
          <label>
            <span className="visually-hidden">Requests ending on or after</span>
            <input
              aria-label="Requests ending on or after"
              className="form-control form-control-sm"
              onChange={(event) => {
                setStartDateFilter(event.target.value)
                setPage(1)
              }}
              title="Requests on or after this date"
              type="date"
              value={startDateFilter}
            />
          </label>
          <label>
            <span className="visually-hidden">Requests starting on or before</span>
            <input
              aria-label="Requests starting on or before"
              className="form-control form-control-sm"
              onChange={(event) => {
                setEndDateFilter(event.target.value)
                setPage(1)
              }}
              title="Requests on or before this date"
              type="date"
              value={endDateFilter}
            />
          </label>
          <select
            aria-label="Sort requests by"
            className="form-select form-select-sm"
            onChange={(event) => setSortBy(event.target.value)}
            value={sortBy}
          >
            <option value="start_date">Sort: leave date</option>
            <option value="created_at">Sort: submitted date</option>
            <option value="total_days">Sort: duration</option>
            <option value="leave_type">Sort: leave type</option>
            <option value="status">Sort: status</option>
            {showEmployee && <option value="employee">Sort: employee</option>}
          </select>
          <button
            aria-label={`Sort ${sortDescending ? 'ascending' : 'descending'}`}
            className="btn btn-sm btn-outline-secondary"
            onClick={() => setSortDescending((descending) => !descending)}
            type="button"
          >
            {sortDescending ? 'Descending' : 'Ascending'}
          </button>
          <button
            className="btn btn-sm btn-outline-secondary"
            disabled={!hasFilters}
            onClick={() => {
              setQuery('')
              setLeaveTypeFilter('')
              setStatusFilter('')
              setStartDateFilter('')
              setEndDateFilter('')
              setPage(1)
            }}
            type="button"
          >
            Clear filters
          </button>
          <span aria-live="polite" className="leave-table-count">
            {filteredRequests.length} matching {filteredRequests.length === 1 ? 'request' : 'requests'}
          </span>
        </div>
      )}
      <table data-export-csv hidden>
        <thead>
          <tr>
            <th>Request</th>
            {showEmployee && <th>Employee</th>}
            <th>Leave type</th>
            <th>Start date</th>
            <th>End date</th>
            <th>Days</th>
            <th>Reason</th>
            <th>Status</th>
            <th>Decision date</th>
          </tr>
        </thead>
        <tbody>
          {filteredRequests.map((request) => (
            <tr key={request.id}>
              <td>{request.id}</td>
              {showEmployee && <td>{request.employee_name}</td>}
              <td>{request.leave_type.name}</td>
              <td>{request.start_date}</td>
              <td>{request.end_date}</td>
              <td>{request.total_days}</td>
              <td>{request.reason}</td>
              <td>{request.status.replaceAll('_', ' ')}</td>
              <td>{request.manager_decided_at ? formatTimestamp(request.manager_decided_at) : ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!visibleRequests.length ? (
        <div className="empty-state">No requests match these filters.</div>
      ) : (
        <LeaveTableRows
          onDecision={onDecision}
          page={page}
          pageCount={pageCount}
          processingId={processingId}
          requests={visibleRequests}
          setPage={setPage}
          showEmployee={showEmployee}
        />
      )}
    </>
  )
}

function LeaveTableRows({
  requests,
  showEmployee,
  onDecision,
  processingId,
  page,
  pageCount,
  setPage,
}) {
  const [expandedIds, setExpandedIds] = useState([])
  const columnCount = 7 + Number(showEmployee) + Number(Boolean(onDecision))

  function toggleDetails(id) {
    setExpandedIds((current) => (
      current.includes(id) ? current.filter((value) => value !== id) : [...current, id]
    ))
  }

  return (
    <>
      <div className="table-responsive">
        <table className="table align-middle leave-table">
          <thead>
            <tr>
              <th>Request</th>
              {showEmployee && <th>Employee</th>}
              <th>Leave type</th>
              <th>Dates</th>
              <th>Days</th>
              <th>Reason</th>
              <th>Status</th>
              <th>Decision date</th>
              <th>Timeline</th>
              {onDecision && <th aria-label="Actions" />}
            </tr>
          </thead>
          <tbody>
            {requests.map((request) => (
              <RequestRows
                columnCount={columnCount + 1}
                expanded={expandedIds.includes(request.id)}
                key={request.id}
                onDecision={onDecision}
                onToggleDetails={() => toggleDetails(request.id)}
                processingId={processingId}
                request={request}
                showEmployee={showEmployee}
              />
            ))}
          </tbody>
        </table>
      </div>
      {pageCount > 1 && (
        <nav aria-label="Leave requests pagination" className="leave-table-pagination" data-export-ignore>
          <button
            className="btn btn-sm btn-outline-secondary"
            disabled={page === 1}
            onClick={() => setPage((current) => current - 1)}
            type="button"
          >
            Previous
          </button>
          <span aria-live="polite">Page {page} of {pageCount}</span>
          <button
            className="btn btn-sm btn-outline-secondary"
            disabled={page === pageCount}
            onClick={() => setPage((current) => current + 1)}
            type="button"
          >
            Next
          </button>
        </nav>
      )}
    </>
  )
}

function formatTimestamp(value) {
  return new Date(value).toLocaleString()
}

function RequestRows({
  request,
  showEmployee,
  onDecision,
  processingId,
  expanded,
  onToggleDetails,
  columnCount,
}) {
  return (
    <>
      <tr>
        <td className="text-muted">#{request.id}</td>
        {showEmployee && <td className="fw-semibold">{request.employee_name}</td>}
        <td>{request.leave_type.name}</td>
        <td className="date-range">
          {formatDate(request.start_date)}
          <span>to</span>
          {formatDate(request.end_date)}
        </td>
        <td>{request.total_days}</td>
        <td className="reason-cell" title={request.reason}>
          {request.reason}
          {(request.manager_rejection_reason || request.hr_rejection_reason) && (
            <small className="d-block text-danger mt-1">
              Decision reason: {request.hr_rejection_reason || request.manager_rejection_reason}
            </small>
          )}
        </td>
        <td><StatusBadge status={request.status} /></td>
        <td className="text-muted">
          {request.manager_decided_at ? new Date(request.manager_decided_at).toLocaleDateString() : '—'}
        </td>
        <td>
          <button
            aria-expanded={expanded}
            className="btn btn-sm btn-link p-0"
            onClick={onToggleDetails}
            type="button"
          >
            {expanded ? 'Hide' : 'View'}
          </button>
        </td>
        {onDecision && (
          <td>
            {request.status === 'PENDING' && (
              <div className="d-flex gap-2">
                <button
                  className="btn btn-sm btn-success"
                  type="button"
                  disabled={processingId === request.id}
                  onClick={() => onDecision(request, 'approve')}
                >
                  Approve
                </button>
                <button
                  className="btn btn-sm btn-outline-danger"
                  type="button"
                  disabled={processingId === request.id}
                  onClick={() => onDecision(request, 'reject')}
                >
                  Reject
                </button>
              </div>
            )}
          </td>
        )}
      </tr>
      {expanded && (
        <tr className="leave-timeline-row">
          <td colSpan={columnCount}>
            <ol className="leave-timeline">
              <li>
                <strong>Submitted</strong>
                <span>{formatTimestamp(request.created_at)}</span>
              </li>
              {request.manager_decided_at && (
                <li>
                  <strong>Manager {request.status === 'MANAGER_REJECTED' ? 'rejected' : 'approved'}</strong>
                  <span>{request.manager_decider_name || `Manager #${request.manager_decided_by}`} · {formatTimestamp(request.manager_decided_at)}</span>
                  {request.manager_rejection_reason && <span>Reason: {request.manager_rejection_reason}</span>}
                </li>
              )}
              {request.hr_reviewed_at && (
                <li>
                  <strong>HR rejected</strong>
                  <span>{request.hr_reviewer_name || `HR #${request.hr_reviewed_by}`} · {formatTimestamp(request.hr_reviewed_at)}</span>
                  {request.hr_rejection_reason && <span>Reason: {request.hr_rejection_reason}</span>}
                </li>
              )}
            </ol>
          </td>
        </tr>
      )}
    </>
  )
}

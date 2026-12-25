import { useEffect, useState } from 'react'
import { useAuth } from '../context/useAuth'
import api, { getErrorMessage } from '../services/api'
import PageExport from '../components/PageExport'

const statuses = [
  ['PENDING', 'Pending'],
  ['MANAGER_APPROVED', 'Manager approved'],
  ['MANAGER_REJECTED', 'Manager rejected'],
  ['HR_REJECTED', 'HR rejected'],
]

function dateKey(value) {
  return [
    value.getFullYear(),
    String(value.getMonth() + 1).padStart(2, '0'),
    String(value.getDate()).padStart(2, '0'),
  ].join('-')
}

function fromDateKey(value) {
  const [year, month, day] = value.split('-').map(Number)
  return new Date(year, month - 1, day)
}

function dateDistance(start, end) {
  const startUtc = Date.UTC(...start.split('-').map(Number).map((part, index) => index === 1 ? part - 1 : part))
  const endUtc = Date.UTC(...end.split('-').map(Number).map((part, index) => index === 1 ? part - 1 : part))
  return Math.round((endUtc - startUtc) / 86_400_000)
}

function displayDate(value) {
  return fromDateKey(value).toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

function statusLabel(status) {
  return statuses.find(([value]) => value === status)?.[1] ?? status.replaceAll('_', ' ')
}

function monthBounds(month) {
  const first = new Date(month.getFullYear(), month.getMonth(), 1)
  const last = new Date(month.getFullYear(), month.getMonth() + 1, 0)
  const gridStart = new Date(first)
  gridStart.setDate(first.getDate() - ((first.getDay() + 6) % 7))
  const gridEnd = new Date(last)
  gridEnd.setDate(last.getDate() + (7 - ((last.getDay() + 6) % 7)) % 7)
  return { first, last, gridStart, gridEnd }
}

export default function LeaveCalendar() {
  const { user } = useAuth()
  const [month, setMonth] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1))
  const [view, setView] = useState('month')
  const [events, setEvents] = useState([])
  const [employees, setEmployees] = useState([])
  const [managers, setManagers] = useState([])
  const [leaveTypes, setLeaveTypes] = useState([])
  const [selectedEvent, setSelectedEvent] = useState(null)
  const [statusFilter, setStatusFilter] = useState('')
  const [employeeFilter, setEmployeeFilter] = useState('')
  const [managerFilter, setManagerFilter] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [error, setError] = useState('')
  const [loadedRequestKey, setLoadedRequestKey] = useState(null)

  const { first, last, gridStart, gridEnd } = monthBounds(month)
  const startDate = dateKey(first)
  const endDate = dateKey(last)
  const requestKey = JSON.stringify({
    start_date: startDate,
    end_date: endDate,
    ...(statusFilter && statusFilter !== 'ALL' && { status: statusFilter }),
    ...(statusFilter === 'ALL' && { include_rejected: true }),
    ...(typeFilter && { leave_type_id: Number(typeFilter) }),
    ...(employeeFilter && { employee_id: Number(employeeFilter) }),
    ...(managerFilter && { manager_id: Number(managerFilter) }),
  })
  const isLoading = loadedRequestKey !== requestKey
  const visibleEvents = isLoading ? [] : events
  const hasNoMatchingEvents = !isLoading && visibleEvents.length === 0
  const monthDays = Array.from({ length: last.getDate() }, (_value, index) => index + 1)
  const calendarDays = []
  for (const day = new Date(gridStart); day <= gridEnd; day.setDate(day.getDate() + 1)) {
    calendarDays.push(new Date(day))
  }

  useEffect(() => {
    let active = true
    api.get('/leaves/calendar/leave-types')
      .then(({ data }) => {
        if (active) setLeaveTypes(data)
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError))
      })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (user.role !== 'HR') return
    let active = true
    api.get('/hr/employees')
      .then(({ data }) => {
        if (!active) return
        setEmployees(data.filter((employee) => employee.role === 'EMPLOYEE'))
        setManagers(data.filter((employee) => employee.role === 'MANAGER'))
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError))
      })
    return () => { active = false }
  }, [user.role])

  useEffect(() => {
    let active = true
    api.get('/leaves/calendar', { params: JSON.parse(requestKey) })
      .then(({ data }) => {
        if (active) {
          setEvents(data)
          setError('')
        }
      })
      .catch((requestError) => {
        if (active) {
          setEvents([])
          setError(getErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) setLoadedRequestKey(requestKey)
      })
    return () => { active = false }
  }, [requestKey])

  useEffect(() => {
    function closeOnEscape(event) {
      if (event.key === 'Escape') setSelectedEvent(null)
    }
    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [])

  function eventsForDay(day) {
    const key = dateKey(day)
    return visibleEvents.filter((event) => event.start_date <= key && event.end_date >= key)
  }

  const roleDescription = user.role === 'HR'
    ? 'Organization leave schedules'
    : user.role === 'MANAGER'
      ? 'Leave schedules for your assigned team'
      : 'Your personal leave schedule'

  return (
    <section className="leave-calendar-page">
      <div className="page-heading">
        <div>
          <div className="eyebrow">LEAVE PLANNING</div>
          <h1>Leave Calendar</h1>
          <p>{roleDescription}. Shared views omit employee-submitted reasons and documents.</p>
        </div>
        <div className="page-heading-actions"><PageExport /></div>
      </div>

      <section className="content-card calendar-card">
        <div className="calendar-toolbar" data-export-ignore>
          <div className="calendar-view-switch" aria-label="Calendar view">
            <button
              aria-pressed={view === 'month'}
              className={`btn btn-sm ${view === 'month' ? 'btn-primary' : 'btn-outline-secondary'}`}
              onClick={() => setView('month')}
              type="button"
            >
              Monthly calendar
            </button>
            <button
              aria-pressed={view === 'timeline'}
              className={`btn btn-sm ${view === 'timeline' ? 'btn-primary' : 'btn-outline-secondary'}`}
              onClick={() => setView('timeline')}
              type="button"
            >
              Leave timeline
            </button>
          </div>
          <div className="calendar-month-actions">
            <button aria-label="Previous month" className="btn btn-sm btn-outline-secondary" data-export-ignore onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))} type="button">‹</button>
            <strong>{month.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })}</strong>
            <button aria-label="Next month" className="btn btn-sm btn-outline-secondary" data-export-ignore onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))} type="button">›</button>
            <button className="btn btn-sm btn-outline-secondary" data-export-ignore onClick={() => setMonth(new Date(new Date().getFullYear(), new Date().getMonth(), 1))} type="button">Today</button>
          </div>
        </div>

        <div className="calendar-filters" data-export-ignore>
          <label>
            <span>Status</span>
            <select className="form-select form-select-sm" onChange={(event) => setStatusFilter(event.target.value)} value={statusFilter}>
              <option value="">Pending and approved</option>
              {statuses.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              <option value="ALL">All statuses</option>
            </select>
          </label>
          <label>
            <span>Leave type</span>
            <select className="form-select form-select-sm" onChange={(event) => setTypeFilter(event.target.value)} value={typeFilter}>
              <option value="">All leave types</option>
              {leaveTypes.map((type) => <option key={type.id} value={type.id}>{type.name}</option>)}
            </select>
          </label>
          {user.role === 'HR' && (
            <>
              <label>
                <span>Employee</span>
                <select className="form-select form-select-sm" onChange={(event) => setEmployeeFilter(event.target.value)} value={employeeFilter}>
                  <option value="">All employees</option>
                  {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.name}</option>)}
                </select>
              </label>
              <label>
                <span>Reporting manager</span>
                <select className="form-select form-select-sm" onChange={(event) => setManagerFilter(event.target.value)} value={managerFilter}>
                  <option value="">All managers</option>
                  {managers.map((manager) => <option key={manager.id} value={manager.id}>{manager.name}</option>)}
                </select>
              </label>
              <button
                className="btn btn-sm btn-outline-secondary"
                disabled={!employeeFilter && !managerFilter && !statusFilter && !typeFilter}
                onClick={() => {
                  setEmployeeFilter('')
                  setManagerFilter('')
                  setStatusFilter('')
                  setTypeFilter('')
                }}
                type="button"
              >
                Clear filters
              </button>
            </>
          )}
        </div>

        <div className="calendar-legend" aria-label="Leave status legend">
          {statuses.map(([value, label]) => (
            <span key={value}><i className={`calendar-status-dot status-${value.toLowerCase()}`} />{label}</span>
          ))}
        </div>

        {error && <div className="alert alert-danger" role="alert">{error}</div>}
        <table data-export-csv hidden>
          <thead><tr><th>Request</th><th>Employee</th><th>Leave type</th><th>Start date</th><th>End date</th><th>Days</th><th>Status</th></tr></thead>
          <tbody>{events.map((event) => (
            <tr key={event.id}>
              <td>{event.id}</td>
              <td>{event.employee_name || user.name}</td>
              <td>{event.leave_type}</td>
              <td>{event.start_date}</td>
              <td>{event.end_date}</td>
              <td>{event.total_days}</td>
              <td>{statusLabel(event.status)}</td>
            </tr>
          ))}</tbody>
        </table>
        {isLoading && <div className="page-loading" role="status">Loading leave events…</div>}
        {view === 'month' ? (
          <>
            {hasNoMatchingEvents && (
              <p className="calendar-no-events">No leave events match this month and the selected filters.</p>
            )}
            <div className="calendar-grid-scroll">
              <div
                className="calendar-grid"
                data-export-target
                data-export-title="Leave Calendar"
                role="grid"
                aria-label={month.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })}
              >
                {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((day) => <div aria-hidden="true" className="calendar-weekday" key={day}>{day}</div>)}
                {calendarDays.map((day) => {
                  const key = dateKey(day)
                  const dayEvents = eventsForDay(day)
                  return (
                    <div
                      aria-label={`${day.toLocaleDateString()}, ${dayEvents.length} leave events`}
                      className={`calendar-day${day.getMonth() !== month.getMonth() ? ' is-outside-month' : ''}${day.getDay() === 0 || day.getDay() === 6 ? ' is-weekend' : ''}${key === dateKey(new Date()) ? ' is-today' : ''}`}
                      key={key}
                      role="gridcell"
                    >
                      <span className="calendar-day-number">{day.getDate()}</span>
                      <div className="calendar-day-events">
                        {dayEvents.map((event) => (
                          <button
                            className={`calendar-event status-${event.status.toLowerCase()}`}
                            key={event.id}
                            onClick={() => setSelectedEvent(event)}
                            title={`${event.employee_name || user.name}: ${event.leave_type} — ${statusLabel(event.status)}`}
                            type="button"
                          >
                            {event.start_date === key && <strong>{user.role === 'EMPLOYEE' ? event.leave_type : event.employee_name}</strong>}
                            <span>{event.leave_type}</span>
                          </button>
                        ))}
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          </>
        ) : hasNoMatchingEvents ? (
          <div className="empty-state">No leave events match this month and the selected filters.</div>
        ) : isLoading ? null : (
          <div className="leave-timeline-scroll">
            <div className="leave-month-timeline" style={{ gridTemplateColumns: `190px repeat(${monthDays.length}, minmax(30px, 1fr))` }}>
              <div className="timeline-day-heading">Leave request</div>
              {monthDays.map((day) => (
                <div className="timeline-day-heading" key={day}>{day}</div>
              ))}
              {events.map((event) => {
                const visibleStart = event.start_date < startDate ? startDate : event.start_date
                const visibleEnd = event.end_date > endDate ? endDate : event.end_date
                const gridStart = dateDistance(startDate, visibleStart) + 1
                const gridEnd = dateDistance(startDate, visibleEnd) + 2
                return (
                  <div className="timeline-request-row" key={event.id} style={{ gridTemplateColumns: `190px repeat(${monthDays.length}, minmax(30px, 1fr))` }}>
                    <button className="timeline-request-label" onClick={() => setSelectedEvent(event)} type="button">
                      <strong>{user.role === 'EMPLOYEE' ? event.leave_type : event.employee_name}</strong>
                      <span>{event.leave_type} · {statusLabel(event.status)}</span>
                    </button>
                    <div
                      className="timeline-track"
                      style={{
                        backgroundSize: `${100 / monthDays.length}% 100%`,
                        gridTemplateColumns: `repeat(${monthDays.length}, minmax(30px, 1fr))`,
                      }}
                    >
                      <button
                        aria-label={`${event.employee_name || user.name}, ${event.leave_type}, ${displayDate(event.start_date)} to ${displayDate(event.end_date)}`}
                        className={`timeline-event-bar status-${event.status.toLowerCase()}`}
                        onClick={() => setSelectedEvent(event)}
                        style={{ gridColumn: `${gridStart} / ${gridEnd}` }}
                        type="button"
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        )}
      </section>

      {selectedEvent && (
        <div className="calendar-modal-backdrop" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setSelectedEvent(null)
        }}>
          <section aria-labelledby="calendar-event-title" aria-modal="true" className="calendar-event-modal" role="dialog">
            <div className="calendar-modal-header">
              <div>
                <div className="eyebrow">LEAVE REQUEST #{selectedEvent.id}</div>
                <h2 id="calendar-event-title">{selectedEvent.leave_type}</h2>
              </div>
              <button aria-label="Close leave details" className="btn-close" onClick={() => setSelectedEvent(null)} type="button" />
            </div>
            <dl className="calendar-event-details">
              {user.role !== 'EMPLOYEE' && <><dt>Employee</dt><dd>{selectedEvent.employee_name}</dd></>}
              <dt>Status</dt><dd>{statusLabel(selectedEvent.status)}</dd>
              <dt>Dates</dt><dd>{displayDate(selectedEvent.start_date)} – {displayDate(selectedEvent.end_date)}</dd>
              <dt>Total leave days</dt><dd>{selectedEvent.total_days}</dd>
              {selectedEvent.manager_decided_at && (
                <>
                  <dt>Manager decision</dt>
                  <dd>{selectedEvent.manager_decider_name || 'Manager'} · {new Date(selectedEvent.manager_decided_at).toLocaleString()}</dd>
                  {selectedEvent.manager_rejection_reason && (
                    <><dt>Manager rejection reason</dt><dd>{selectedEvent.manager_rejection_reason}</dd></>
                  )}
                </>
              )}
              {selectedEvent.hr_reviewed_at && (
                <>
                  <dt>HR decision</dt>
                  <dd>{selectedEvent.hr_reviewer_name || 'HR'} · {new Date(selectedEvent.hr_reviewed_at).toLocaleString()}</dd>
                  {selectedEvent.hr_rejection_reason && (
                    <><dt>HR rejection reason</dt><dd>{selectedEvent.hr_rejection_reason}</dd></>
                  )}
                </>
              )}
            </dl>
          </section>
        </div>
      )}
    </section>
  )
}

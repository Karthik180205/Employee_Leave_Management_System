import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import LeaveTable from '../components/LeaveTable'
import PageExport from '../components/PageExport'
import SummaryCard from '../components/SummaryCard'
import ToastNotification from '../components/ToastNotification'
import { useAuth } from '../context/useAuth'
import EmployeeChat from '../components/EmployeeChat'
import api, { getErrorMessage } from '../services/api'

const DEFAULT_BALANCE_YEAR = String(new Date().getFullYear())

export default function EmployeeDashboard() {
  const { user } = useAuth()
  const [balance, setBalance] = useState(null)
  const [leaveTypes, setLeaveTypes] = useState([])
  const [balanceYear, setBalanceYear] = useState(DEFAULT_BALANCE_YEAR)
  const [requests, setRequests] = useState([])
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const dismissError = useCallback(() => setError(''), [])

  useEffect(() => {
    let active = true
    Promise.all([
      api.get('/leave-balance'),
      api.get('/leaves/my'),
      api.get('/leave-types'),
    ])
      .then(([balanceResponse, requestsResponse, leaveTypesResponse]) => {
        if (!active) return
        setBalance(balanceResponse.data)
        setRequests(requestsResponse.data)
        setLeaveTypes(leaveTypesResponse.data)
        const years = [...new Set(
          balanceResponse.data.balances.map((item) => item.period_start.slice(0, 4)),
        )]
        setBalanceYear((current) => years.includes(current) ? current : years[0] ?? current)
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => { active = false }
  }, [])

  const availableYears = [...new Set(
    (balance?.balances ?? []).map((item) => item.period_start.slice(0, 4)),
  )].sort()

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">EMPLOYEE DASHBOARD</div>
          <h1>Welcome, {user.name.split(' ')[0]}</h1>
          <p>Here’s your leave overview and latest requests.</p>
        </div>
        <div className="page-heading-actions">
          <PageExport />
          <Link className="btn btn-primary" to="/apply">
            <svg aria-hidden="true" className="page-export-icon" fill="none" viewBox="0 0 18 18">
              <path d="M9 3v12M3 9h12" stroke="currentColor" strokeLinecap="round" strokeWidth="1.7" />
            </svg>
            Apply for leave
          </Link>
        </div>
      </div>
      <ToastNotification kind="error" message={error} onDismiss={dismissError} />
      {isLoading ? (
        <div className="page-loading" role="status">Loading your leave information…</div>
      ) : balance && (
        <section className="leave-balance-section mb-4">
          <div className="section-heading">
            <div>
              <h2>Leave balances</h2>
              <p>Available days by leave category and calendar year.</p>
            </div>
            <label className="balance-year-select">
              <span className="visually-hidden">Balance year</span>
              <select
                aria-label="Balance year"
                className="form-select form-select-sm"
                onChange={(event) => setBalanceYear(event.target.value)}
                value={balanceYear}
              >
                {availableYears.map((year) => <option key={year} value={year}>{year}</option>)}
              </select>
            </label>
          </div>
          <div className="row g-3">
            {leaveTypes.map((policy) => {
              const policyBalance = policy.balance_pool_key
                ? balance.balances.find((item) => (
                  item.pool_key === policy.balance_pool_key
                  && item.period_start.slice(0, 4) === balanceYear
                ))
                : null
              const noAnnualCap = policy.entitlement_type === 'UNPAID'
              return (
                <div className="col-sm-6 col-xl-4" key={policy.id}>
                  <SummaryCard
                    as="article"
                    className={`leave-policy-card ${policyBalance ? 'summary-card-highlight' : ''}`}
                    icon={policy.code === 'LOSS_OF_PAY' ? 'unpaid' : policy.code.toLowerCase()}
                    label={policy.name}
                  >
                    {policyBalance ? (
                      <>
                        <strong>{policyBalance.available_leaves}<small>available</small></strong>
                        <span className="summary-footnote">
                          {policyBalance.used_leaves} of {policyBalance.total_leaves} days used in {balanceYear}
                        </span>
                      </>
                    ) : noAnnualCap ? (
                      <span className="leave-policy-note">No annual balance cap</span>
                    ) : policy.entitlement_type === 'ELIGIBILITY' ? (
                      <span className="leave-policy-note">Requires HR eligibility and an assigned balance</span>
                    ) : (
                      <span className="leave-policy-note">No {balanceYear} balance assigned</span>
                    )}
                  </SummaryCard>
                </div>
              )
            })}
          </div>
        </section>
      )}
      <section className="content-card">
        <div className="section-heading">
          <div>
            <h2>Recent requests</h2>
            <p>Your latest leave activity</p>
          </div>
          <Link className="text-link" to="/history">View leave history <span aria-hidden="true">→</span></Link>
        </div>
        {isLoading ? <div className="skeleton-line" /> : (
          <LeaveTable filterable={false} requests={requests.slice(0, 5)} />
        )}
      </section>
      <EmployeeChat />
    </>
  )
}

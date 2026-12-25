const statusClass = {
  PENDING: 'status-pending',
  MANAGER_APPROVED: 'status-approved',
  MANAGER_REJECTED: 'status-rejected',
  HR_REJECTED: 'status-rejected',
}

export default function StatusBadge({ status }) {
  return <span className={`status-badge ${statusClass[status] || ''}`}>{status.replaceAll('_', ' ')}</span>
}

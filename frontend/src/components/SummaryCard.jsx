const iconPaths = {
  team: <><circle cx="9" cy="8" r="3" /><path d="M3 20v-2a6 6 0 0 1 12 0v2M16 5.2a3 3 0 0 1 0 5.6M18 14a5 5 0 0 1 3 4.6V20" /></>,
  pending: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  approved: <><circle cx="12" cy="12" r="9" /><path d="m8 12 2.5 2.5L16 9" /></>,
  rejected: <><circle cx="12" cy="12" r="9" /><path d="m9 9 6 6m0-6-6 6" /></>,
  employees: <><circle cx="9" cy="8" r="3" /><path d="M3 20v-2a6 6 0 0 1 12 0v2M17 8h4M19 6v4" /></>,
  manager: <><rect x="4" y="6" width="16" height="15" rx="2" /><path d="M9 6V4h6v2M8 11h8M8 15h5" /></>,
  assignment: <><rect x="5" y="4" width="14" height="17" rx="2" /><path d="M9 4V3h6v1M8 10h8M8 14h8M8 18h5" /></>,
  casual: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18" /></>,
  sick: <><path d="M10 3H6a3 3 0 0 0-3 3v4h7v11h4V10h7V6a3 3 0 0 0-3-3h-4v7h-4z" /></>,
  maternity: <><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8z" /></>,
  unpaid: <><circle cx="12" cy="12" r="9" /><path d="M8 12h8" /></>,
  paid: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18M10 15h4m-3-2v4" /></>,
}

export function SummaryIcon({ name }) {
  const icon = iconPaths[name] ? name : 'assignment'
  return (
    <span aria-hidden="true" className="summary-card-icon">
      <svg fill="none" viewBox="0 0 24 24">
        <g stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7">
          {iconPaths[icon]}
        </g>
      </svg>
    </span>
  )
}

export default function SummaryCard({ label, icon, className = '', as: Element = 'div', children }) {
  return (
    <Element className={`summary-card ${className}`.trim()}>
      <div className="summary-card-heading">
        <SummaryIcon name={icon} />
        <span className="summary-label">{label}</span>
      </div>
      {children}
    </Element>
  )
}

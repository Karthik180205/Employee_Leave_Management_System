import { useEffect, useRef, useState } from 'react'
import { Link, NavLink } from 'react-router-dom'
import logo from '../../../logo.webp'
import ChangePasswordModal from './ChangePasswordModal'
import { useAuth } from '../context/useAuth'
import api, { getErrorMessage } from '../services/api'

const navigation = {
  EMPLOYEE: [
    { to: '/employee', label: 'Dashboard', icon: 'home', end: true },
    { to: '/apply', label: 'Apply for leave', icon: 'calendar' },
    { to: '/history', label: 'Leave history', icon: 'history' },
    { to: '/calendar', label: 'Leave Calendar', icon: 'calendarDays' },
    { to: '/assistant', label: 'AI Leave Assistant', icon: 'assistant' },
    { to: '/feedback', label: 'Feedback', icon: 'feedback' },
  ],
  MANAGER: [
    { to: '/manager', label: 'Team requests', icon: 'team', end: true },
    { to: '/calendar', label: 'Leave Calendar', icon: 'calendarDays' },
    { to: '/feedback', label: 'Feedback', icon: 'feedback' },
  ],
  HR: [
    { to: '/hr', label: 'HR dashboard', icon: 'building', end: true },
    { to: '/calendar', label: 'Leave Calendar', icon: 'calendarDays' },
    { to: '/feedback', label: 'Feedback', icon: 'feedback' },
  ],
}

function NavigationIcon({ name }) {
  const paths = {
    home: <><path d="m3 10 9-7 9 7" /><path d="M5 9v11h14V9M9 20v-6h6v6" /></>,
    calendar: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18" /></>,
    calendarDays: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18M8 14h.01M12 14h.01M16 14h.01M8 18h.01M12 18h.01M16 18h.01" /></>,
    history: <><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5M12 7v5l3 2" /></>,
    wallet: <><rect x="3" y="5" width="18" height="15" rx="2" /><path d="M3 9h18M16 14h2" /><path d="M6 5V3h12v2" /></>,
    book: <><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v17H6.5A2.5 2.5 0 0 0 4 22V5.5ZM4 5.5V19" /><path d="M8 7h8M8 11h7" /></>,
    assistant: <><rect x="3" y="5" width="18" height="14" rx="3" /><path d="M8 10h.01M16 10h.01M8 14h8M12 2v3M8 19v3M16 19v3" /></>,
    feedback: <><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H7l-4 2v-5.5A7.5 7.5 0 1 1 20 11.5Z" /><path d="M8 11h8M8 14h5" /></>,
    key: <><circle cx="8" cy="15" r="4" /><path d="m11 12 9-9M16 7l2 2M14 9l2 2" /></>,
    team: <><circle cx="9" cy="8" r="3" /><path d="M3 20v-2a6 6 0 0 1 12 0v2M16 5.2a3 3 0 0 1 0 5.6M18 14a5 5 0 0 1 3 4.6V20" /></>,
    building: <><rect x="4" y="3" width="16" height="18" rx="1" /><path d="M8 7h2M14 7h2M8 11h2M14 11h2M10 21v-5h4v5" /></>,
    bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" /></>,
    logout: <><path d="M10 17l5-5-5-5M15 12H3" /><path d="M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7" /></>,
    menu: <><path d="M4 6h16M4 12h16M4 18h16" /></>,
    chevron: <path d="m7 10 5 5 5-5" />,
    close: <><path d="m6 6 12 12M18 6 6 18" /></>,
  }
  return (
    <svg aria-hidden="true" className="sidebar-icon" fill="none" viewBox="0 0 24 24">
      <g stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7">
        {paths[name]}
      </g>
    </svg>
  )
}

export default function Navbar({ collapsed, onToggleCollapsed }) {
  const { user, logout } = useAuth()
  const [logoutError, setLogoutError] = useState('')
  const [notifications, setNotifications] = useState([])
  const [notificationError, setNotificationError] = useState('')
  const [mobileOpen, setMobileOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const [changePasswordOpen, setChangePasswordOpen] = useState(false)
  const profileRef = useRef(null)

  useEffect(() => {
    let active = true
    if (!user) return () => { active = false }
    api.get('/notifications')
      .then(({ data }) => {
        if (active) setNotifications(data)
      })
      .catch((error) => {
        if (active) setNotificationError(getErrorMessage(error))
      })
    return () => { active = false }
  }, [user])

  useEffect(() => {
    if (!mobileOpen) return undefined
    function handleKeyDown(event) {
      if (event.key === 'Escape') setMobileOpen(false)
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [mobileOpen])

  useEffect(() => {
    function closeProfileMenu(event) {
      if (!profileRef.current?.contains(event.target)) setProfileOpen(false)
      if (event.key === 'Escape') setProfileOpen(false)
    }
    document.addEventListener('mousedown', closeProfileMenu)
    document.addEventListener('keydown', closeProfileMenu)
    return () => {
      document.removeEventListener('mousedown', closeProfileMenu)
      document.removeEventListener('keydown', closeProfileMenu)
    }
  }, [])

  if (!user) return null

  async function handleLogout() {
    setProfileOpen(false)
    if (!window.confirm('Are you sure you want to sign out?')) return
    setLogoutError('')
    try {
      await logout()
      setMobileOpen(false)
    } catch (error) {
      setLogoutError(getErrorMessage(error))
    }
  }

  async function markNotificationRead(notification) {
    if (notification.read_at) return
    try {
      const { data } = await api.put(`/notifications/${notification.id}/read`)
      setNotifications((current) => current.map((item) => item.id === data.id ? data : item))
    } catch (error) {
      setNotificationError(getErrorMessage(error))
    }
  }

  const unreadCount = notifications.filter((item) => !item.read_at).length
  const items = navigation[user.role] ?? []
  const roleLabel = user.role === 'HR'
    ? 'Human Resources'
    : `${user.role.charAt(0)}${user.role.slice(1).toLowerCase()}`

  return (
    <>
      {mobileOpen && (
        <button
          aria-label="Close navigation"
          className="sidebar-backdrop"
          onClick={() => setMobileOpen(false)}
          type="button"
        />
      )}
      <header className="mobile-topbar">
        <button
          aria-expanded={mobileOpen}
          aria-label={mobileOpen ? 'Close navigation' : 'Open navigation'}
          className="sidebar-toggle mobile-menu-toggle"
          onClick={() => setMobileOpen((open) => !open)}
          type="button"
        >
          <NavigationIcon name="menu" />
        </button>
        <Link aria-label="MOURI Tech leave portal home" className="mobile-brand" to="/">
          <img alt="MOURI Tech" src={logo} />
        </Link>
        <span className="mobile-user-initial" title={user.name}>
          {user.name.trim().charAt(0).toUpperCase()}
        </span>
      </header>
      <aside
        aria-label="Main navigation"
        className={`app-sidebar ${collapsed ? 'is-collapsed' : ''} ${mobileOpen ? 'is-mobile-open' : ''}`}
      >
        <div className="sidebar-brand-row">
          <Link aria-label="MOURI Tech leave portal home" className="sidebar-brand" to="/" onClick={() => setMobileOpen(false)}>
            <span className="sidebar-logo-full"><img alt="MOURI Tech" src={logo} /></span>
            <span className="sidebar-brand-caption">Employee leave portal</span>
          </Link>
          <button
            aria-expanded={!collapsed}
            aria-label={collapsed ? 'Expand side navigation' : 'Collapse side navigation'}
            className="sidebar-toggle desktop-sidebar-toggle"
            onClick={onToggleCollapsed}
            title={collapsed ? 'Expand navigation' : 'Collapse navigation'}
            type="button"
          >
            <NavigationIcon name="menu" />
          </button>
          <button
            aria-label="Close navigation"
            className="sidebar-toggle mobile-sidebar-close"
            onClick={() => setMobileOpen(false)}
            type="button"
          >
            <NavigationIcon name="close" />
          </button>
        </div>

        <div className="sidebar-section-label">WORKSPACE</div>
        <nav className="sidebar-nav">
          {items.map((item) => (
            <NavLink
              aria-label={collapsed ? item.label : undefined}
              className={({ isActive }) => `sidebar-link ${isActive ? 'is-active' : ''}`}
              end={item.end}
              key={item.to}
              onClick={() => setMobileOpen(false)}
              title={collapsed ? item.label : undefined}
              to={item.to}
            >
              <NavigationIcon name={item.icon} />
              <span className="sidebar-link-label">{item.label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-spacer" />
        {notificationError && <p className="sidebar-error" role="alert">{notificationError}</p>}
        <details className="notification-menu sidebar-notifications">
          <summary aria-label={`${unreadCount} unread notifications`} className="sidebar-link">
            <NavigationIcon name="bell" />
            <span className="sidebar-link-label">Notifications</span>
            {unreadCount > 0 && <span className="sidebar-notification-count">{unreadCount}</span>}
          </summary>
          <div className="notification-panel">
            {notifications.length === 0 && <p className="text-secondary small mb-0">No notifications.</p>}
            {notifications.slice(0, 10).map((item) => (
              <button
                className={`notification-item ${item.read_at ? '' : 'notification-unread'}`}
                key={item.id}
                onClick={() => markNotificationRead(item)}
                type="button"
              >
                <span>{item.message}</span>
                <small>{new Date(item.created_at).toLocaleString()}</small>
              </button>
            ))}
          </div>
        </details>

        {logoutError && <p className="sidebar-error" role="alert">{logoutError}</p>}
        <div className="sidebar-account" ref={profileRef}>
          <button
            aria-expanded={profileOpen}
            aria-haspopup="menu"
            className="sidebar-profile-trigger"
            onClick={() => setProfileOpen((open) => !open)}
            type="button"
          >
            <span className="sidebar-avatar" aria-hidden="true">{user.name.trim().charAt(0).toUpperCase()}</span>
            <span className="sidebar-account-copy">
              <strong title={user.name}>{user.name}</strong>
              <small>{roleLabel}</small>
            </span>
            <NavigationIcon name="chevron" />
          </button>
          {profileOpen && (
            <div className="profile-menu" role="menu">
              <button
                onClick={() => {
                  setProfileOpen(false)
                  setChangePasswordOpen(true)
                }}
                role="menuitem"
                type="button"
              >
                <><NavigationIcon name="key" />Change password</>
              </button>
              <button onClick={handleLogout} role="menuitem" type="button">
                <><NavigationIcon name="logout" />Sign out</>
              </button>
            </div>
          )}
        </div>
      </aside>
      {changePasswordOpen && (
        <ChangePasswordModal onClose={() => setChangePasswordOpen(false)} />
      )}
    </>
  )
}

import { Navigate, Route, Routes } from 'react-router-dom'
import { useEffect, useState } from 'react'
import Navbar from './components/Navbar'
import ProtectedRoute from './components/ProtectedRoute'
import { useAuth } from './context/useAuth'
import ApplyLeave from './pages/ApplyLeave'
import EmployeeDashboard from './pages/EmployeeDashboard'
import LeaveHistory from './pages/LeaveHistory'
import Login from './pages/Login'
import ManagerDashboard from './pages/ManagerDashboard'
import HrDashboard from './pages/HrDashboard'
import LeaveCalendar from './pages/LeaveCalendar'
import AIAssistant from './pages/AIAssistant'
import Feedback from './pages/Feedback'

function HomeRedirect() {
  const { user, isLoading } = useAuth()
  if (isLoading) return <div className="page-loading" role="status">Loading your account…</div>
  if (!user) return <Navigate to="/login" replace />
  const dashboard = { MANAGER: '/manager', HR: '/hr', EMPLOYEE: '/employee' }[user.role]
  return <Navigate to={dashboard} replace />
}

function LoginRoute() {
  const { user, isLoading } = useAuth()
  if (isLoading) return <div className="page-loading" role="status">Loading your account…</div>
  if (user) {
    const dashboard = { MANAGER: '/manager', HR: '/hr', EMPLOYEE: '/employee' }[user.role]
    return <Navigate to={dashboard} replace />
  }
  return <Login />
}

export default function App() {
  const { user } = useAuth()
  const [sidebarCollapsed, setSidebarCollapsed] = useState(
    () => window.localStorage.getItem('sidebar-collapsed') === 'true',
  )

  useEffect(() => {
    window.localStorage.setItem('sidebar-collapsed', String(sidebarCollapsed))
  }, [sidebarCollapsed])

  return (
    <div className={`app-shell ${user ? 'has-sidebar' : ''} ${sidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
      {user && (
        <Navbar
          collapsed={sidebarCollapsed}
          onToggleCollapsed={() => setSidebarCollapsed((collapsed) => !collapsed)}
        />
      )}
      <main className={`container app-main ${user ? 'app-main-with-sidebar' : ''}`}>
        <div className="app-export-content" data-export-root>
          <Routes>
            <Route path="/" element={<HomeRedirect />} />
            <Route path="/login" element={<LoginRoute />} />
            <Route element={<ProtectedRoute roles={['EMPLOYEE']} />}>
              <Route path="/employee" element={<EmployeeDashboard />} />
              <Route path="/apply" element={<ApplyLeave />} />
              <Route path="/history" element={<LeaveHistory />} />
            </Route>
            <Route element={<ProtectedRoute roles={['MANAGER']} />}>
              <Route path="/manager" element={<ManagerDashboard />} />
            </Route>
            <Route element={<ProtectedRoute roles={['HR']} />}>
              <Route path="/hr" element={<HrDashboard />} />
            </Route>
            <Route element={<ProtectedRoute roles={['EMPLOYEE']} />}>
              <Route path="/assistant" element={<AIAssistant />} />
            </Route>
            <Route element={<ProtectedRoute roles={['EMPLOYEE', 'MANAGER', 'HR']} />}>
              <Route path="/calendar" element={<LeaveCalendar />} />
              <Route path="/feedback" element={<Feedback />} />
            </Route>
            <Route path="*" element={<div className="empty-state">Page not found.</div>} />
          </Routes>
        </div>
      </main>
    </div>
  )
}

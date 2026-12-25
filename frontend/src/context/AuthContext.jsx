import { useEffect, useMemo, useState } from 'react'
import AuthContext from './authContext'
import api from '../services/api'

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let active = true
    const clearSession = () => {
      if (active) setUser(null)
    }
    window.addEventListener('auth:expired', clearSession)

    api.get('/me')
      .then(({ data }) => {
        if (active) setUser(data)
      })
      .catch(() => {
        if (active) setUser(null)
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })

    return () => {
      active = false
      window.removeEventListener('auth:expired', clearSession)
    }
  }, [])

  const value = useMemo(() => ({
    user,
    isLoading,
    async login(email, password) {
      const { data } = await api.post('/login', { email, password })
      setUser(data.user)
      return data.user
    },
    async logout() {
      await api.post('/logout')
      setUser(null)
    },
    clearUser() {
      setUser(null)
    },
  }), [user, isLoading])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

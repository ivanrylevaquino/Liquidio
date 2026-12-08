import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

export const ROLE_LABELS = {
  ENCODER: 'Encoder (Project Office Staff)',
  APPROVER: 'Approver (Project Head)',
  ADMIN: 'Administrator'
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem('liquidio_token') || null)
  const user = ref(JSON.parse(localStorage.getItem('liquidio_user') || 'null'))

  const isAuthenticated = computed(() => !!token.value)
  const role = computed(() => user.value?.role || null)

  function hasRole(...roles) {
    return !!role.value && roles.includes(role.value)
  }

  // UC-4.2 step 4: role-specific workspace
  function getHomeRoute() {
    if (role.value === 'ENCODER') return '/expenses'
    if (role.value === 'APPROVER') return '/approvals'
    return '/projects'
  }

  async function login(username, password) {
    const base = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '')
    const response = await fetch(`${base}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password })
    })

    let data = null
    try {
      data = await response.json()
    } catch {
      data = null
    }
    if (!response.ok) {
      throw new Error(data?.detail || `Sign-in failed (${response.status}). If the server was asleep, try again in a minute.`)
    }

    token.value = data.access_token
    user.value = data.user
    localStorage.setItem('liquidio_token', data.access_token)
    localStorage.setItem('liquidio_user', JSON.stringify(data.user))
    return data
  }

  function logout() {
    token.value = null
    user.value = null
    localStorage.removeItem('liquidio_token')
    localStorage.removeItem('liquidio_user')
  }

  return {
    token,
    user,
    role,
    isAuthenticated,
    hasRole,
    getHomeRoute,
    login,
    logout
  }
})

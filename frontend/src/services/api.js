import router from '../router'
import { useAuthStore } from '../stores/auth'

// Empty when the API serves this SPA (same origin). Set VITE_API_BASE at build time when the
// frontend is hosted elsewhere (e.g. Vercel) and the API runs on Render.
export const API_BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '')

function handleUnauthorized(response) {
  if (response.status === 401) {
    const authStore = useAuthStore()
    authStore.logout()
    if (router.currentRoute.value.path !== '/login') {
      router.push({
        path: '/login',
        query: { redirect: router.currentRoute.value.fullPath }
      })
    }
  }
}

/**
 * Centralized fetch client wrapper for Liquidio API.
 * Injects Authorization Bearer header automatically.
 * On any 401 response: immediately clears auth state and redirects to /login.
 * FormData bodies keep the browser's multipart Content-Type.
 */
export async function apiFetch(endpoint, options = {}) {
  const authStore = useAuthStore()
  const isForm = options.body instanceof FormData

  const headers = {
    ...(isForm ? {} : { 'Content-Type': 'application/json' }),
    ...(options.headers || {})
  }

  if (authStore.token) {
    headers['Authorization'] = `Bearer ${authStore.token}`
  }

  const response = await fetch(API_BASE + endpoint, {
    ...options,
    headers
  })

  handleUnauthorized(response)
  return response
}

/** Turn a FastAPI error body into one readable sentence. */
export function errorText(data, fallback = 'Request failed.') {
  if (!data) return fallback
  if (typeof data.detail === 'string') return data.detail
  if (Array.isArray(data.detail)) {
    return data.detail.map(d => {
      const where = Array.isArray(d.loc) ? d.loc.filter(x => x !== 'body').join('.') : ''
      return where ? `${where}: ${d.msg}` : d.msg
    }).join('; ')
  }
  return fallback
}

/** JSON request that throws an Error with the API's message on failure. */
export async function apiJson(endpoint, options = {}) {
  const res = await apiFetch(endpoint, options)
  let data = null
  try {
    data = await res.json()
  } catch {
    data = null
  }
  if (!res.ok) {
    throw new Error(errorText(data, `Request failed (${res.status}).`))
  }
  return data
}

/** Fetch a protected file (receipt image, report export) as a Blob. */
export async function apiBlob(endpoint) {
  const res = await apiFetch(endpoint)
  if (!res.ok) {
    let data = null
    try { data = await res.json() } catch { data = null }
    throw new Error(errorText(data, `Download failed (${res.status}).`))
  }
  const disposition = res.headers.get('Content-Disposition') || ''
  const match = disposition.match(/filename="?([^";]+)"?/)
  return { blob: await res.blob(), filename: match ? match[1] : null }
}

/** Download a protected file and save it with the server's filename. */
export async function downloadFile(endpoint, fallbackName = 'download') {
  const { blob, filename } = await apiBlob(endpoint)
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename || fallbackName
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** Record a KPI start event (REQ-405); returns the server timestamp or null. */
export async function startKpiTimer(eventType, projectId) {
  try {
    const data = await apiJson('/api/kpi/events', {
      method: 'POST',
      body: JSON.stringify({ event_type: eventType, project_id: projectId || null })
    })
    return data.started_at
  } catch {
    return null
  }
}

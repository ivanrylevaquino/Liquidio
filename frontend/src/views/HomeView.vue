<script setup>
// Home: what needs attention now in the chosen project, by role. Counts come from the same
// budget-summary and expense endpoints the Dashboard and Review queue use.
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiJson } from '../services/api'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const authStore = useAuthStore()

const projects = ref([])
const projectId = ref(null)
const summary = ref(null)
const myExpenses = ref([])
const emptyProjects = ref([])
const loading = ref(false)
const error = ref('')
const projectsLoaded = ref(false)

const isEncoder = computed(() => authStore.hasRole('ENCODER'))
const isReviewer = computed(() => authStore.hasRole('APPROVER', 'ADMIN'))
const isAdmin = computed(() => authStore.hasRole('ADMIN'))

async function load() {
  if (!projectId.value) return
  const pid = projectId.value
  loading.value = true
  error.value = ''
  summary.value = null
  try {
    const [s, e] = await Promise.all([
      apiJson(`/api/projects/${pid}/budget-summary`),
      isEncoder.value ? apiJson(`/api/projects/${pid}/expenses?limit=500`) : Promise.resolve(null)
    ])
    if (pid !== projectId.value) return
    summary.value = s
    myExpenses.value = e ? (e.items || []).filter(x => x.encoded_by_id === authStore.user?.id) : []
  } catch (err) {
    if (pid === projectId.value) error.value = err.message
  } finally {
    if (pid === projectId.value) loading.value = false
  }
}

async function loadEmptyProjects() {
  if (!isAdmin.value) return
  const checked = await Promise.allSettled(projects.value.slice(0, 20).map(async p => {
    const li = await apiJson(`/api/projects/${p.id}/line-items`)
    return (li.items || []).length === 0 ? p : null
  }))
  emptyProjects.value = checked.filter(r => r.status === 'fulfilled' && r.value).map(r => r.value)
}

onMounted(async () => {
  try {
    projects.value = await apiJson('/api/projects')
    const wanted = Number(route.query.project)
    projectId.value = projects.value.some(p => p.id === wanted) ? wanted : projects.value[0]?.id ?? null
    loadEmptyProjects()
  } catch (err) {
    error.value = err.message
  } finally {
    projectsLoaded.value = true
  }
})
watch(projectId, load)

const rows = computed(() => {
  const pid = projectId.value
  if (!pid || !summary.value) return []
  const counts = summary.value.expense_counts || {}
  const mine = status => myExpenses.value.filter(x => x.status === status).length
  const lineItems = status => (summary.value.items || []).filter(i => i.status === status).length
  const out = []
  if (isEncoder.value) {
    out.push({ title: 'Returned to you', count: mine('RETURNED'), label: 'Fix expenses', to: `/expenses?project=${pid}&status=RETURNED` })
    out.push({ title: 'Waiting for review', count: mine('PENDING_REVIEW'), label: 'View expenses', to: `/expenses?project=${pid}&status=PENDING_REVIEW` })
  }
  if (isReviewer.value) {
    out.push({ title: 'Waiting for your review', count: counts.PENDING_REVIEW || 0, label: 'Open review queue', to: `/approvals?project=${pid}` })
    out.push({ title: 'Returned to encoders', count: counts.RETURNED || 0, label: 'View returned', to: `/approvals?project=${pid}&status=RETURNED` })
  }
  out.push({ title: 'Ready for a report', count: counts.APPROVED || 0, label: 'Make a report', to: `/reports?project=${pid}` })
  out.push({ title: 'Line items over budget', count: lineItems('OVER'), label: 'Open dashboard', to: `/dashboard?project=${pid}` })
  out.push({ title: 'Line items near the limit (80% or more)', count: lineItems('WARNING'), label: 'Open dashboard', to: `/dashboard?project=${pid}` })
  if (isAdmin.value) {
    out.push({
      title: 'Projects with no line items',
      count: emptyProjects.value.length,
      label: 'Set budgets',
      to: `/budgets?project_id=${emptyProjects.value[0]?.id ?? pid}`
    })
  }
  return out
})
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>Home</h2>
        <p class="subtitle">What needs you now in this project.</p>
      </div>
      <select v-model="projectId" class="select select-inline" aria-label="Project">
        <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.project_code }} — {{ p.title }}</option>
      </select>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="projectsLoaded && !projects.length && !error" class="alert alert-info">No projects yet.</div>
    <p v-if="loading && !summary" class="muted">Loading...</p>

    <ul v-if="rows.length" class="home-rows" :style="{ opacity: loading ? 0.6 : 1 }">
      <li v-for="r in rows" :key="r.title" class="home-row">
        <span class="home-title">{{ r.title }}</span>
        <span class="home-count">{{ r.count }}</span>
        <router-link v-if="r.count > 0" :to="r.to" class="btn btn-primary home-action">{{ r.label }}</router-link>
        <span v-else class="muted home-action">Nothing waiting</span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.home-rows { list-style: none; margin: 0; padding: 0; }
.home-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--s3);
  padding: var(--s4) 0;
  border-top: 1px solid var(--rule);
}
.home-title { flex: 1 1 14rem; color: var(--ink); font-size: var(--fs-md); }
.home-count { min-width: 3rem; font-size: var(--fs-lg); font-weight: 600; color: var(--ink); text-align: right; }
.home-action { flex: 0 0 11rem; text-align: center; font-size: var(--fs-sm); text-decoration: none; }
</style>

<script setup>
// Home: what needs attention now in the chosen project, by role. Counts come from the same
// budget-summary and expense endpoints the Dashboard and Review queue use.
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiJson } from '../services/api'
import { useAuthStore } from '../stores/auth'
import { formatPhp } from '../utils/format'
import AppIcon from '../components/AppIcon.vue'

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
    out.push({ icon: 'arrow-back-up', tone: 'gold', title: 'Returned to you', count: mine('RETURNED'), label: 'Fix expenses', to: `/expenses?project=${pid}&status=RETURNED` })
    out.push({ icon: 'clock', tone: 'maroon', title: 'Waiting for review', count: mine('PENDING_REVIEW'), label: 'View expenses', to: `/expenses?project=${pid}&status=PENDING_REVIEW` })
  }
  if (isReviewer.value) {
    out.push({ icon: 'clock', tone: 'maroon', title: 'Waiting for your review', count: counts.PENDING_REVIEW || 0, label: 'Open review queue', to: `/approvals?project=${pid}` })
    out.push({ icon: 'arrow-back-up', tone: 'gold', title: 'Returned to encoders', count: counts.RETURNED || 0, label: 'View returned', to: `/approvals?project=${pid}&status=RETURNED` })
  }
  out.push({ icon: 'circle-check', tone: 'green', title: 'Ready for a report', count: counts.APPROVED || 0, label: 'Make a report', to: `/reports?project=${pid}` })
  out.push({ icon: 'alert-triangle', tone: 'red', title: 'Line items over budget', count: lineItems('OVER'), label: 'Open dashboard', to: `/dashboard?project=${pid}` })
  out.push({ icon: 'alert-triangle', tone: 'gold', title: 'Line items near the limit (80% or more)', count: lineItems('WARNING'), label: 'Open dashboard', to: `/dashboard?project=${pid}` })
  if (isAdmin.value) {
    out.push({
      icon: 'folder',
      tone: 'slate',
      title: 'Projects with no line items',
      count: emptyProjects.value.length,
      label: 'Set budgets',
      to: `/budgets?project_id=${emptyProjects.value[0]?.id ?? pid}`
    })
  }
  return out
})

const greeting = computed(() => {
  const h = new Date().getHours()
  const part = h < 12 ? 'morning' : h < 18 ? 'afternoon' : 'evening'
  const first = (authStore.user?.full_name || '').trim().split(/\s+/)[0]
  return first ? `Good ${part}, ${first}` : `Good ${part}`
})
const project = computed(() => projects.value.find(p => p.id === projectId.value) || null)
const pendingCount = computed(() => summary.value?.expense_counts?.PENDING_REVIEW || 0)

// Budget health: one row per line item from budget-summary (LineItemUtilization).
const health = computed(() => (summary.value?.items || []).slice(0, 6).map(i => {
  const used = Number(i.used_dost || 0) + Number(i.used_citu || 0)
  const allotted = Number(i.dost_allotment || 0) + Number(i.citu_allotment || 0)
  const pct = i.pct_total == null ? (allotted > 0 ? (used / allotted) * 100 : (used > 0 ? 100 : 0)) : Number(i.pct_total)
  return {
    id: i.line_item_id,
    name: i.category_name,
    code: i.item_code,
    status: i.status,
    pct,
    width: Math.max(0, Math.min(100, pct)),
    used: formatPhp(used),
    allotted: formatPhp(allotted)
  }
}))
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>{{ greeting }}</h2>
        <p class="subtitle">
          <template v-if="project">{{ project.project_code }} &middot; {{ project.title }}</template>
          <template v-else>What needs you now in this project.</template>
        </p>
      </div>
      <select v-model="projectId" class="select select-inline" aria-label="Project">
        <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.project_code }} — {{ p.title }}</option>
      </select>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="projectsLoaded && !projects.length && !error" class="alert alert-info">No projects yet.</div>
    <p v-if="loading && !summary" class="muted">Loading...</p>

    <section v-if="projectId" class="hero" aria-label="Main action">
      <template v-if="isAdmin">
        <div class="hero-text">
          <h3>Set up and watch your projects</h3>
          <p>Add projects, people and budgets, then keep an eye on spending.</p>
        </div>
        <div class="hero-actions">
          <router-link to="/projects" class="btn hero-btn">Open projects</router-link>
          <router-link to="/budgets" class="btn hero-btn-ghost">Budgets</router-link>
        </div>
      </template>
      <template v-else-if="isReviewer">
        <div class="hero-text">
          <h3>{{ !summary ? 'Review queue' : pendingCount > 0 ? `${pendingCount} ${pendingCount === 1 ? 'expense' : 'expenses'} waiting for you` : "You're all caught up" }}</h3>
          <p>{{ !summary ? 'Checking what is waiting for review.' : pendingCount > 0 ? 'Check each receipt, then approve, return or reject.' : 'Nothing is waiting for review right now.' }}</p>
        </div>
        <div class="hero-actions">
          <router-link :to="`/approvals?project=${projectId}`" class="btn hero-btn">
            <AppIcon name="clipboard-check" />Start reviewing
          </router-link>
        </div>
      </template>
      <template v-else>
        <div class="hero-text">
          <h3>Got a new receipt?</h3>
          <p>Scan it and Liquidio fills in the details.</p>
        </div>
        <div class="hero-actions">
          <router-link to="/expenses/scan" class="btn hero-btn"><AppIcon name="scan" />Scan receipt</router-link>
          <router-link to="/expenses" class="btn hero-btn-ghost">Type it in</router-link>
        </div>
      </template>
    </section>

    <ul v-if="rows.length" class="tiles" :style="{ opacity: loading ? 0.6 : 1 }">
      <li v-for="r in rows" :key="r.title" class="tile" :class="`tone-${r.tone}`">
        <span class="tile-icon"><AppIcon :name="r.icon" :size="18" /></span>
        <span class="tile-count">{{ r.count }}</span>
        <span class="tile-title">{{ r.title }}</span>
        <router-link v-if="r.count > 0" :to="r.to" class="tile-link">{{ r.label }}<AppIcon name="chevron-right" :size="14" /></router-link>
        <span v-else class="muted tile-none">Nothing waiting</span>
      </li>
    </ul>

    <section v-if="summary" class="card health" aria-label="Budget health">
      <div class="health-head">
        <h3>Budget health</h3>
        <router-link :to="`/dashboard?project=${projectId}`" class="tile-link">Open dashboard<AppIcon name="chevron-right" :size="14" /></router-link>
      </div>
      <p v-if="!health.length" class="muted">No line items yet</p>
      <ul v-else class="health-list">
        <li v-for="h in health" :key="h.id" class="health-row" :class="`hs-${h.status}`">
          <div class="health-top">
            <span class="health-name">{{ h.name }} <span class="muted small">{{ h.code }}</span></span>
            <span class="health-pct num">{{ Math.round(h.pct) }}%</span>
          </div>
          <div class="bar" role="img" :aria-label="`${h.name} ${Math.round(h.pct)} percent used, ${h.status}`">
            <div class="bar-fill" :style="{ width: h.width + '%' }"></div>
          </div>
          <div class="muted small num health-amt">₱{{ h.used }} of ₱{{ h.allotted }}</div>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.hero {
  background: #6E0F14;
  color: #fff;
  border-radius: 14px;
  padding: var(--s5) var(--s6);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--s4);
  box-shadow: var(--shadow-card);
}
.hero-text h3 { margin: 0; color: #fff; font-size: 1.25rem; font-weight: 600; }
.hero-text p { margin: var(--s1) 0 0; color: #F6E7E3; font-size: var(--fs-md); }
.hero-actions { display: flex; flex-wrap: wrap; gap: var(--s2); }
.hero-btn { background: #fff; color: #6E0F14; border-color: #fff; font-weight: 600; }
.hero-btn:hover:not(:disabled) { background: #F7EDED; }
.hero-btn-ghost { background: transparent; color: #fff; border-color: rgba(255, 255, 255, .6); }
.hero-btn-ghost:hover:not(:disabled) { background: #82222A; }
.hero :focus-visible { box-shadow: 0 0 0 2px #6E0F14, 0 0 0 4px #fff; }

.tiles { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: var(--s3); }
.tile {
  display: flex; flex-direction: column; align-items: flex-start; gap: var(--s1);
  background: var(--paper); border: 1px solid var(--rule); border-top: 3px solid var(--rule-strong);
  border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: var(--s4);
}
.tile-icon { width: 34px; height: 34px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; margin-bottom: var(--s1); }
.tile-count { font-size: 28px; font-weight: 600; line-height: 1.1; color: var(--ink); font-variant-numeric: tabular-nums; }
.tile-title { color: var(--ink-2); font-size: var(--fs-sm); flex: 1; }
.tile-link { display: inline-flex; align-items: center; gap: 2px; color: var(--maroon); font-size: var(--fs-sm); font-weight: 600; text-decoration: none; margin-top: var(--s2); }
.tile-link:hover { text-decoration: underline; }
.tile-none { font-size: var(--fs-sm); margin-top: var(--s2); }
.tone-maroon { border-top-color: var(--maroon); }
.tone-maroon .tile-icon { background: var(--maroon-tint); color: var(--maroon); }
.tone-gold { border-top-color: var(--gold); }
.tone-gold .tile-icon { background: var(--gold-tint); color: var(--gold-ink); }
.tone-green { border-top-color: var(--ok); }
.tone-green .tile-icon { background: var(--ok-tint); color: var(--ok); }
.tone-red { border-top-color: var(--bad); }
.tone-red .tile-icon { background: var(--bad-tint); color: var(--bad); }
.tone-slate { border-top-color: var(--slate); }
.tone-slate .tile-icon { background: var(--slate-tint); color: var(--slate); }

.health-head { display: flex; justify-content: space-between; align-items: center; gap: var(--s3); margin-bottom: var(--s3); }
.health-head h3 { margin: 0; }
.health-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--s4); }
.health-top { display: flex; justify-content: space-between; gap: var(--s3); font-size: var(--fs-sm); color: var(--ink); }
.health-name { font-weight: 600; }
.health-pct { font-weight: 600; }
.health-amt { text-align: left; margin-top: 2px; }
.bar { height: 8px; background: var(--paper-warm); border: 1px solid var(--rule); border-radius: 999px; overflow: hidden; margin-top: 4px; }
.bar-fill { height: 100%; background: var(--maroon); border-radius: 999px; }
.hs-WARNING .bar-fill { background: var(--gold); }
.hs-OVER .bar-fill { background: var(--bad); }
@media (max-width: 480px) {
  .hero { padding: var(--s4); }
}
</style>

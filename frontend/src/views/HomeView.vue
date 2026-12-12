<script setup>
// Home: what needs attention now in the chosen project, by role. Counts come from the same
// budget-summary and expense endpoints the Dashboard and Review queue use.
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiJson } from '../services/api'
import { useAuthStore } from '../stores/auth'
import { formatPhp, formatDate, daysSince } from '../utils/format'
import AppIcon from '../components/AppIcon.vue'

const route = useRoute()

const STEPS = [
  { label: 'Budget', so: 'Approved line items', to: '/budgets' },
  { label: 'Record & capture', so: 'Scan or type receipts', to: '/expenses' },
  { label: 'Classify & track', so: 'DOST or CIT-U, money used', to: '/dashboard' },
  { label: 'Liquidate & approve', so: 'Review, then Form 3-A', to: '/reports' }
]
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
const isReviewer = computed(() => authStore.hasRole('APPROVER'))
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

// To-do rows, most urgent first. Only rows with something waiting are shown.
// Peso totals and ages only where the data is already loaded (the encoder's own expenses).
function ago(n) {
  return n === 0 ? 'today' : n === 1 ? '1 day ago' : `${n} days ago`
}
function mineSummary(status, stampOf) {
  const list = myExpenses.value.filter(x => x.status === status)
  if (!list.length) return { count: 0, detail: '' }
  const total = list.reduce((sum, x) => sum + Number(x.total_amount || 0), 0)
  const oldest = Math.max(...list.map(x => daysSince(stampOf(x)) ?? 0))
  return { count: list.length, detail: `₱${formatPhp(total)} in total · the oldest came back ${ago(oldest)}` }
}

const rows = computed(() => {
  const pid = projectId.value
  if (!pid || !summary.value) return []
  const counts = summary.value.expense_counts || {}
  const items = summary.value.items || []
  const out = []
  if (isEncoder.value) {
    const r = mineSummary('RETURNED', x => x.reviewed_at || x.updated_at || x.created_at)
    out.push({ key: 'returned', tone: 'bad', title: r.count === 1 ? '1 expense was returned to you' : `${r.count} expenses were returned to you`, count: r.count, detail: r.detail ? `${r.detail}. Open each one to read the approver's comment, fix it and resubmit.` : '', label: 'Fix returned', to: `/expenses?project=${pid}&status=RETURNED` })
  }
  if (isReviewer.value) {
    const n = counts.PENDING_REVIEW || 0
    out.push({ key: 'review', tone: 'maroon', title: n === 1 ? '1 expense is waiting for your review' : `${n} expenses are waiting for your review`, count: n, detail: 'Check each receipt, then approve, return or reject it.', label: 'Start reviewing', to: `/approvals?project=${pid}` })
  }
  const over = items.filter(i => i.status === 'OVER')
  const overBy = over.reduce((sum, i) => sum + Math.max(0, Number(i.used_dost || 0) - Number(i.dost_allotment || 0)) + Math.max(0, Number(i.used_citu || 0) - Number(i.citu_allotment || 0)), 0)
  out.push({ key: 'over', tone: 'bad', title: over.length === 1 ? '1 line item is over budget' : `${over.length} line items are over budget`, count: over.length, detail: overBy > 0 ? `₱${formatPhp(overBy)} more than the approved amount` : over.map(i => i.item_code).join(', '), label: 'See line items', to: `/dashboard?project=${pid}` })
  const approved = counts.APPROVED || 0
  if (!isAdmin.value) out.push({ key: 'ready', tone: 'ok', title: approved === 1 ? '1 approved expense is ready for Form 3-A' : `${approved} approved expenses are ready for Form 3-A`, count: approved, detail: 'They are not in a liquidation report yet.', label: 'Make a report', to: `/reports?project=${pid}` })
  const near = items.filter(i => i.status === 'WARNING')
  out.push({ key: 'near', tone: 'gold', title: near.length === 1 ? '1 line item has used 80% or more of its budget' : `${near.length} line items have used 80% or more of their budget`, count: near.length, detail: near.map(i => i.item_code).join(', '), label: 'See line items', to: `/dashboard?project=${pid}` })
  if (isAdmin.value) {
    const n = emptyProjects.value.length
    out.push({ key: 'setup', tone: 'slate', title: n === 1 ? '1 project has no line-item budget yet' : `${n} projects have no line-item budget yet`, count: n, detail: emptyProjects.value.slice(0, 3).map(p => p.project_code).join(', '), label: 'Set budgets', to: `/budgets?project_id=${emptyProjects.value[0]?.id ?? pid}` })
  }
  return out.filter(r => r.count > 0)
})

const project = computed(() => projects.value.find(p => p.id === projectId.value) || null)
const asOf = computed(() => `As of ${formatDate(new Date())}`)
// Encoders get one header action; the project head and admin act from the first to-do row.
const headerAction = computed(() => isEncoder.value && !isReviewer.value)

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
        <h2>{{ project ? `${project.project_code} · ${project.title}` : 'Home' }}</h2>
        <p class="subtitle">{{ asOf }}</p>
      </div>
      <div class="toolbar">
        <select v-model="projectId" class="select select-inline" aria-label="Project">
          <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.project_code }} — {{ p.title }}</option>
        </select>
        <template v-if="headerAction && projectId">
          <router-link :to="`/expenses/scan?project=${projectId}`" class="btn btn-primary"><AppIcon name="scan" />Scan receipt</router-link>
          <router-link :to="`/expenses?project=${projectId}`" class="btn">Type it in</router-link>
        </template>
      </div>
    </div>

    <p class="purpose">One system that separates DOST-reimbursable costs from CIT-U counterpart costs and produces the DOST liquidation report (Form 3-A) from the same records.</p>
    <nav class="steps" aria-label="How Liquidio works">
      <router-link v-for="(s, i) in STEPS" :key="s.to" :to="s.to" class="step">
        <span class="step-n">{{ i + 1 }}</span>
        <span class="step-text"><span class="step-label">{{ s.label }}</span><span class="step-so">{{ s.so }}</span></span>
      </router-link>
    </nav>

    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="projectsLoaded && !projects.length && !error" class="alert alert-info">
      No projects yet.<template v-if="isAdmin"> <router-link to="/projects">Add the first project</router-link>.</template>
    </div>
    <p v-if="loading && !summary" class="muted">Loading…</p>

    <section v-if="summary" class="card todo" aria-label="Needs you now" :style="{ opacity: loading ? 0.6 : 1 }">
      <h3>Needs you now</h3>
      <ol v-if="rows.length" class="todo-list">
        <li v-for="(r, i) in rows" :key="r.key" class="todo-row" :class="`tone-${r.tone}`">
          <div class="todo-text">
            <span class="todo-title">{{ r.title }}</span>
            <span v-if="r.detail" class="todo-detail">{{ r.detail }}</span>
          </div>
          <router-link :to="r.to" class="btn" :class="i === 0 && !headerAction ? 'btn-primary' : ''">{{ r.label }}</router-link>
        </li>
      </ol>
      <p v-else class="all-clear">Nothing needs you in {{ project?.project_code }} right now.</p>
    </section>

    <section v-if="summary" class="card health" aria-label="Budget health">
      <div class="health-head">
        <h3>Budget health</h3>
        <router-link :to="`/dashboard?project=${projectId}`" class="health-link">Open dashboard<AppIcon name="chevron-right" :size="14" /></router-link>
      </div>
      <p v-if="!health.length" class="muted">No line items yet. The System Administrator sets them in Budgets.</p>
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
.purpose { margin: 0 0 var(--s3); color: var(--ink-2); font-size: var(--fs-sm); max-width: 70ch; }
.steps { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: var(--s2); margin-bottom: var(--s4); }
.step { display: flex; align-items: center; gap: var(--s2); padding: var(--s2) var(--s3); border: 1px solid var(--rule); border-left: 3px solid var(--gold); border-radius: 6px; background: #fff; text-decoration: none; color: var(--ink); min-height: 44px; }
.step:hover { background: var(--paper-warm); }
.step-n { font-weight: 600; color: var(--maroon); }
.step-text { display: flex; flex-direction: column; line-height: 1.25; }
.step-label { font-size: var(--fs-sm); font-weight: 600; }
.step-so { font-size: var(--fs-xs); color: var(--muted); }
.todo h3 { margin-bottom: var(--s2); }
.todo-list { list-style: none; margin: 0; padding: 0; }
.todo-row {
  display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: var(--s4);
  padding: var(--s3) 0 var(--s3) var(--s3); border-left: 3px solid var(--rule-strong);
}
.todo-row + .todo-row { border-top: 1px solid var(--rule); }
.todo-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.todo-title { font-weight: 600; font-size: var(--fs-md); color: var(--ink); }
.todo-detail { font-size: var(--fs-sm); color: var(--muted); }
.tone-bad { border-left-color: var(--bad); }
.tone-maroon { border-left-color: var(--maroon); }
.tone-ok { border-left-color: var(--ok); }
.tone-gold { border-left-color: var(--gold); }
.tone-slate { border-left-color: var(--slate); }
.all-clear { margin: 0; color: var(--ink-2); }
@media (max-width: 560px) {
  .todo-row { grid-template-columns: minmax(0, 1fr); }
  .todo-row .btn { justify-self: start; }
}

.health-link { display: inline-flex; align-items: center; gap: 2px; min-height: 40px; color: var(--maroon); font-size: var(--fs-sm); font-weight: 600; text-decoration: none; }
.health-link:hover { text-decoration: underline; }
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
</style>

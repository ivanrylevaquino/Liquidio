<script setup>
// UC-1.3 / SDD BudgetTrackingDashboard: approved vs used vs remaining per line item.
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiJson } from '../services/api'
import { formatPhp } from '../utils/format'
import MeterBar from '../components/charts/MeterBar.vue'
import MonthlySpendChart from '../components/charts/MonthlySpendChart.vue'
import LineChart from '../components/charts/LineChart.vue'
import { formatCompactPhp, formatDate } from '../utils/format'
import '../components/charts/viz.css'

const route = useRoute()
const projects = ref([])
const projectId = ref(null)
const summary = ref(null)
const loading = ref(false)
const error = ref('')

async function load() {
  if (!projectId.value) return
  loading.value = true
  error.value = ''
  try {
    summary.value = await apiJson(`/api/projects/${projectId.value}/budget-summary`)
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  try {
    projects.value = await apiJson('/api/projects')
    const wanted = Number(route.query.project)
    projectId.value = projects.value.some(p => p.id === wanted) ? wanted : projects.value[0]?.id ?? null
  } catch (e) {
    error.value = e.message
  }
})
watch(projectId, load)

const t = computed(() => summary.value?.totals)
const columns = [
  { key: 'dost', title: 'DOST reimbursable by line item', short: 'DOST', allot: 'dost_allotment', used: 'used_dost', pending: 'pending_dost', remaining: 'remaining_dost', pct: 'pct_dost' },
  { key: 'citu', title: 'CIT-U counterpart by line item', short: 'CIT-U', allot: 'citu_allotment', used: 'used_citu', pending: 'pending_citu', remaining: 'remaining_citu', pct: 'pct_citu' }
]
const burn = computed(() => {
  if (!summary.value) return null
  const used = t.value.pct_total ?? 0
  const elapsed = summary.value.timeline_elapsed_pct
  return { used, elapsed, ahead: used - elapsed }
})

// Burn-up: money spent so far (DOST + CIT-U) against an even pace that would use the whole
// approved budget by the project's end date
const burnUp = computed(() => {
  const sm = summary.value
  if (!sm) return null
  const start = new Date(sm.start_date + 'T00:00:00')
  const end = new Date(sm.end_date + 'T00:00:00')
  const today = new Date()
  const last = today < end ? today : end
  const budget = Number(sm.totals.approved_dost) + Number(sm.totals.approved_citu)
  const byMonth = Object.fromEntries(sm.monthly.map(m => [m.month, Number(m.dost) + Number(m.citu)]))
  const labels = []
  const spent = []
  const pace = []
  let running = 0
  const cursor = new Date(start.getFullYear(), start.getMonth(), 1)
  while (cursor <= last) {
    const key = `${cursor.getFullYear()}-${String(cursor.getMonth() + 1).padStart(2, '0')}`
    running += byMonth[key] || 0
    const monthEnd = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0)
    const frac = Math.min(1, Math.max(0, (monthEnd - start) / (end - start || 1)))
    labels.push(cursor.toLocaleDateString('en-PH', { month: 'short', year: '2-digit' }))
    spent.push(Math.round(running * 100) / 100)
    pace.push(Math.round(budget * frac * 100) / 100)
    cursor.setMonth(cursor.getMonth() + 1)
  }
  return { labels, spent, pace, budget }
})

function lineStatus(pct, used, allotted) {
  if (Number(used) > Number(allotted)) return 'OVER'
  if (pct !== null && pct >= 80) return 'WARNING'
  return 'OK'
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>Dashboard</h2>
        <p class="subtitle">Approved, used and remaining per line item. Used includes pending, approved and liquidated.</p>
      </div>
      <select v-model="projectId" class="select select-inline" aria-label="Project">
        <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.project_code }} — {{ p.title }}</option>
      </select>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="!projects.length && !loading" class="alert alert-info">No projects yet.</div>

    <template v-if="summary">
      <div v-for="(w, i) in summary.warnings" :key="i" class="alert alert-error">{{ w }}</div>

      <div class="card-grid" :style="{ opacity: loading ? 0.6 : 1 }">
        <div class="card tile">
          <div class="tile-label">Approved DOST allotment</div>
          <div class="tile-value">₱{{ formatPhp(t.approved_dost) }}</div>
          <div class="small muted">Used ₱{{ formatPhp(t.used_dost) }} · {{ t.pct_dost === null ? '—' : t.pct_dost + '%' }}</div>
        </div>
        <div class="card tile">
          <div class="tile-label">Remaining DOST balance</div>
          <div class="tile-value" :class="{ neg: Number(t.remaining_dost) < 0 }">₱{{ formatPhp(t.remaining_dost) }}</div>
          <div class="small muted">Pending review ₱{{ formatPhp(t.pending_dost) }} · Liquidated ₱{{ formatPhp(t.liquidated_dost) }}</div>
        </div>
        <div class="card tile">
          <div class="tile-label">CIT-U counterpart allotment</div>
          <div class="tile-value">₱{{ formatPhp(t.approved_citu) }}</div>
          <div class="small muted">Used ₱{{ formatPhp(t.used_citu) }} · {{ t.pct_citu === null ? '—' : t.pct_citu + '%' }}</div>
        </div>
        <div class="card tile">
          <div class="tile-label">Remaining CIT-U balance</div>
          <div class="tile-value" :class="{ neg: Number(t.remaining_citu) < 0 }">₱{{ formatPhp(t.remaining_citu) }}</div>
          <div class="small muted">Personal portions recorded ₱{{ formatPhp(t.non_reimbursable) }} (never claimed)</div>
        </div>
      </div>

      <div class="card" v-if="burn">
        <h3>Burn rate</h3>
        <div class="burn viz-root">
          <div class="burn-row">
            <span class="burn-name">Budget used (DOST + CIT-U)</span>
            <div class="burn-track"><div class="burn-fill used" :style="{ width: Math.min(100, burn.used) + '%' }"></div></div>
            <span class="burn-fig">{{ burn.used.toFixed(1) }}%</span>
          </div>
          <div class="burn-row">
            <span class="burn-name">Project time elapsed</span>
            <div class="burn-track time-track"><div class="burn-fill time" :style="{ width: Math.min(100, burn.elapsed) + '%' }"></div></div>
            <span class="burn-fig">{{ burn.elapsed.toFixed(1) }}%</span>
          </div>
          <p class="small muted">
            {{ formatDate(summary.start_date) }} – {{ formatDate(summary.end_date) }}.
            <template v-if="burn.ahead > 10">Spending is running {{ burn.ahead.toFixed(0) }} points ahead of the timeline.</template>
            <template v-else-if="burn.ahead < -25">Spending is {{ (-burn.ahead).toFixed(0) }} points behind the timeline.</template>
            <template v-else>Spending is roughly in step with the timeline.</template>
          </p>
        </div>
      </div>

      <div class="card" v-for="col in columns" :key="col.key">
        <h3>{{ col.title }}</h3>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Line item</th>
                <th class="num">Approved</th>
                <th class="num">Used</th>
                <th class="num">Pending review</th>
                <th class="num">Balance</th>
                <th class="col-util">Utilized</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in summary.items" :key="r.line_item_id">
                <td><strong>{{ r.item_code }}</strong> <span class="small muted">{{ r.category_name }}</span></td>
                <td class="num">{{ formatPhp(r[col.allot]) }}</td>
                <td class="num">{{ formatPhp(r[col.used]) }}</td>
                <td class="num muted">{{ formatPhp(r[col.pending]) }}</td>
                <td class="num" :class="{ neg: Number(r[col.remaining]) < 0 }">{{ formatPhp(r[col.remaining]) }}</td>
                <td><MeterBar :pct="r[col.pct]" :status="lineStatus(r[col.pct], r[col.used], r[col.allot])" :label="`${r.item_code} ${col.short}`" /></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="!summary.items.length" class="empty">No line items configured.</p>
      </div>

      <div class="card" v-if="burnUp && burnUp.labels.length">
        <h3>Spending vs. even pace</h3>
        <p class="small muted mb-sm">
          Cumulative spending (DOST + CIT-U) against a steady pace that uses the full approved budget
          of ₱{{ formatPhp(burnUp.budget) }} by {{ formatDate(summary.end_date) }}. Above the grey line means spending faster than the timeline.
        </p>
        <LineChart
          :labels="burnUp.labels"
          :series="[
            { key: 'pace', label: 'Even pace', color: '#a3a3a3', values: burnUp.pace },
            { key: 'spent', label: 'Spent so far', color: 'var(--series-dost)', values: burnUp.spent }
          ]"
          :format="v => `₱${formatPhp(v)}`"
          :format-tick="v => formatCompactPhp(v)"
          caption="Cumulative spending against an even pace"
        />
      </div>

      <div class="card">
        <h3>Spending by month</h3>
        <MonthlySpendChart :rows="summary.monthly" />
      </div>
    </template>
  </div>
</template>

<style scoped>
.tile-label { font-size: 0.8rem; color: var(--text-muted); }
.tile-value { font-size: 1.5rem; font-weight: 650; color: #191919; margin: 0.15rem 0; }
.neg { color: #b91c1c; }
.burn { display: flex; flex-direction: column; gap: 0.5rem; }
.burn-row { display: grid; grid-template-columns: 200px 1fr 60px; gap: 0.6rem; align-items: center; }
.burn-name { font-size: 0.85rem; color: var(--text-secondary); }
.burn-track { height: 8px; border-radius: 4px; background: var(--meter-track-ok); overflow: hidden; }
.burn-fill { height: 100%; border-radius: 4px; }
.burn-fill.used { background: var(--series-dost); }
.burn-fill.time { background: #8a8a8a; }
.time-track { background: #ececec; }
.burn-fig { font-size: 0.85rem; text-align: right; font-variant-numeric: tabular-nums; }
@media (max-width: 640px) { .burn-row { grid-template-columns: 1fr 60px; } .burn-name { grid-column: 1 / -1; } }
.col-util { width: 38%; }
.mb-sm { margin-bottom: 0.5rem; }
</style>

<script setup>
// Compiled DOST Form 3-A with line-item summary, CIT-U annex and export toolbar (UC-4.1).
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { apiJson, downloadFile } from '../services/api'
import { useAuthStore } from '../stores/auth'
import { formatPhp, formatDateTime } from '../utils/format'
import '../components/charts/viz.css'
import AIInsightsCard from '../components/AIInsightsCard.vue'
import BudgetUseBar from '../components/charts/BudgetUseBar.vue'
import SegmentedShareBar from '../components/charts/SegmentedShareBar.vue'

const route = useRoute()
const authStore = useAuthStore()
const canExport = computed(() => authStore.hasRole('ENCODER', 'APPROVER'))
const report = ref(null)
const error = ref('')
const busy = ref('')

onMounted(async () => {
  try {
    report.value = await apiJson(`/api/reports/${route.params.id}`)
  } catch (e) {
    error.value = e.message
  }
})

async function download(format) {
  busy.value = format
  try {
    await downloadFile(`/api/reports/${report.value.summary.id}/export?format=${format}`, `${report.value.summary.report_number}.${format}`)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="page">
    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <template v-if="report">
      <div class="page-head">
        <div>
          <h2>{{ report.summary.report_number }}</h2>
          <p class="subtitle">
            {{ report.project_code }} — {{ report.project_title }} · {{ report.period_label }}
            · Generated {{ formatDateTime(report.summary.generated_at) }} by {{ report.summary.generated_by }}
          </p>
        </div>
        <div class="toolbar">
          <router-link :to="{ path: '/reports', query: { project: report.summary.project_id } }" class="btn">All reports</router-link>
          <button v-if="canExport" type="button" class="btn btn-primary" :disabled="!!busy" @click="download('xlsx')">{{ busy === 'xlsx' ? 'Preparing…' : 'Download Excel' }}</button>
          <button v-if="canExport" type="button" class="btn btn-primary" :disabled="!!busy" @click="download('pdf')">{{ busy === 'pdf' ? 'Preparing…' : 'Download PDF' }}</button>
        </div>
      </div>

      <div v-if="report.warnings.length" class="alert alert-warn">
        <strong>Check before submission</strong>
        <ul><li v-for="(w, i) in report.warnings" :key="i">{{ w }}</li></ul>
      </div>

      <div class="card glance viz-root">
        <h3>At a glance</h3>
        <p v-for="(para, i) in report.summary_text.split(/\n\s*\n/)" :key="i" class="para">{{ para }}</p>

        <h4>DOST budget per line item</h4>
        <div class="viz-legend legend" aria-hidden="true">
          <span><i class="viz-swatch" style="background: #84b9f3"></i>Earlier reports</span>
          <span><i class="viz-swatch" style="background: var(--series-dost)"></i>This report</span>
          <span><i class="viz-swatch" style="background: var(--meter-track-ok)"></i>Remaining</span>
          <span><i class="viz-swatch" style="background: var(--status-critical)"></i>Over budget</span>
        </div>
        <div class="use-list">
          <template v-for="li in report.line_items" :key="li.line_item_id">
            <div class="use-name"><strong>{{ li.item_code }}</strong> <span class="small muted">{{ li.category_name }}</span></div>
            <BudgetUseBar :approved="li.approved_dost" :prior="li.prior_dost" :current="li.this_report" :label="li.item_code" />
          </template>
        </div>

        <h4>This report by funding source</h4>
        <SegmentedShareBar
          :parts="[
            { name: 'DOST reimbursable', value: report.totals.dost_this_report, color: 'var(--series-dost)' },
            { name: 'CIT-U counterpart', value: report.totals.citu_this_report, color: 'var(--series-citu)' }
          ]"
          label="DOST vs CIT-U share of this report" />
      </div>

      <div class="card-grid">
        <div class="card"><div class="small muted">DOST claimed this report</div><div class="big">₱{{ formatPhp(report.totals.dost_this_report) }}</div><div class="small muted">{{ report.totals.item_count }} item(s)</div></div>
        <div class="card"><div class="small muted">Cumulative DOST to date</div><div class="big">₱{{ formatPhp(report.totals.cumulative_dost) }}</div><div class="small muted">Prior reports ₱{{ formatPhp(report.totals.prior_cumulative_dost) }}</div></div>
        <div class="card"><div class="small muted">Unexpended DOST balance</div><div class="big">₱{{ formatPhp(report.totals.balance_dost) }}</div><div class="small muted">of ₱{{ formatPhp(report.totals.approved_dost_budget) }} approved</div></div>
        <div class="card"><div class="small muted">CIT-U counterpart (annex)</div><div class="big">₱{{ formatPhp(report.totals.citu_this_report) }}</div><div class="small muted">{{ report.totals.annex_count }} item(s), not claimed</div></div>
      </div>

      <div class="card">
        <h3>Form 3-A — DOST reimbursable items</h3>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>No.</th><th>Date</th><th>OR / Invoice No.</th><th>Payee</th><th>Particulars</th><th>Line item</th><th class="num">Amount</th><th class="num">Cumulative</th><th>Receipt</th></tr></thead>
            <tbody>
              <tr><td></td><td></td><td></td><td></td><td class="muted"><em>Balance brought forward</em></td><td></td><td></td><td class="num">{{ formatPhp(report.totals.prior_cumulative_dost) }}</td><td></td></tr>
              <tr v-for="it in report.dost_items" :key="'d' + it.seq">
                <td>{{ it.seq }}</td><td>{{ it.expense_date }}</td><td>{{ it.or_number || '—' }}</td><td>{{ it.payee }}</td>
                <td>{{ it.particulars }}</td><td>{{ it.line_item_code }}</td>
                <td class="num">{{ formatPhp(it.amount) }}</td><td class="num">{{ formatPhp(it.cumulative) }}</td>
                <td><a v-if="it.drive_url" :href="it.drive_url" target="_blank" rel="noopener noreferrer">Drive ↗</a><span v-else class="muted small">—</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3>DOST disbursements by line item</h3>
        <table class="data-table">
          <thead><tr><th>Line item</th><th class="num">Approved</th><th class="num">Prior reports</th><th class="num">This report</th><th class="num">Cumulative</th><th class="num">Balance</th></tr></thead>
          <tbody>
            <tr v-for="li in report.line_items" :key="li.line_item_id">
              <td><strong>{{ li.item_code }}</strong> <span class="small muted">{{ li.category_name }}</span></td>
              <td class="num">{{ formatPhp(li.approved_dost) }}</td><td class="num">{{ formatPhp(li.prior_dost) }}</td>
              <td class="num">{{ formatPhp(li.this_report) }}</td><td class="num">{{ formatPhp(li.cumulative) }}</td>
              <td class="num" :style="{ color: Number(li.balance) < 0 ? '#b91c1c' : undefined }">{{ formatPhp(li.balance) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="card">
        <h3>Annex — CIT-U counterpart expenses</h3>
        <div v-if="!report.citu_items.length" class="empty">No CIT-U counterpart items in this report.</div>
        <table v-else class="data-table">
          <thead><tr><th>No.</th><th>Date</th><th>OR / Invoice No.</th><th>Payee</th><th>Particulars</th><th>Line item</th><th class="num">Amount</th><th class="num">Cumulative</th></tr></thead>
          <tbody>
            <tr v-for="it in report.citu_items" :key="'c' + it.seq">
              <td>{{ it.seq }}</td><td>{{ it.expense_date }}</td><td>{{ it.or_number || '—' }}</td><td>{{ it.payee }}</td>
              <td>{{ it.particulars }}</td><td>{{ it.line_item_code }}</td>
              <td class="num">{{ formatPhp(it.amount) }}</td><td class="num">{{ formatPhp(it.cumulative) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <AIInsightsCard v-if="canExport" :report-id="report.summary.id" />
    </template>
  </div>
</template>

<style scoped>
.glance .para { font-size: 0.92rem; line-height: 1.55; margin-bottom: 0.5rem; max-width: 880px; }
.glance h4 { font-size: 0.9rem; margin: 1rem 0 0.4rem; color: #334155; }
.glance .legend { margin-bottom: 0.4rem; }
.use-list { display: grid; grid-template-columns: minmax(180px, 280px) 1fr; gap: 0.45rem 1rem; align-items: center; }
@media (max-width: 640px) { .use-list { grid-template-columns: 1fr; } }
.big { font-size: 1.35rem; font-weight: 650; margin: 0.15rem 0; }
</style>

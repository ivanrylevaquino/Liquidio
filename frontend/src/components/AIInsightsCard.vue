<script setup>
// Optional UC-5.1 / SDD AIInsightsCard: executive narrative + charts. Works without AI (template).
import { ref, computed } from 'vue'
import { apiJson } from '../services/api'
import { formatPhp } from '../utils/format'
import MeterBar from './charts/MeterBar.vue'
import SegmentedShareBar from './charts/SegmentedShareBar.vue'

const props = defineProps({ reportId: { type: Number, required: true } })

const open = ref(false)
const loading = ref(false)
const error = ref('')
const data = ref(null)
const copied = ref(false)

async function generate() {
  open.value = true
  loading.value = true
  error.value = ''
  try {
    data.value = await apiJson(`/api/reports/${props.reportId}/insights`, { method: 'POST' })
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

async function copy() {
  await navigator.clipboard.writeText(data.value.narrative)
  copied.value = true
  setTimeout(() => { copied.value = false }, 1500)
}

const rows = computed(() => (data.value?.budget_vs_actual || []).map(b => {
  const approved = Number(b.approved_dost)
  const cum = Number(b.cumulative_dost)
  const pct = approved > 0 ? Math.round((cum / approved) * 1000) / 10 : null
  return { ...b, pct, status: cum > approved ? 'OVER' : pct !== null && pct >= 80 ? 'WARNING' : 'OK' }
}))
const share = computed(() => data.value ? [
  { name: 'DOST Reimbursable', value: data.value.dost_total, color: 'var(--series-dost)' },
  { name: 'CIT-U Counterpart', value: data.value.citu_total, color: 'var(--series-citu)' }
] : [])
</script>

<template>
  <div class="card">
    <div class="head">
      <h3>Visual insights &amp; executive summary <span class="badge badge-muted">Optional</span></h3>
      <button type="button" class="btn" :disabled="loading" @click="generate">{{ data ? 'Regenerate' : 'Generate summary & charts' }}</button>
    </div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="loading" class="empty">Preparing summary…</div>
    <template v-if="open && data && !loading">
      <div class="narrative">
        <div class="toolbar" style="justify-content: space-between">
          <span class="badge" :class="data.source === 'gemini' ? 'badge-info' : 'badge-muted'">{{ data.source === 'gemini' ? 'AI-generated (Gemini)' : 'Template summary' }}</span>
          <button type="button" class="btn btn-sm" @click="copy">{{ copied ? 'Copied' : 'Copy text' }}</button>
        </div>
        <p v-for="(para, i) in data.narrative.split(/\n\s*\n/)" :key="i">{{ para }}</p>
        <p v-for="(n, i) in data.notes" :key="'n' + i" class="small muted">{{ n }}</p>
      </div>

      <h4>DOST budget vs. cumulative disbursement per line item</h4>
      <table class="data-table">
        <thead><tr><th>Line item</th><th class="num">Approved</th><th class="num">This report</th><th class="num">Cumulative</th><th style="min-width: 260px">Used</th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.item_code">
            <td><strong>{{ r.item_code }}</strong> <span class="small muted">{{ r.category_name }}</span></td>
            <td class="num">{{ formatPhp(r.approved_dost) }}</td>
            <td class="num">{{ formatPhp(r.this_report) }}</td>
            <td class="num">{{ formatPhp(r.cumulative_dost) }}</td>
            <td><MeterBar :pct="r.pct" :status="r.status" :label="r.item_code" /></td>
          </tr>
        </tbody>
      </table>

      <h4>Funding share of this report</h4>
      <SegmentedShareBar :parts="share" label="DOST vs CIT-U share of this report" />
    </template>
  </div>
</template>

<style scoped>
.head { display: flex; justify-content: space-between; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
.head h3 { margin: 0; }
.narrative { background: #f8fafc; border: 1px solid var(--border); border-radius: 8px; padding: 0.8rem; margin: 0.8rem 0; display: flex; flex-direction: column; gap: 0.5rem; font-size: 0.9rem; }
h4 { font-size: 0.9rem; margin: 1rem 0 0.5rem; color: #334155; }
</style>

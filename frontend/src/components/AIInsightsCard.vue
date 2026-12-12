<script setup>
// Optional UC-5.1: AI-written executive summary. Shown only when an AI key is configured;
// the deterministic summary and charts are always on the report page.
import { ref, onMounted } from 'vue'
import { apiJson } from '../services/api'

const props = defineProps({ reportId: { type: Number, required: true } })

const enabled = ref(false)
const loading = ref(false)
const error = ref('')
const data = ref(null)
const copied = ref(false)

onMounted(async () => {
  try {
    const caps = await apiJson('/api/system/capabilities')
    enabled.value = caps.ai_narrative !== 'template'
  } catch {
    enabled.value = false
  }
})

async function generate() {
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
</script>

<template>
  <div class="card">
    <div class="head">
      <h3>AI-written summary <span class="badge badge-muted">Optional</span></h3>
      <button type="button" class="btn" :disabled="loading" @click="generate">{{ loading ? 'Writing…' : data ? 'Write again' : enabled ? 'Write AI summary' : 'Write summary' }}</button>
    </div>
    <p class="small muted">Optional. {{ enabled ? 'The report is complete without it.' : 'No AI key is set, so this summary is built from a template using the report figures.' }}</p>
    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="data" class="narrative">
      <div class="toolbar toolbar-split">
        <span class="badge" :class="data.source === 'template' ? 'badge-muted' : 'badge-info'">{{ data.source === 'template' ? 'Template summary (AI did not answer)' : 'AI-generated' }}</span>
        <button type="button" class="btn btn-sm" @click="copy">{{ copied ? 'Copied' : 'Copy text' }}</button>
      </div>
      <p v-for="(para, i) in data.narrative.split(/\n\s*\n/)" :key="i">{{ para }}</p>
      <p v-for="(n, i) in data.notes" :key="'n' + i" class="small muted">{{ n }}</p>
    </div>
  </div>
</template>

<style scoped>
.head { display: flex; justify-content: space-between; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
.head h3 { margin: 0; }
.narrative { background: #f8fafc; border: 1px solid var(--border); border-radius: 8px; padding: 0.8rem; margin-top: 0.8rem; display: flex; flex-direction: column; gap: 0.5rem; font-size: 0.9rem; }
.toolbar-split { justify-content: space-between; }
</style>

<script setup>
// REQ-301: maintain the deterministic funding classification rules (ADMIN edits, everyone reads).
import { ref, onMounted } from 'vue'
import { apiJson } from '../services/api'
import { useAuthStore } from '../stores/auth'
import { FUNDING_LABELS } from '../utils/format'

const authStore = useAuthStore()
const rules = ref([])
const error = ref('')
const notice = ref('')
const editingId = ref(null)
const blank = () => ({ keyword_or_category: '', funding_source: 'DOST_REIMBURSABLE', description: '', priority: 100, is_active: true })
const form = ref(blank())

async function load() {
  try { rules.value = await apiJson('/api/classification-rules') } catch (e) { error.value = e.message }
}
onMounted(load)

function edit(rule) {
  editingId.value = rule.id
  form.value = { ...rule, description: rule.description || '' }
}
function cancel() {
  editingId.value = null
  form.value = blank()
}

async function save() {
  error.value = ''
  notice.value = ''
  try {
    const body = JSON.stringify({ ...form.value, priority: Number(form.value.priority), description: form.value.description || null })
    if (editingId.value) await apiJson(`/api/classification-rules/${editingId.value}`, { method: 'PUT', body })
    else await apiJson('/api/classification-rules', { method: 'POST', body })
    notice.value = 'Rule saved.'
    cancel()
    load()
  } catch (e) {
    error.value = e.message
  }
}

async function toggle(rule) {
  try {
    await apiJson(`/api/classification-rules/${rule.id}`, { method: 'PUT', body: JSON.stringify({ ...rule, is_active: !rule.is_active }) })
    load()
  } catch (e) {
    error.value = e.message
  }
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>Funding Classification Rules</h2>
        <p class="subtitle">A keyword found in the vendor, description or line-item category suggests DOST Reimbursable or CIT-U Counterpart. Lower priority numbers are checked first. Staff must justify going against a rule.</p>
      </div>
    </div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="notice" class="alert alert-ok">{{ notice }}</div>
    <div class="alert alert-info">The starter rules come from the examples in the SRS (UC-3.1). Review them against the office's actual DOST/CIT-U policy.</div>

    <div v-if="authStore.hasRole('ADMIN')" class="card">
      <h3>{{ editingId ? `Edit rule #${editingId}` : 'Add a rule' }}</h3>
      <form class="form-grid" @submit.prevent="save">
        <div class="form-group"><label for="r-kw">Keyword *</label><input id="r-kw" class="input" v-model="form.keyword_or_category" required minlength="2" maxlength="100" placeholder="e.g. electricity" /></div>
        <div class="form-group">
          <label for="r-src">Suggests *</label>
          <select id="r-src" class="select" v-model="form.funding_source">
            <option value="DOST_REIMBURSABLE">DOST Reimbursable</option>
            <option value="CITU_COUNTERPART">CIT-U Counterpart</option>
          </select>
        </div>
        <div class="form-group"><label for="r-pr">Priority</label><input id="r-pr" class="input" type="number" min="0" max="10000" v-model="form.priority" /></div>
        <div class="form-group full"><label for="r-desc">Reason shown to staff</label><input id="r-desc" class="input" v-model="form.description" maxlength="255" placeholder="Why this kind of expense is charged here" /></div>
        <div class="form-group"><label><input type="checkbox" v-model="form.is_active" /> Active</label></div>
        <div class="toolbar full" style="justify-content: flex-end">
          <button v-if="editingId" type="button" class="btn" @click="cancel">Cancel</button>
          <button type="submit" class="btn btn-primary">Save rule</button>
        </div>
      </form>
    </div>

    <div class="card">
      <table class="data-table">
        <thead><tr><th>Priority</th><th>Keyword</th><th>Suggests</th><th>Reason</th><th>Status</th><th v-if="authStore.hasRole('ADMIN')"></th></tr></thead>
        <tbody>
          <tr v-for="r in rules" :key="r.id" :style="{ opacity: r.is_active ? 1 : 0.55 }">
            <td class="num">{{ r.priority }}</td>
            <td><strong>{{ r.keyword_or_category }}</strong></td>
            <td>{{ FUNDING_LABELS[r.funding_source] }}</td>
            <td class="small">{{ r.description || '—' }}</td>
            <td><span class="badge" :class="r.is_active ? 'badge-ok' : 'badge-muted'">{{ r.is_active ? 'Active' : 'Inactive' }}</span></td>
            <td v-if="authStore.hasRole('ADMIN')" class="toolbar">
              <button type="button" class="btn btn-sm" @click="edit(r)">Edit</button>
              <button type="button" class="btn btn-sm" @click="toggle(r)">{{ r.is_active ? 'Deactivate' : 'Activate' }}</button>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-if="!rules.length" class="empty">No rules yet: every expense defaults to DOST Reimbursable and staff choose.</p>
    </div>
  </div>
</template>

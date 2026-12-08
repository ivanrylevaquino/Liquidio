<script setup>
// Shared expense form: manual entry (UC-1.2), OCR review/confirm (UC-2.2),
// rule suggestion (UC-3.1), split + override (UC-3.2), edit after return (UC-4.3).
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { apiFetch, apiJson } from '../services/api'
import { formatPhp, todayIso } from '../utils/format'
import ConfidenceIndicator from './ConfidenceIndicator.vue'
import ClassificationSuggestionBar from './ClassificationSuggestionBar.vue'
import ReceiptSplitEditor from './ReceiptSplitEditor.vue'
import ReceiptComplianceCard from './ReceiptComplianceCard.vue'

const props = defineProps({
  projectId: { type: Number, required: true },
  project: { type: Object, default: null },
  lineItems: { type: Array, default: () => [] },
  initial: { type: Object, default: () => ({}) },
  confidence: { type: Object, default: null },
  receiptImageId: { type: Number, default: null },
  expenseId: { type: Number, default: null },
  encodingStartedAt: { type: String, default: null },
  submitLabel: { type: String, default: 'Save Expense' }
})
const emit = defineEmits(['saved', 'cancel'])

const FIELDS = ['expense_date', 'total_amount', 'or_number', 'vendor_name', 'vendor_tin', 'vendor_address', 'payor_name', 'description', 'paper_file_ref']
const INSTITUTION_RE = /\bCIT\s*-?\s*U\b|\bCIT\s+UNIVERSITY\b|CEBU\s+INSTITUTE\s+OF\s+TECHNOLOGY/i
const CLAIMABLE = ['DOST_REIMBURSABLE', 'CITU_COUNTERPART']

function blankForm() {
  const f = {}
  for (const k of FIELDS) f[k] = ''
  f.expense_date = todayIso()
  return f
}

const form = ref(blankForm())
const original = ref({})
const splits = ref([])
const overrideReason = ref('')
const suggestion = ref(null)
const suggestionLoading = ref(false)
const sourceTouched = ref(false)
const amountTouched = ref(false)
const isSubmitting = ref(false)
const errorMessage = ref('')

function reset() {
  const f = blankForm()
  for (const k of FIELDS) {
    if (props.initial[k] !== undefined && props.initial[k] !== null) f[k] = String(props.initial[k])
  }
  form.value = f
  original.value = { ...f }
  overrideReason.value = props.initial.override_reason || ''
  errorMessage.value = ''
  suggestion.value = null
  if (props.initial.splits && props.initial.splits.length) {
    splits.value = props.initial.splits.map(s => ({
      funding_source: s.funding_source,
      line_item_id: s.line_item_id,
      amount: Number(s.allocated_amount ?? s.amount).toFixed(2)
    }))
    sourceTouched.value = true
    // A single portion keeps following the total; several portions are the user's split
    amountTouched.value = splits.value.length > 1
  } else {
    splits.value = [{ funding_source: 'DOST_REIMBURSABLE', line_item_id: props.lineItems[0]?.id ?? null, amount: f.total_amount }]
    sourceTouched.value = false
    amountTouched.value = false
  }
}
watch(() => [props.initial, props.lineItems], reset, { immediate: true })

// A single untouched portion follows the receipt total
watch(() => form.value.total_amount, total => {
  if (splits.value.length === 1 && !amountTouched.value) {
    splits.value = [{ ...splits.value[0], amount: total }]
  }
})

function onSplitTouched(key) {
  if (key === 'funding_source' || key === 'rows') sourceTouched.value = true
  if (key === 'amount' || key === 'rows') amountTouched.value = true
}

const primaryLineItemId = computed(() => splits.value.find(s => CLAIMABLE.includes(s.funding_source) && s.line_item_id)?.line_item_id ?? null)

// ---- UC-3.1 suggestion (debounced)
let timer = null
let requestSeq = 0
async function fetchSuggestion() {
  const seq = ++requestSeq
  suggestionLoading.value = true
  try {
    const data = await apiJson('/api/classification/suggest', {
      method: 'POST',
      body: JSON.stringify({
        project_id: props.projectId,
        line_item_id: primaryLineItemId.value,
        vendor_name: form.value.vendor_name,
        description: form.value.description,
        amount: Number(form.value.total_amount) > 0 ? Number(form.value.total_amount).toFixed(2) : null
      })
    })
    if (seq !== requestSeq) return
    suggestion.value = data
    if (!sourceTouched.value && splits.value.length === 1 && CLAIMABLE.includes(splits.value[0].funding_source)) {
      splits.value = [{ ...splits.value[0], funding_source: data.funding_source }]
    }
  } catch {
    if (seq === requestSeq) suggestion.value = null // rules unavailable: staff choose manually (REQ-205)
  } finally {
    if (seq === requestSeq) suggestionLoading.value = false
  }
}
watch(() => [form.value.vendor_name, form.value.description, form.value.total_amount, primaryLineItemId.value, props.projectId], () => {
  clearTimeout(timer)
  timer = setTimeout(fetchSuggestion, 350)
}, { immediate: true })
onBeforeUnmount(() => clearTimeout(timer))

const suggestionAgrees = computed(() => {
  if (!suggestion.value) return true
  return splits.value.filter(s => CLAIMABLE.includes(s.funding_source)).every(s => s.funding_source === suggestion.value.funding_source)
})
const needsOverride = computed(() => !!suggestion.value && !suggestion.value.is_default && !suggestionAgrees.value)

function applySuggestion(source) {
  splits.value = splits.value.map(s => (CLAIMABLE.includes(s.funding_source) ? { ...s, funding_source: source } : s))
  sourceTouched.value = false
}
function applySplit(parts) {
  splits.value = parts.map(p => ({ funding_source: p.funding_source, line_item_id: p.line_item_id, amount: Number(p.amount).toFixed(2) }))
  sourceTouched.value = true
  amountTouched.value = true
}

// ---- UC-2.3 compliance preview (the server repeats every check on save)
const payorType = computed(() => {
  const name = (form.value.payor_name || '').trim()
  if (!name) return 'BLANK'
  return INSTITUTION_RE.test(name) ? 'INSTITUTION' : 'PERSONAL'
})
const previewChecks = computed(() => {
  const d = form.value.expense_date
  const p = props.project
  return {
    timeline: d && p ? d >= p.start_date && d <= p.end_date : undefined,
    vendor: !!form.value.vendor_name.trim(),
    tin: !!form.value.vendor_tin.trim(),
    payor: payorType.value !== 'PERSONAL'
  }
})

const totalCents = computed(() => Math.round(Number(form.value.total_amount || 0) * 100))
const allocatedCents = computed(() => splits.value.reduce((s, r) => s + Math.round(Number(r.amount || 0) * 100), 0))
const canSubmit = computed(() =>
  totalCents.value > 0 &&
  allocatedCents.value === totalCents.value &&
  splits.value.every(s => Number(s.amount) > 0 && (s.funding_source === 'NON_REIMBURSABLE' || s.line_item_id)) &&
  (!needsOverride.value || overrideReason.value.trim().length >= 5) &&
  !!form.value.expense_date
)

function edited(field) {
  return props.confidence && original.value[field] !== form.value[field]
}

async function handleSubmit() {
  errorMessage.value = ''
  if (!canSubmit.value) return
  isSubmitting.value = true
  const body = {
    expense_date: form.value.expense_date,
    vendor_name: form.value.vendor_name,
    vendor_tin: form.value.vendor_tin || null,
    vendor_address: form.value.vendor_address || null,
    payor_name: form.value.payor_name,
    total_amount: (totalCents.value / 100).toFixed(2),
    description: form.value.description || null,
    or_number: form.value.or_number || null,
    paper_file_ref: form.value.paper_file_ref || null,
    override_reason: needsOverride.value ? overrideReason.value.trim() : null,
    splits: splits.value.map(s => ({
      funding_source: s.funding_source,
      line_item_id: s.funding_source === 'NON_REIMBURSABLE' ? null : s.line_item_id,
      amount: Number(s.amount).toFixed(2)
    }))
  }
  try {
    let res
    if (props.expenseId) {
      res = await apiFetch(`/api/expenses/${props.expenseId}`, { method: 'PUT', body: JSON.stringify(body) })
    } else {
      res = await apiFetch('/api/expenses', {
        method: 'POST',
        body: JSON.stringify({
          ...body,
          project_id: props.projectId,
          receipt_image_id: props.receiptImageId,
          encoding_started_at: props.encodingStartedAt
        })
      })
    }
    const data = await res.json()
    if (!res.ok) {
      const detail = Array.isArray(data.detail) ? data.detail.map(d => d.msg).join('; ') : data.detail
      throw new Error(detail || 'Failed to save the expense.')
    }
    emit('saved', data)
  } catch (e) {
    errorMessage.value = e.message
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <form class="editor" @submit.prevent="handleSubmit">
    <div v-if="errorMessage" class="alert alert-error">{{ errorMessage }}</div>

    <div class="form-grid">
      <div class="form-group">
        <label for="f-date">Receipt date * <ConfidenceIndicator v-if="confidence" :level="confidence.expense_date" :edited="edited('expense_date')" /></label>
        <input id="f-date" class="input" type="date" v-model="form.expense_date" required :disabled="isSubmitting" />
      </div>
      <div class="form-group">
        <label for="f-total">Total amount (PHP) * <ConfidenceIndicator v-if="confidence" :level="confidence.total_amount" :edited="edited('total_amount')" /></label>
        <input id="f-total" class="input" type="number" step="0.01" min="0.01" v-model="form.total_amount" required placeholder="0.00" :disabled="isSubmitting" />
      </div>
      <div class="form-group">
        <label for="f-or">OR / invoice no. <ConfidenceIndicator v-if="confidence" :level="confidence.or_number" :edited="edited('or_number')" /></label>
        <input id="f-or" class="input" v-model="form.or_number" maxlength="50" placeholder="e.g. 0045678" :disabled="isSubmitting" />
      </div>
      <div class="form-group">
        <label for="f-vendor">Vendor name <ConfidenceIndicator v-if="confidence" :level="confidence.vendor_name" :edited="edited('vendor_name')" /></label>
        <input id="f-vendor" class="input" v-model="form.vendor_name" maxlength="150" placeholder="Business name on the receipt" :disabled="isSubmitting" />
      </div>
      <div class="form-group">
        <label for="f-tin">Vendor TIN <ConfidenceIndicator v-if="confidence" :level="confidence.vendor_tin" :edited="edited('vendor_tin')" /></label>
        <input id="f-tin" class="input" v-model="form.vendor_tin" maxlength="30" placeholder="000-000-000-000" :disabled="isSubmitting" />
      </div>
      <div class="form-group">
        <label for="f-payor">Payor on receipt <ConfidenceIndicator v-if="confidence" :level="confidence.payor_name" :edited="edited('payor_name')" /></label>
        <input id="f-payor" class="input" v-model="form.payor_name" maxlength="100" placeholder="CIT-U, or leave blank" :disabled="isSubmitting" />
        <span class="small" :class="payorType === 'PERSONAL' ? 'warn-text' : 'muted'">
          {{ payorType === 'INSTITUTION' ? 'Issued to CIT-U' : payorType === 'BLANK' ? 'Blank payor (allowed)' : 'Issued to someone other than CIT-U — not eligible for DOST' }}
        </span>
      </div>
      <div class="form-group full">
        <label for="f-address">Vendor address <ConfidenceIndicator v-if="confidence" :level="confidence.vendor_address" :edited="edited('vendor_address')" /></label>
        <input id="f-address" class="input" v-model="form.vendor_address" maxlength="255" placeholder="Street, City" :disabled="isSubmitting" />
      </div>
      <div class="form-group full">
        <label for="f-desc">Particulars / description</label>
        <input id="f-desc" class="input" v-model="form.description" placeholder="What was bought and why" :disabled="isSubmitting" />
      </div>
      <div class="form-group">
        <label for="f-paper">Paper receipt filed at</label>
        <input id="f-paper" class="input" v-model="form.paper_file_ref" maxlength="100" placeholder="e.g. Binder 2026-A, p. 14" :disabled="isSubmitting" />
      </div>
    </div>

    <ClassificationSuggestionBar
      :suggestion="suggestion"
      :loading="suggestionLoading"
      :agrees="suggestionAgrees"
      @apply="applySuggestion"
      @apply-split="applySplit"
    />

    <ReceiptSplitEditor
      v-model="splits"
      :total="form.total_amount"
      :line-items="lineItems"
      :disabled="isSubmitting"
      @touched="onSplitTouched"
    />

    <div v-if="needsOverride" class="form-group">
      <label for="f-override">Override justification * <span class="muted small">(the suggestion came from a rule)</span></label>
      <textarea id="f-override" class="textarea" rows="2" v-model="overrideReason" maxlength="255"
        placeholder="Why this receipt is charged differently from the rule" :disabled="isSubmitting"></textarea>
    </div>

    <ReceiptComplianceCard :checks="previewChecks" preview />

    <div class="actions">
      <span class="small muted">Total ₱{{ formatPhp(totalCents / 100) }}</span>
      <button type="button" class="btn" @click="emit('cancel')" :disabled="isSubmitting">Cancel</button>
      <button type="submit" class="btn btn-primary" :disabled="isSubmitting || !canSubmit">
        {{ isSubmitting ? 'Saving…' : submitLabel }}
      </button>
    </div>
  </form>
</template>

<style scoped>
.editor { display: flex; flex-direction: column; gap: 0.85rem; }
.actions { display: flex; justify-content: flex-end; align-items: center; gap: 0.6rem; }
.actions .small { margin-right: auto; }
.warn-text { color: #b91c1c; font-weight: 600; }
</style>

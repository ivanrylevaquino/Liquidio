<script setup>
// SDD ReceiptSplitModal: split one receipt across funding sources and line items (UC-3.2, REQ-303)
import { computed } from 'vue'
import { formatPhp } from '../utils/format'

const props = defineProps({
  modelValue: { type: Array, required: true },
  total: { type: [Number, String], default: 0 },
  lineItems: { type: Array, default: () => [] },
  disabled: { type: Boolean, default: false }
})
const emit = defineEmits(['update:modelValue', 'touched'])

const cents = v => Math.round(Number(v || 0) * 100)
const allocated = computed(() => props.modelValue.reduce((s, r) => s + cents(r.amount), 0))
const unallocated = computed(() => cents(props.total) - allocated.value)

function update(i, key, value) {
  const rows = props.modelValue.map((r, idx) => (idx === i ? { ...r, [key]: value } : r))
  if (key === 'funding_source' && value === 'NON_REIMBURSABLE') rows[i].line_item_id = null
  if (key === 'funding_source' && value !== 'NON_REIMBURSABLE' && !rows[i].line_item_id) {
    rows[i].line_item_id = props.lineItems[0]?.id ?? null
  }
  emit('update:modelValue', rows)
  emit('touched', key)
}

function addRow(source = 'CITU_COUNTERPART') {
  const remaining = Math.max(unallocated.value, 0) / 100
  const rows = [...props.modelValue, {
    funding_source: source,
    line_item_id: source === 'NON_REIMBURSABLE' ? null : (props.modelValue[0]?.line_item_id ?? props.lineItems[0]?.id ?? null),
    amount: remaining ? remaining.toFixed(2) : ''
  }]
  emit('update:modelValue', rows)
  emit('touched', 'rows')
}

function removeRow(i) {
  emit('update:modelValue', props.modelValue.filter((_, idx) => idx !== i))
  emit('touched', 'rows')
}

function lineLabel(item) {
  return `${item.item_code} — ${item.category_name} (DOST ₱${formatPhp(item.remaining_dost)} | CIT-U ₱${formatPhp(item.remaining_citu)} left)`
}
</script>

<template>
  <div class="split-card">
    <div class="split-head">
      <strong>Funding allocation</strong>
      <span class="small" :class="unallocated === 0 ? 'ok' : 'bad'">
        {{ unallocated === 0 ? 'Fully allocated' : `Unallocated: ₱${formatPhp(unallocated / 100)}` }}
      </span>
    </div>
    <div v-for="(row, i) in modelValue" :key="i" class="split-row">
      <select class="select src" :value="row.funding_source" :disabled="disabled" @change="update(i, 'funding_source', $event.target.value)" :aria-label="`Portion ${i + 1} funding source`">
        <option value="DOST_REIMBURSABLE">DOST Reimbursable</option>
        <option value="CITU_COUNTERPART">CIT-U Counterpart</option>
        <option value="NON_REIMBURSABLE">Personal / not claimed</option>
      </select>
      <select
        class="select li"
        :value="row.line_item_id ?? ''"
        :disabled="disabled || row.funding_source === 'NON_REIMBURSABLE'"
        @change="update(i, 'line_item_id', Number($event.target.value))"
        :aria-label="`Portion ${i + 1} line item`"
      >
        <option v-if="row.funding_source === 'NON_REIMBURSABLE'" value="">— not charged to the budget —</option>
        <option v-for="item in lineItems" :key="item.id" :value="item.id">{{ lineLabel(item) }}</option>
      </select>
      <input
        class="input amt"
        type="number"
        step="0.01"
        min="0.01"
        placeholder="0.00"
        :value="row.amount"
        :disabled="disabled"
        @input="update(i, 'amount', $event.target.value)"
        :aria-label="`Portion ${i + 1} amount`"
      />
      <button v-if="modelValue.length > 1" type="button" class="icon-btn" :disabled="disabled" @click="removeRow(i)" aria-label="Remove portion">&times;</button>
    </div>
    <div class="toolbar">
      <button type="button" class="btn btn-sm" :disabled="disabled" @click="addRow('CITU_COUNTERPART')">+ Split portion</button>
      <button type="button" class="btn btn-sm" :disabled="disabled" @click="addRow('NON_REIMBURSABLE')">+ Personal portion</button>
    </div>
    <p class="small muted">Portions must add up exactly to the receipt total. A personal portion stays on record but is never claimed.</p>
  </div>
</template>

<style scoped>
.split-card { border: 1px solid var(--border); border-radius: 8px; padding: 0.75rem; display: flex; flex-direction: column; gap: 0.5rem; }
.split-head { display: flex; justify-content: space-between; align-items: center; }
/* Source + amount (+ remove) on one line, line item full width below, so the line item stays readable in the narrow card. */
.split-row { display: grid; grid-template-columns: minmax(0, 1fr) 120px 28px; gap: 0.4rem; align-items: center; padding-bottom: 0.4rem; border-bottom: 1px solid var(--rule); }
.split-row .src { grid-column: 1; grid-row: 1; }
.split-row .amt { grid-column: 2; grid-row: 1; }
.split-row .icon-btn { grid-column: 3; grid-row: 1; }
.split-row .li { grid-column: 1 / -1; grid-row: 2; }
.ok { color: var(--ok); font-weight: 600; }
.bad { color: var(--bad); font-weight: 600; }
</style>

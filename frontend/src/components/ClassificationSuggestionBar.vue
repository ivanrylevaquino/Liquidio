<script setup>
// SDD ClassificationSuggestionBar: suggested funding source with the rule behind it (UC-3.1)
import { FUNDING_LABELS, formatPhp } from '../utils/format'

defineProps({
  suggestion: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  agrees: { type: Boolean, default: true }
})
const emit = defineEmits(['apply', 'apply-split'])
</script>

<template>
  <div class="suggest" :class="{ mismatch: suggestion && !agrees && !suggestion.is_default }">
    <div v-if="loading && !suggestion" class="small muted">Checking classification rules…</div>
    <template v-else-if="suggestion">
      <div class="row">
        <span class="small muted">Suggested funding</span>
        <strong>{{ FUNDING_LABELS[suggestion.funding_source] }}</strong>
        <span class="badge" :class="suggestion.is_default ? 'badge-muted' : 'badge-maroon'">
          {{ suggestion.is_default ? 'Default — review' : `Rule: ${suggestion.rule_keyword}` }}
        </span>
        <button v-if="!agrees" type="button" class="btn btn-sm" @click="emit('apply', suggestion.funding_source)">Use suggestion</button>
      </div>
      <div class="small muted reason">{{ suggestion.reason }}</div>
      <div v-if="suggestion.suggested_split && suggestion.suggested_split.length > 1" class="split-hint">
        <span class="small">{{ suggestion.split_reason }}</span>
        <button type="button" class="btn btn-sm" @click="emit('apply-split', suggestion.suggested_split)">
          Apply split
          ({{ suggestion.suggested_split.map(p => `${p.funding_source === 'DOST_REIMBURSABLE' ? 'DOST' : 'CIT-U'} ₱${formatPhp(p.amount)}`).join(' + ') }})
        </button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.suggest { border: 1px solid #e2e8f0; background: #f8fafc; border-radius: 8px; padding: 0.6rem 0.8rem; display: flex; flex-direction: column; gap: 0.3rem; }
.suggest.mismatch { border-color: #fcd34d; background: #fffbeb; }
.row { display: flex; gap: 0.5rem; align-items: center; flex-wrap: wrap; }
.reason { line-height: 1.35; }
.split-hint { display: flex; gap: 0.5rem; align-items: center; flex-wrap: wrap; border-top: 1px dashed #e2e8f0; padding-top: 0.35rem; }
</style>

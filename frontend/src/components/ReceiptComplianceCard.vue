<script setup>
// SDD ReceiptComplianceCard: timeline / vendor / TIN / payor checklist (UC-2.3)
import { computed } from 'vue'

const props = defineProps({
  checks: { type: Object, default: () => ({}) },
  title: { type: String, default: 'Compliance checks' },
  preview: { type: Boolean, default: false }
})

const rows = computed(() => [
  { key: 'timeline', label: 'Date within project timeline' },
  { key: 'vendor', label: 'Vendor name present' },
  { key: 'tin', label: 'Vendor TIN present' },
  { key: 'payor', label: 'Issued to CIT-U or blank payor' }
].map(r => ({ ...r, ok: props.checks[r.key] })))
</script>

<template>
  <div class="compliance">
    <div class="small"><strong>{{ title }}</strong> <span v-if="preview" class="muted">(preview — final check on save)</span></div>
    <ul>
      <li v-for="r in rows" :key="r.key" :class="r.ok === false ? 'fail' : r.ok === true ? 'pass' : 'unknown'">
        <span aria-hidden="true">{{ r.ok === false ? '✖' : r.ok === true ? '✔' : '•' }}</span>
        {{ r.label }}
        <span class="sr-only">{{ r.ok === false ? 'failed' : r.ok === true ? 'passed' : 'not checked' }}</span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.compliance { border: 1px solid var(--border); border-radius: 8px; padding: 0.6rem 0.8rem; background: #fff; }
ul { list-style: none; display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 0.2rem 0.75rem; margin-top: 0.3rem; font-size: 0.82rem; }
.pass { color: #166534; }
.fail { color: #b91c1c; font-weight: 600; }
.unknown { color: #64748b; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
</style>

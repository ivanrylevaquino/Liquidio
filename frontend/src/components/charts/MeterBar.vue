<script setup>
// Meter: one ratio against its limit. Fill carries severity; the track is a lighter step
// of the same hue; status is also given as icon + label, never by color alone.
import { computed } from 'vue'
import './viz.css'

const props = defineProps({
  pct: { type: Number, default: null },
  status: { type: String, default: 'OK' }, // OK | WARNING | OVER
  label: { type: String, default: '' }
})

const tone = computed(() => (props.status === 'OVER' ? 'critical' : props.status === 'WARNING' ? 'warning' : 'ok'))
const width = computed(() => Math.max(0, Math.min(100, props.pct ?? (props.status === 'OVER' ? 100 : 0))))
const statusText = computed(() => {
  if (props.status === 'OVER') return 'Over budget'
  if (props.status === 'WARNING') return 'Near limit'
  return props.pct === null ? 'No allotment' : 'Within budget'
})
const icon = computed(() => (props.status === 'OVER' ? '✖' : props.status === 'WARNING' ? '▲' : props.pct === null ? '' : '✓'))
</script>

<template>
  <div class="viz-root meter-wrap">
    <div
      class="meter"
      :class="`track-${tone}`"
      role="meter"
      :aria-valuenow="pct ?? 0"
      aria-valuemin="0"
      aria-valuemax="100"
      :aria-label="`${label} ${pct === null ? 'no allotment' : pct + '% used'}, ${statusText}`"
    >
      <div class="fill" :class="`fill-${tone}`" :style="{ width: width + '%' }"></div>
    </div>
    <span class="figure">{{ pct === null ? '—' : `${pct.toFixed(1)}%` }}</span>
    <span class="status" :title="statusText"><span aria-hidden="true">{{ icon }}</span> {{ statusText }}</span>
  </div>
</template>

<style scoped>
.meter-wrap { display: grid; grid-template-columns: minmax(80px, 1fr) 52px 104px; align-items: center; gap: 0.5rem; }
.meter { height: 8px; border-radius: 4px; overflow: hidden; }
.fill { height: 100%; border-radius: 4px; }
.track-ok { background: var(--meter-track-ok); }
.track-warning { background: var(--meter-track-warning); }
.track-critical { background: var(--meter-track-critical); }
.fill-ok { background: var(--series-dost); }
.fill-warning { background: var(--status-warning); }
.fill-critical { background: var(--status-critical); }
.figure { font-size: 0.8rem; font-variant-numeric: tabular-nums; text-align: right; color: var(--text-primary); }
.status { font-size: 0.75rem; color: var(--text-secondary); white-space: nowrap; }
</style>

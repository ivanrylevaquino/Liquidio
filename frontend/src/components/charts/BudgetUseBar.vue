<script setup>
// One line item's DOST budget: earlier reports + this report + remaining (red when over).
import { computed } from 'vue'
import { formatPhp } from '../../utils/format'
import './viz.css'

const props = defineProps({
  approved: { type: [Number, String], required: true },
  prior: { type: [Number, String], default: 0 },
  current: { type: [Number, String], default: 0 },
  label: { type: String, default: '' }
})
const a = computed(() => Number(props.approved))
const p = computed(() => Number(props.prior))
const c = computed(() => Number(props.current))
const over = computed(() => a.value > 0 && p.value + c.value > a.value)
const pct = computed(() => (a.value > 0 ? ((p.value + c.value) / a.value) * 100 : null))
const w = v => (a.value > 0 ? Math.min(100, (v / a.value) * 100) : 0)
</script>

<template>
  <div class="viz-root use" role="img"
    :aria-label="`${label}: ${formatPhp(p + c)} pesos used of ${formatPhp(a)} (${pct == null ? 'no allotment' : pct.toFixed(0) + '%'}); this report ${formatPhp(c)}`">
    <div class="track" :class="{ over }">
      <template v-if="!over">
        <div class="seg prior" :style="{ width: w(p) + '%' }"></div>
        <div class="seg current" :style="{ width: w(c) + '%' }"></div>
      </template>
    </div>
    <span class="fig">
      <template v-if="a > 0">₱{{ formatPhp(p + c) }} of ₱{{ formatPhp(a) }} · {{ pct.toFixed(0) }}%<strong v-if="over"> · over</strong></template>
      <template v-else>₱{{ formatPhp(p + c) }} · no DOST allotment</template>
    </span>
  </div>
</template>

<style scoped>
.use { display: grid; grid-template-columns: minmax(120px, 1fr) auto; gap: 0.6rem; align-items: center; }
.track { height: 8px; border-radius: 4px; background: var(--meter-track-ok); display: flex; overflow: hidden; gap: 0; }
.track.over { background: var(--status-critical); }
.seg { height: 100%; }
.seg.prior { background: #84b9f3; }
.seg.current { background: var(--series-dost); }
.seg.prior + .seg.current { box-shadow: inset 2px 0 0 var(--surface-1); }
.fig { font-size: 0.8rem; color: var(--text-secondary); white-space: nowrap; font-variant-numeric: tabular-nums; }
.fig strong { color: #b91c1c; }
</style>

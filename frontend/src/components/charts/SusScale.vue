<script setup>
// SUS score on its 0-100 scale: adjective bands (Bangor, Kortum & Miller, 2009), the target,
// each respondent as a dot, and the mean as a labelled marker.
import { computed } from 'vue'
import './viz.css'

const props = defineProps({
  mean: { type: Number, default: null },
  scores: { type: Array, default: () => [] },
  target: { type: Number, default: 70 },
  band: { type: String, default: null }
})

const BANDS = [
  { label: 'Poor', from: 0, to: 50.9, color: '#ececec' },
  { label: 'OK', from: 50.9, to: 71.4, color: '#dcdcdc' },
  { label: 'Good', from: 71.4, to: 85.5, color: '#cce3fd' },
  { label: 'Excellent', from: 85.5, to: 100, color: '#9dc8f7' }
]
const dots = computed(() => props.scores.map((s, i) => ({ s, left: s, row: i % 3 })))
</script>

<template>
  <div class="viz-root sus" :aria-label="mean == null ? 'No SUS responses yet' : `Mean SUS ${mean} (${band}); target ${target}; ${scores.length} responses`" role="img">
    <div class="dots">
      <span v-for="(d, i) in dots" :key="i" class="dot" :style="{ left: `${d.left}%`, top: `${d.row * 9}px` }" :title="`Respondent score ${d.s}`"></span>
    </div>
    <div class="track">
      <div v-for="(b, i) in BANDS" :key="b.label" class="band" :class="{ first: i === 0, last: i === BANDS.length - 1 }"
        :style="{ left: `${b.from}%`, width: `${b.to - b.from}%`, background: b.color }">
        <span>{{ b.label }}</span>
      </div>
      <div class="target" :style="{ left: `${target}%` }"></div>
      <div v-if="mean != null" class="mean" :style="{ left: `${mean}%` }"></div>
    </div>
    <div class="axis">
      <span v-for="t in [0, 25, 50, 75, 100]" :key="t" :style="{ left: `${t}%` }">{{ t }}</span>
      <span class="target-label" :style="{ left: `${target}%` }">Target {{ target }}</span>
    </div>
    <p v-if="mean != null" class="readout">
      Mean <strong>{{ mean }}</strong> · rated <strong>{{ band }}</strong> · {{ scores.length }} response(s)
    </p>
  </div>
</template>

<style scoped>
.sus { padding-top: 0.2rem; }
.dots { position: relative; height: 28px; margin: 0 0 4px; }
.dot { position: absolute; width: 8px; height: 8px; border-radius: 50%; background: var(--series-dost); box-shadow: 0 0 0 2px var(--surface-1); transform: translateX(-50%); }
.track { position: relative; height: 26px; border-radius: 4px; overflow: visible; }
.band { position: absolute; top: 0; bottom: 0; display: flex; align-items: center; padding-left: 6px; font-size: 0.72rem; color: #333; }
.band.first { border-radius: 4px 0 0 4px; }
.band.last { border-radius: 0 4px 4px 0; }
.target { position: absolute; top: -6px; bottom: -6px; width: 2px; background: var(--text-primary); transform: translateX(-1px); }

.mean { position: absolute; top: 100%; width: 0; height: 0; border-left: 7px solid transparent; border-right: 7px solid transparent; border-bottom: 10px solid var(--series-dost); transform: translate(-7px, 3px); }
.axis { position: relative; height: 30px; font-size: 0.7rem; color: var(--text-secondary); margin-top: 14px; font-variant-numeric: tabular-nums; }
.axis span { position: absolute; top: 0; transform: translateX(-50%); }
.axis span:first-child { transform: none; }
.axis span:nth-child(5) { transform: translateX(-100%); }
.axis .target-label { top: 14px; font-weight: 600; color: var(--text-primary); white-space: nowrap; }
.readout { font-size: 0.85rem; margin-top: 0.3rem; }
</style>

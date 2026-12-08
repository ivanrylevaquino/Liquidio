<script setup>
// Lines over time (one shared y axis): 2px lines, >=8px end markers with a surface ring,
// legend, crosshair + tooltip listing every series, and a table view.
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import './viz.css'

const props = defineProps({
  labels: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] }, // [{ key, label, color, values: [number|null] }]
  format: { type: Function, default: v => Number(v).toLocaleString('en-PH', { maximumFractionDigits: 0 }) },
  formatTick: { type: Function, default: null },
  caption: { type: String, default: '' }
})

const wrap = ref(null)
const W = ref(640)
const H = 240
const M = { top: 12, right: 16, bottom: 28, left: 56 }
const showTable = ref(false)
const hover = ref(null)
let observer = null
onMounted(() => {
  observer = new ResizeObserver(e => { const w = e[0]?.contentRect.width; if (w) W.value = Math.max(320, Math.round(w)) })
  if (wrap.value) observer.observe(wrap.value)
})
onBeforeUnmount(() => observer?.disconnect())

const plotW = computed(() => W.value - M.left - M.right)
const plotH = H - M.top - M.bottom
const maxV = computed(() => Math.max(1, ...props.series.flatMap(s => s.values.filter(v => v != null).map(Number))))
const top = computed(() => {
  const raw = maxV.value / 4
  const pow = Math.pow(10, Math.floor(Math.log10(raw)))
  const n = raw / pow
  const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * pow
  return Math.ceil(maxV.value / step) * step
})
const ticks = computed(() => [0, 0.25, 0.5, 0.75, 1].map(f => f * top.value))
const x = i => M.left + (props.labels.length <= 1 ? plotW.value / 2 : (i / (props.labels.length - 1)) * plotW.value)
const y = v => M.top + plotH - (Number(v) / top.value) * plotH
const paths = computed(() => props.series.map(s => {
  let d = ''
  s.values.forEach((v, i) => {
    if (v == null) return
    d += (d ? ' L' : 'M') + `${x(i)},${y(v)}`
  })
  const lastIdx = s.values.map((v, i) => (v == null ? -1 : i)).filter(i => i >= 0).pop()
  return { ...s, d, lastIdx }
}))
const tickFmt = v => (props.formatTick ? props.formatTick(v) : props.format(v))
const labelEvery = computed(() => Math.max(1, Math.ceil(props.labels.length / Math.max(2, Math.floor(plotW.value / 70)))))

function onMove(evt) {
  const rect = evt.currentTarget.getBoundingClientRect()
  const px = evt.clientX - rect.left
  let best = 0
  props.labels.forEach((_, i) => { if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i })
  hover.value = best
}
</script>

<template>
  <div class="viz-root line">
    <div class="head">
      <div class="viz-legend" aria-hidden="true">
        <span v-for="s in series" :key="s.key"><i class="viz-key-line legend-line" :style="{ background: s.color }"></i>{{ s.label }}</span>
      </div>
      <button type="button" class="btn btn-sm" @click="showTable = !showTable">{{ showTable ? 'Show chart' : 'Show table' }}</button>
    </div>
    <div v-if="!labels.length" class="empty">No data yet.</div>
    <table v-else-if="showTable" class="data-table">
      <thead><tr><th></th><th v-for="s in series" :key="s.key" class="num">{{ s.label }}</th></tr></thead>
      <tbody>
        <tr v-for="(l, i) in labels" :key="l">
          <td>{{ l }}</td>
          <td v-for="s in series" :key="s.key" class="num">{{ s.values[i] == null ? '—' : format(s.values[i]) }}</td>
        </tr>
      </tbody>
    </table>
    <div v-show="labels.length && !showTable" ref="wrap" class="plot">
      <svg :width="W" :height="H" role="img" :aria-label="caption || 'Line chart; use Show table for the values'"
        tabindex="0" @mousemove="onMove" @mouseleave="hover = null" @focus="hover = labels.length - 1" @blur="hover = null"
        @keydown.left.prevent="hover = Math.max(0, (hover ?? 0) - 1)" @keydown.right.prevent="hover = Math.min(labels.length - 1, (hover ?? 0) + 1)">
        <line v-for="t in ticks" :key="'g' + t" :x1="M.left" :x2="W - M.right" :y1="y(t)" :y2="y(t)"
          :stroke="t === 0 ? 'var(--baseline)' : 'var(--gridline)'" stroke-width="1" />
        <text v-for="t in ticks" :key="'t' + t" :x="M.left - 6" :y="y(t) + 4" text-anchor="end" class="tick">{{ tickFmt(t) }}</text>
        <text v-for="(l, i) in labels" v-show="i % labelEvery === 0 || i === labels.length - 1" :key="'x' + l"
          :x="x(i)" :y="H - 8" text-anchor="middle" class="tick">{{ l }}</text>
        <line v-if="hover !== null" :x1="x(hover)" :x2="x(hover)" :y1="M.top" :y2="M.top + plotH" stroke="var(--baseline)" stroke-width="1" />
        <g v-for="p in paths" :key="p.key">
          <path :d="p.d" fill="none" :stroke="p.color" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
          <circle v-if="p.lastIdx != null" :cx="x(p.lastIdx)" :cy="y(p.values[p.lastIdx])" r="4" :fill="p.color" stroke="var(--surface-1)" stroke-width="2" />
          <circle v-if="hover !== null && p.values[hover] != null" :cx="x(hover)" :cy="y(p.values[hover])" r="4" :fill="p.color" stroke="var(--surface-1)" stroke-width="2" />
        </g>
      </svg>
      <div v-if="hover !== null" class="viz-tooltip"
        :style="{ left: `${x(hover)}px`, top: '8px', transform: x(hover) > W * 0.6 ? 'translateX(-105%)' : 'translateX(10px)' }">
        <div class="tt-title">{{ labels[hover] }}</div>
        <div v-for="s in series" :key="s.key" class="tt-row">
          <span class="viz-key-line" :style="{ background: s.color }"></span>
          <strong>{{ s.values[hover] == null ? '—' : format(s.values[hover]) }}</strong> {{ s.label }}
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.line { display: flex; flex-direction: column; gap: 0.5rem; }
.head { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.plot { position: relative; width: 100%; }
svg { display: block; max-width: 100%; outline: none; }
.tick { font-size: 10.5px; fill: var(--text-secondary); font-variant-numeric: tabular-nums; }
.legend-line { width: 14px; }
</style>

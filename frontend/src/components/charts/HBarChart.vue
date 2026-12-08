<script setup>
// Horizontal bars: one row per category, 1-2 series per row, optional target line.
// Thin bars (12px), 4px rounded data end, square at the baseline, value at the bar end,
// legend for 2 series, tooltip on hover/focus, and a table view.
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import './viz.css'

const props = defineProps({
  rows: { type: Array, default: () => [] }, // [{ key, label, note?, values: { seriesKey: number|null }, color? }]
  series: { type: Array, default: () => [{ key: 'value', label: 'Value', color: 'var(--series-dost)' }] },
  format: { type: Function, default: v => Number(v).toLocaleString('en-PH', { maximumFractionDigits: 1 }) },
  max: { type: Number, default: null },
  reference: { type: Object, default: null }, // { value, label }
  labelWidth: { type: Number, default: 190 },
  caption: { type: String, default: '' }
})

const wrap = ref(null)
const W = ref(640)
const showTable = ref(false)
const hover = ref(null)
let observer = null
onMounted(() => {
  observer = new ResizeObserver(e => { const w = e[0]?.contentRect.width; if (w) W.value = Math.max(320, Math.round(w)) })
  if (wrap.value) observer.observe(wrap.value)
})
onBeforeUnmount(() => observer?.disconnect())

const BAR = 12
const GAP = 2
const hasNotes = computed(() => props.rows.some(r => r.note))
const ROW_PAD = 14
// Rows with a second line of text (note) need room for two lines of labels
const rowH = computed(() => Math.max(props.series.length * BAR + (props.series.length - 1) * GAP + ROW_PAD, hasNotes.value ? 36 : 0))
const barOffset = computed(() => (rowH.value - (props.series.length * BAR + (props.series.length - 1) * GAP)) / 2)
const x0 = computed(() => props.labelWidth + 8)
const plotW = computed(() => Math.max(80, W.value - x0.value - 96))
const dataMax = computed(() => {
  const vals = props.rows.flatMap(r => props.series.map(s => Number(r.values[s.key] || 0)))
  if (props.reference) vals.push(Number(props.reference.value))
  return Math.max(1, ...vals)
})
// Round tick steps (1, 2, 2.5, 5 x 10^n) so the axis reads 0 / 50 / 100 / 150, not 38 / 113
function niceStep(raw) {
  const pow = Math.pow(10, Math.floor(Math.log10(raw)))
  const n = raw / pow
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * pow
}
const step = computed(() => (props.max ? props.max / 4 : niceStep(dataMax.value / 4)))
const top = computed(() => props.max ?? Math.ceil(dataMax.value / step.value) * step.value)
const xOf = v => x0.value + (Math.max(0, Number(v)) / top.value) * plotW.value
const H = computed(() => props.rows.length * rowH.value + 24 + (props.reference ? 14 : 0))
const yTop = computed(() => (props.reference ? 14 : 0))

function barPath(x, y, w) {
  if (w <= 0) return ''
  const r = Math.min(4, w, BAR / 2)
  return `M${x},${y} L${x + w - r},${y} Q${x + w},${y} ${x + w},${y + r} L${x + w},${y + BAR - r} Q${x + w},${y + BAR} ${x + w - r},${y + BAR} L${x},${y + BAR} Z`
}
const ticks = computed(() => {
  const out = []
  for (let v = 0; v <= top.value + step.value * 0.001; v += step.value) out.push(v)
  return out
})
</script>

<template>
  <div class="viz-root hbar">
    <div class="head">
      <div v-if="series.length > 1" class="viz-legend" aria-hidden="true">
        <span v-for="s in series" :key="s.key"><i class="viz-swatch" :style="{ background: s.color }"></i>{{ s.label }}</span>
      </div>
      <span v-else class="small muted">{{ caption }}</span>
      <button type="button" class="btn btn-sm" @click="showTable = !showTable">{{ showTable ? 'Show chart' : 'Show table' }}</button>
    </div>

    <div v-if="!rows.length" class="empty">No data yet.</div>
    <table v-else-if="showTable" class="data-table">
      <thead><tr><th></th><th v-for="s in series" :key="s.key" class="num">{{ s.label }}</th></tr></thead>
      <tbody>
        <tr v-for="r in rows" :key="r.key">
          <td>{{ r.label }}<div v-if="r.note" class="small muted">{{ r.note }}</div></td>
          <td v-for="s in series" :key="s.key" class="num">{{ r.values[s.key] == null ? '—' : format(r.values[s.key]) }}</td>
        </tr>
      </tbody>
    </table>
    <div v-show="rows.length && !showTable" ref="wrap" class="plot">
      <svg :width="W" :height="H" role="img" :aria-label="caption || 'Bar chart; use Show table for the values'">
        <line v-for="t in ticks" :key="'g' + t" :x1="xOf(t)" :x2="xOf(t)" :y1="yTop" :y2="H - 20"
          :stroke="t === 0 ? 'var(--baseline)' : 'var(--gridline)'" stroke-width="1" />
        <text v-for="t in ticks" :key="'t' + t" :x="xOf(t)" :y="H - 6" text-anchor="middle" class="tick">{{ format(t) }}</text>
        <g v-if="reference">
          <line :x1="xOf(reference.value)" :x2="xOf(reference.value)" :y1="yTop - 2" :y2="H - 20" stroke="var(--text-secondary)" stroke-width="1.5" />
          <text :x="xOf(reference.value)" :y="10" text-anchor="middle" class="ref">{{ reference.label }}</text>
        </g>
        <g v-for="(r, i) in rows" :key="r.key" class="row" tabindex="0"
          :aria-label="`${r.label}: ` + series.map(s => `${s.label} ${r.values[s.key] == null ? 'no value' : format(r.values[s.key])}`).join(', ')"
          @mouseenter="hover = i" @mouseleave="hover = null" @focus="hover = i" @blur="hover = null">
          <rect :x="0" :y="yTop + i * rowH" :width="W" :height="rowH" fill="transparent" />
          <text :x="0" :y="yTop + i * rowH + (r.note ? rowH / 2 - 3 : rowH / 2 + 4)" class="label">{{ r.label }}</text>
          <text v-if="r.note" :x="0" :y="yTop + i * rowH + rowH / 2 + 11" class="note">{{ r.note }}</text>
          <template v-for="(s, j) in series" :key="s.key">
            <path v-if="r.values[s.key] != null"
              :d="barPath(x0, yTop + i * rowH + barOffset + j * (BAR + GAP), xOf(r.values[s.key]) - x0)"
              :fill="r.color && series.length === 1 ? r.color : s.color" :opacity="hover === null || hover === i ? 1 : 0.5" />
            <text v-if="r.values[s.key] != null" :x="xOf(r.values[s.key]) + 6"
              :y="yTop + i * rowH + barOffset + j * (BAR + GAP) + BAR - 2" class="value">{{ format(r.values[s.key]) }}</text>
          </template>
        </g>
      </svg>
      <div v-if="hover !== null" class="viz-tooltip" :style="{ left: `${x0 + 10}px`, top: `${yTop + hover * rowH + rowH}px` }">
        <div class="tt-title">{{ rows[hover].label }}</div>
        <div v-for="s in series" :key="s.key" class="tt-row">
          <span class="viz-key-line" :style="{ background: rows[hover].color && series.length === 1 ? rows[hover].color : s.color }"></span>
          <strong>{{ rows[hover].values[s.key] == null ? '—' : format(rows[hover].values[s.key]) }}</strong> {{ series.length > 1 ? s.label : '' }}
        </div>
        <div v-if="rows[hover].note" class="small" style="color: var(--text-secondary)">{{ rows[hover].note }}</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.hbar { display: flex; flex-direction: column; gap: 0.5rem; }
.head { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.plot { position: relative; width: 100%; }
svg { display: block; max-width: 100%; }
.label { font-size: 12px; fill: var(--text-primary); }
.note { font-size: 10.5px; fill: var(--text-secondary); }
.value { font-size: 11px; fill: var(--text-secondary); font-variant-numeric: tabular-nums; }
.tick { font-size: 10px; fill: var(--text-secondary); font-variant-numeric: tabular-nums; }
.ref { font-size: 10px; fill: var(--text-secondary); font-weight: 600; }
.row { outline: none; }
.row:focus-visible rect { stroke: var(--text-secondary); }
</style>

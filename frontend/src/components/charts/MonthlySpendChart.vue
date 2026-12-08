<script setup>
// Stacked columns: DOST vs CIT-U spending per month (two series, legend + tooltip + table view).
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { formatPhp, formatCompactPhp } from '../../utils/format'
import './viz.css'

const props = defineProps({
  rows: { type: Array, default: () => [] } // [{ month: '2026-03', dost, citu }]
})

// Drawn at the container's real pixel width so marks and labels keep their specified size
const plotEl = ref(null)
const W = ref(640)
const H = 240
const M = { top: 12, right: 8, bottom: 28, left: 52 }
const showTable = ref(false)
const hover = ref(null)
let observer = null
onMounted(() => {
  observer = new ResizeObserver(entries => {
    const w = entries[0]?.contentRect.width
    if (w) W.value = Math.max(320, Math.round(w))
  })
  if (plotEl.value) observer.observe(plotEl.value.parentElement)
})
onBeforeUnmount(() => observer?.disconnect())

const data = computed(() => props.rows.map(r => ({ month: r.month, dost: Number(r.dost), citu: Number(r.citu) })))
const max = computed(() => Math.max(1, ...data.value.map(d => d.dost + d.citu)))

function niceStep(maxValue) {
  const raw = maxValue / 4
  const pow = Math.pow(10, Math.floor(Math.log10(raw)))
  const n = raw / pow
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * pow
}
const ticks = computed(() => {
  const step = niceStep(max.value)
  const out = []
  for (let v = 0; v <= max.value + step * 0.001; v += step) out.push(v)
  if (out[out.length - 1] < max.value) out.push(out[out.length - 1] + step)
  return out
})
const top = computed(() => ticks.value[ticks.value.length - 1])
const plotW = computed(() => W.value - M.left - M.right)
const plotH = H - M.top - M.bottom
const band = computed(() => plotW.value / Math.max(1, data.value.length))
const barW = computed(() => Math.min(24, band.value * 0.6))
const y = v => M.top + plotH - (v / top.value) * plotH

function monthLabel(m) {
  const [yy, mm] = m.split('-').map(Number)
  return new Date(yy, mm - 1, 1).toLocaleDateString('en-PH', { month: 'short', year: '2-digit' })
}

// Column with 4px rounded data-end, square at the baseline; segments separated by a 2px surface gap
function segPath(x, y0, y1, roundTop) {
  const h = y0 - y1
  if (h <= 0) return ''
  const r = roundTop ? Math.min(4, h, barW.value / 2) : 0
  const w = barW.value
  return `M${x},${y0} L${x},${y1 + r} Q${x},${y1} ${x + r},${y1} L${x + w - r},${y1} Q${x + w},${y1} ${x + w},${y1 + r} L${x + w},${y0} Z`
}
const bars = computed(() => data.value.map((d, i) => {
  const x = M.left + band.value * i + (band.value - barW.value) / 2
  const base = y(0)
  const yDost = y(d.dost)
  const hasCitu = d.citu > 0
  const yTotal = y(d.dost + d.citu)
  return {
    ...d,
    i,
    x,
    cx: x + barW.value / 2,
    dostPath: segPath(x, base, yDost, !hasCitu),
    // 2px surface gap between the stacked segments
    cituPath: hasCitu ? segPath(x, d.dost > 0 ? yDost - 2 : base, yTotal, true) : ''
  }
}))
</script>

<template>
  <div class="viz-root chart">
    <div class="chart-head">
      <div class="viz-legend" aria-hidden="true">
        <span><i class="viz-swatch" style="background: var(--series-dost)"></i>DOST Reimbursable</span>
        <span><i class="viz-swatch" style="background: var(--series-citu)"></i>CIT-U Counterpart</span>
      </div>
      <button type="button" class="btn btn-sm" @click="showTable = !showTable">{{ showTable ? 'Show chart' : 'Show table' }}</button>
    </div>

    <div v-if="!data.length" class="empty">No spending recorded yet.</div>

    <table v-else-if="showTable" class="data-table">
      <thead><tr><th>Month</th><th class="num">DOST (PHP)</th><th class="num">CIT-U (PHP)</th><th class="num">Total (PHP)</th></tr></thead>
      <tbody>
        <tr v-for="d in data" :key="d.month">
          <td>{{ monthLabel(d.month) }}</td>
          <td class="num">{{ formatPhp(d.dost) }}</td>
          <td class="num">{{ formatPhp(d.citu) }}</td>
          <td class="num">{{ formatPhp(d.dost + d.citu) }}</td>
        </tr>
      </tbody>
    </table>

    <div v-show="data.length && !showTable" ref="plotEl" class="plot">
      <svg :width="W" :height="H" :viewBox="`0 0 ${W} ${H}`" role="img" aria-label="Monthly spending by funding source; use Show table for the values">
        <g>
          <line v-for="t in ticks" :key="t" :x1="M.left" :x2="W - M.right" :y1="y(t)" :y2="y(t)"
            :stroke="t === 0 ? 'var(--baseline)' : 'var(--gridline)'" stroke-width="1" />
          <text v-for="t in ticks" :key="'l' + t" :x="M.left - 6" :y="y(t) + 4" text-anchor="end" class="tick">{{ formatCompactPhp(t) }}</text>
        </g>
        <g v-for="b in bars" :key="b.month"
          tabindex="0"
          class="col"
          :class="{ dim: hover !== null && hover !== b.i }"
          :aria-label="`${monthLabel(b.month)}: DOST ${formatPhp(b.dost)} pesos, CIT-U ${formatPhp(b.citu)} pesos`"
          @mouseenter="hover = b.i" @mouseleave="hover = null" @focus="hover = b.i" @blur="hover = null">
          <!-- hit target wider than the mark -->
          <rect :x="M.left + band * b.i" :y="M.top" :width="band" :height="plotH" fill="transparent" />
          <path v-if="b.dostPath" :d="b.dostPath" fill="var(--series-dost)" />
          <path v-if="b.cituPath" :d="b.cituPath" fill="var(--series-citu)" />
          <text :x="b.cx" :y="H - 10" text-anchor="middle" class="tick">{{ monthLabel(b.month) }}</text>
        </g>
      </svg>
      <div v-if="hover !== null" class="viz-tooltip"
        :style="{ left: `${(bars[hover].cx / W) * 100}%`, top: '4px', transform: bars[hover].cx > W * 0.7 ? 'translateX(-105%)' : 'translateX(8px)' }">
        <div class="tt-title">{{ monthLabel(bars[hover].month) }}</div>
        <div class="tt-row"><span class="viz-key-line" style="background: var(--series-dost)"></span><strong>₱{{ formatPhp(bars[hover].dost) }}</strong> DOST</div>
        <div class="tt-row"><span class="viz-key-line" style="background: var(--series-citu)"></span><strong>₱{{ formatPhp(bars[hover].citu) }}</strong> CIT-U</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.chart { display: flex; flex-direction: column; gap: 0.5rem; }
.chart-head { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.plot { position: relative; }
svg { display: block; max-width: 100%; }
.tick { font-size: 11px; fill: var(--text-secondary); font-variant-numeric: tabular-nums; }
.col { outline: none; cursor: default; }
.col.dim path { opacity: 0.45; }
.col:focus-visible rect { stroke: var(--text-secondary); stroke-width: 1; }
</style>

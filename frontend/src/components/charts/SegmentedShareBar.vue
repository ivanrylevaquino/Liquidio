<script setup>
// Tall segmented bar: how one whole splits into parts (<= 6), share printed where it fits, legend names the parts.
import { computed } from 'vue'
import { formatPhp } from '../../utils/format'
import './viz.css'

const props = defineProps({
  parts: { type: Array, default: () => [] }, // [{ name, value, color }]
  label: { type: String, default: 'Share' }
})

const total = computed(() => props.parts.reduce((s, p) => s + Number(p.value || 0), 0))
const segs = computed(() => props.parts
  .filter(p => Number(p.value) > 0)
  .map(p => {
    const share = total.value ? (Number(p.value) / total.value) * 100 : 0
    return { ...p, share, showLabel: share >= 12 }
  }))
</script>

<template>
  <div class="viz-root seg">
    <div v-if="!total" class="empty">Nothing to show.</div>
    <template v-else>
      <div class="bar" role="img" :aria-label="`${label}: ` + segs.map(s => `${s.name} ${s.share.toFixed(0)}% (${formatPhp(s.value)} pesos)`).join(', ')">
        <div v-for="s in segs" :key="s.name" class="part" :style="{ flexGrow: s.share, background: s.color }"
          :title="`${s.name}: ₱${formatPhp(s.value)} (${s.share.toFixed(1)}%)`">
          <span v-if="s.showLabel" class="inside" :style="{ color: s.ink || '#ffffff' }">{{ s.share.toFixed(0) }}%</span>
        </div>
      </div>
      <div class="viz-legend">
        <span v-for="s in segs" :key="s.name"><i class="viz-swatch" :style="{ background: s.color }"></i>{{ s.name }} · ₱{{ formatPhp(s.value) }}</span>
      </div>
    </template>
  </div>
</template>

<style scoped>
.seg { display: flex; flex-direction: column; gap: 0.5rem; }
.bar { display: flex; gap: 2px; height: 28px; }
.part { border-radius: 4px; min-width: 2px; display: flex; align-items: center; padding-left: 0.4rem; }
.inside { font-size: 0.75rem; font-weight: 600; }
</style>

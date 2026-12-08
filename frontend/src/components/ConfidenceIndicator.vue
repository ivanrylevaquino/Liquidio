<script setup>
// SDD ConfidenceIndicator: how the OCR value was found (UC-2.2)
import { computed } from 'vue'

const props = defineProps({
  level: { type: String, default: null },
  edited: { type: Boolean, default: false }
})

const info = computed(() => {
  if (props.edited) return { cls: 'badge-info', text: 'Edited' }
  switch (props.level) {
    case 'HIGH': return { cls: 'badge-ok', text: 'High' }
    case 'MEDIUM': return { cls: 'badge-warn', text: 'Medium' }
    case 'LOW': return { cls: 'badge-flag', text: 'Low' }
    case 'NONE': return { cls: 'badge-muted', text: 'Not found' }
    default: return null
  }
})
</script>

<template>
  <span v-if="info" class="badge" :class="info.cls" :title="edited ? 'Changed from the OCR value' : 'OCR confidence'">{{ info.text }}</span>
</template>

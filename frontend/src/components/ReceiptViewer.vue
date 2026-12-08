<script setup>
// Receipt image with zoom / rotate for side-by-side review (UC-2.2, UC-4.3)
import { ref, watch, onBeforeUnmount } from 'vue'
import { apiBlob } from '../services/api'
import DriveLinkBadge from './DriveLinkBadge.vue'

const props = defineProps({
  receiptId: { type: Number, default: null },
  localUrl: { type: String, default: null }, // object URL of a file chosen in the browser
  contentType: { type: String, default: '' },
  driveUrl: { type: String, default: null },
  fileName: { type: String, default: '' },
  height: { type: String, default: '560px' }
})

const src = ref(null)
const isPdf = ref(false)
const error = ref('')
const zoom = ref(1)
const rotation = ref(0)
let ownedUrl = null

function release() {
  if (ownedUrl) {
    URL.revokeObjectURL(ownedUrl)
    ownedUrl = null
  }
}

async function load() {
  release()
  error.value = ''
  zoom.value = 1
  rotation.value = 0
  if (props.localUrl) {
    src.value = props.localUrl
    isPdf.value = props.contentType === 'application/pdf'
    return
  }
  if (!props.receiptId) {
    src.value = null
    return
  }
  try {
    const { blob } = await apiBlob(`/api/receipts/${props.receiptId}/file`)
    ownedUrl = URL.createObjectURL(blob)
    src.value = ownedUrl
    isPdf.value = blob.type === 'application/pdf'
  } catch (e) {
    error.value = e.message
    src.value = null
  }
}

watch(() => [props.receiptId, props.localUrl], load, { immediate: true })
onBeforeUnmount(release)
</script>

<template>
  <div class="viewer">
    <div class="viewer-tools">
      <span class="small muted name">{{ fileName }}</span>
      <div class="toolbar" v-if="src && !isPdf">
        <button type="button" class="btn btn-sm" @click="zoom = Math.max(0.5, zoom - 0.25)" aria-label="Zoom out">−</button>
        <span class="small">{{ Math.round(zoom * 100) }}%</span>
        <button type="button" class="btn btn-sm" @click="zoom = Math.min(4, zoom + 0.25)" aria-label="Zoom in">+</button>
        <button type="button" class="btn btn-sm" @click="rotation = (rotation + 90) % 360">Rotate</button>
        <button type="button" class="btn btn-sm" @click="zoom = 1; rotation = 0">Fit</button>
      </div>
      <DriveLinkBadge :url="driveUrl" />
    </div>
    <div class="viewer-stage" :style="{ height }">
      <div v-if="error" class="empty">{{ error }}</div>
      <div v-else-if="!src" class="empty">No receipt image.</div>
      <object v-else-if="isPdf" :data="src" type="application/pdf" class="pdf">PDF receipt</object>
      <img
        v-else
        :src="src"
        alt="Receipt image"
        :style="{ transform: `rotate(${rotation}deg) scale(${zoom})` }"
      />
    </div>
  </div>
</template>

<style scoped>
.viewer { display: flex; flex-direction: column; gap: 0.5rem; }
.viewer-tools { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 220px; }
.viewer-stage { overflow: auto; background: #f1f5f9; border: 1px solid var(--border); border-radius: 8px; display: flex; align-items: flex-start; justify-content: center; }
.viewer-stage img { max-width: 100%; transform-origin: top center; transition: transform 0.15s; }
.pdf { width: 100%; height: 100%; }
</style>

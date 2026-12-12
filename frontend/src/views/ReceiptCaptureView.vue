<script setup>
// UC-2.1 upload / photograph a receipt and run OCR; UC-2.2 review side by side and confirm.
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiFetch, apiJson, startKpiTimer } from '../services/api'
import { prepareReceiptUpload } from '../utils/image'
import ReceiptViewer from '../components/ReceiptViewer.vue'
import ExpenseEditorForm from '../components/ExpenseEditorForm.vue'
import ExpenseValidationBanner from '../components/ExpenseValidationBanner.vue'

const route = useRoute()
const router = useRouter()

const projects = ref([])
const projectId = ref(null)
const lineItems = ref([])
const capabilities = ref(null)
const startedAt = ref(null)

const localUrl = ref(null)
const localType = ref('')
const fileName = ref('')
const scanning = ref(false)
const scan = ref(null)
const initial = ref({})
const confidence = ref(null)
const error = ref('')
const saved = ref(null)
const dragOver = ref(false)
const cameraInput = ref(null)
const fileInput = ref(null)

const project = computed(() => projects.value.find(p => p.id === projectId.value) || null)

async function loadProject() {
  if (!projectId.value) return
  const data = await apiJson(`/api/projects/${projectId.value}/line-items`)
  lineItems.value = data.items || []
}

onMounted(async () => {
  try {
    projects.value = await apiJson('/api/projects')
    const wanted = Number(route.query.project)
    projectId.value = projects.value.some(p => p.id === wanted) ? wanted : projects.value[0]?.id ?? null
    capabilities.value = await apiJson('/api/system/capabilities')
  } catch (e) {
    error.value = e.message
  }
  startedAt.value = await startKpiTimer('ENCODING_STARTED', projectId.value)
})
watch(projectId, () => loadProject().catch(e => { error.value = e.message }))

function clearLocal() {
  if (localUrl.value) URL.revokeObjectURL(localUrl.value)
  localUrl.value = null
}
onBeforeUnmount(clearLocal)

async function handleFile(picked) {
  if (!picked) return
  const file = await prepareReceiptUpload(picked)
  error.value = ''
  saved.value = null
  scan.value = null
  clearLocal()
  localUrl.value = URL.createObjectURL(file)
  localType.value = file.type
  fileName.value = file.name
  scanning.value = true
  const fd = new FormData()
  fd.append('project_id', String(projectId.value))
  fd.append('file', file)
  try {
    const res = await apiFetch('/api/receipts/scan', { method: 'POST', body: fd })
    const data = await res.json()
    if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Upload failed.')
    scan.value = data
    const f = {}
    const conf = {}
    for (const [k, v] of Object.entries(data.fields)) {
      if (v.value !== null && v.value !== undefined) f[k] = v.value
      conf[k] = v.confidence
    }
    initial.value = f
    confidence.value = data.ocr_available ? conf : null
  } catch (e) {
    error.value = e.message
    clearLocal()
  } finally {
    scanning.value = false
  }
}

function onPick(event) {
  handleFile(event.target.files?.[0])
  event.target.value = ''
}

function onDrop(event) {
  dragOver.value = false
  handleFile(event.dataTransfer.files?.[0])
}

function onSaved(data) {
  saved.value = data
  scan.value = null
  clearLocal()
  loadProject()
}

async function scanAnother() {
  saved.value = null
  startedAt.value = await startKpiTimer('ENCODING_STARTED', projectId.value)
}

function cancel() {
  scan.value = null
  clearLocal()
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>Scan receipt</h2>
        <p class="subtitle">Photograph or upload a receipt. OCR fills in the fields; check them against the image and confirm.</p>
      </div>
      <div class="toolbar">
        <select v-model="projectId" class="select select-inline" :disabled="!!scan || scanning" aria-label="Project">
          <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.project_code }} — {{ p.title }}</option>
        </select>
        <button type="button" class="btn" @click="router.push({ path: '/expenses', query: { project: projectId } })">Back to expenses</button>
      </div>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="capabilities && !capabilities.ocr_available" class="alert alert-info">
      OCR is not installed on this server. The receipt image is still saved with the expense; type the fields from the image.
    </div>

    <template v-if="saved">
      <ExpenseValidationBanner :validation="saved.validation" :expense="saved.expense" :notices="saved.notices" />
      <div class="toolbar">
        <button type="button" class="btn btn-primary" @click="scanAnother">Scan another receipt</button>
        <button type="button" class="btn" @click="router.push({ path: '/expenses', query: { project: projectId } })">Back to expenses</button>
      </div>
    </template>

    <div
      v-else-if="!scan"
      class="dropzone card"
      :class="{ over: dragOver }"
      @dragover.prevent="dragOver = true"
      @dragleave.prevent="dragOver = false"
      @drop.prevent="onDrop"
    >
      <div v-if="scanning" class="processing" role="status">
        <div class="spinner" aria-hidden="true"></div>
        <strong>Reading receipt…</strong>
        <span class="small muted">Preprocessing the image and extracting vendor, TIN, date, payor and total.</span>
      </div>
      <template v-else>
        <p><strong>Drop a receipt photo or PDF here</strong></p>
        <p class="small muted">JPEG, PNG, WEBP or PDF, up to {{ capabilities?.max_upload_mb || 10 }} MB</p>
        <div class="toolbar toolbar-center">
          <button type="button" class="btn btn-primary" :disabled="!projectId || !lineItems.length" @click="cameraInput.click()">Take photo</button>
          <button type="button" class="btn" :disabled="!projectId || !lineItems.length" @click="fileInput.click()">Choose file</button>
        </div>
        <p v-if="projectId && !lineItems.length" class="small muted">This project has no line items yet.</p>
      </template>
      <input ref="cameraInput" type="file" accept="image/*" capture="environment" hidden @change="onPick" />
      <input ref="fileInput" type="file" accept="image/*,application/pdf" hidden @change="onPick" />
    </div>

    <div v-else class="review">
      <div class="card">
        <ReceiptViewer :local-url="localUrl" :content-type="localType" :file-name="fileName" height="640px" />
        <details v-if="scan.raw_text" class="raw">
          <summary class="small">OCR text ({{ scan.ocr_engine }}{{ scan.ocr_elapsed_ms ? `, ${(scan.ocr_elapsed_ms / 1000).toFixed(1)} s` : '' }})</summary>
          <pre>{{ scan.raw_text }}</pre>
        </details>
      </div>
      <div class="card">
        <h3>Confirm receipt details</h3>
        <div v-for="(m, i) in scan.messages" :key="i" class="alert mb-md" :class="scan.low_confidence ? 'alert-warn' : 'alert-info'">{{ m }}</div>
        <ExpenseEditorForm
          :project-id="projectId"
          :project="project"
          :line-items="lineItems"
          :initial="initial"
          :confidence="confidence"
          :receipt-image-id="scan.receipt.id"
          :encoding-started-at="startedAt"
          submit-label="Confirm and save"
          @saved="onSaved"
          @cancel="cancel"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.dropzone { border: 2px dashed #cbd5e1; text-align: center; padding: 2.5rem 1rem; display: flex; flex-direction: column; gap: 0.6rem; align-items: center; }
.dropzone.over { border-color: var(--primary); background: #fdf6f6; }
.processing { display: flex; flex-direction: column; align-items: center; gap: 0.5rem; }
.spinner { width: 36px; height: 36px; border: 4px solid #f1d5d5; border-top-color: var(--primary); border-radius: 50%; animation: spin 0.9s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.review { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 6fr); gap: 1rem; align-items: start; }
.raw { margin-top: 0.6rem; }
.raw pre { white-space: pre-wrap; font-size: 0.75rem; background: #f8fafc; padding: 0.5rem; border-radius: 6px; max-height: 220px; overflow: auto; }
@media (max-width: 900px) {
  .review { grid-template-columns: 1fr; }
  /* keep the form reachable: viewer height is an inline style, so override it */
  .review :deep(.viewer-stage) { height: 45vh !important; max-height: 45vh; }
}
.toolbar-center { justify-content: center; }
.mb-md { margin-bottom: 0.6rem; }
</style>

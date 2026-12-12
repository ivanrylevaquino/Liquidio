<script setup>
// UC-1.2 manual encoding (and editing a returned expense) in a modal
import { ref, watch } from 'vue'
import ExpenseEditorForm from './ExpenseEditorForm.vue'
import { startKpiTimer } from '../services/api'

const props = defineProps({
  show: { type: Boolean, default: false },
  projectId: { type: Number, default: null },
  project: { type: Object, default: null },
  lineItems: { type: Array, default: () => [] },
  expense: { type: Object, default: null } // set when editing
})
const emit = defineEmits(['close', 'saved'])

const startedAt = ref(null)
const initial = ref({})

watch(() => props.show, async open => {
  if (!open) return
  initial.value = props.expense ? { ...props.expense } : {}
  startedAt.value = props.expense ? null : await startKpiTimer('ENCODING_STARTED', props.projectId)
})

function onSaved(data) {
  emit('saved', data)
  emit('close')
}
</script>

<template>
  <div v-if="show" class="modal-backdrop" @click.self="emit('close')">
    <div class="modal" role="dialog" aria-modal="true" :aria-label="expense ? 'Edit expense' : 'Record manual expense'">
      <div class="modal-head">
        <h3>{{ expense ? `Edit expense #${expense.id}` : 'Record manual expense' }}</h3>
        <button type="button" class="icon-btn" @click="emit('close')" aria-label="Close">&times;</button>
      </div>
      <div v-if="expense && expense.review_comment" class="alert alert-warn mb-md">
        <strong>Reviewer comment:</strong> {{ expense.review_comment }}
      </div>
      <ExpenseEditorForm
        v-if="projectId"
        :project-id="projectId"
        :project="project"
        :line-items="lineItems"
        :initial="initial"
        :expense-id="expense ? expense.id : null"
        :encoding-started-at="startedAt"
        :submit-label="expense ? 'Save and resubmit' : 'Save expense'"
        @saved="onSaved"
        @cancel="emit('close')"
      />
    </div>
  </div>
</template>

<style scoped>
.mb-md { margin-bottom: 0.8rem; }
</style>

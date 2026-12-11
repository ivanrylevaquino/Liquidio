<script setup>
import { ref, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiFetch } from '../services/api'
import { useAuthStore } from '../stores/auth'
import BudgetSummaryCard from '../components/BudgetSummaryCard.vue'
import LineItemEditorTable from '../components/LineItemEditorTable.vue'
import WorkflowSteps from '../components/WorkflowSteps.vue'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const projects = ref([])
const selectedProjectId = ref(null)
const selectedProject = ref(null)
const lineItems = ref([])
const sumDost = ref('0.00')
const sumCitu = ref('0.00')
const warnings = ref([])

const isLoading = ref(false)
const errorMessage = ref('')
const successMessage = ref('')

async function fetchProjects() {
  try {
    const res = await apiFetch('/api/projects')
    if (res.ok) {
      projects.value = await res.json()
      // If project_id provided in query or params, select it; otherwise default to first
      const paramId = route.params.id || route.query.project_id
      if (paramId && projects.value.some(p => p.id === Number(paramId))) {
        selectedProjectId.value = Number(paramId)
      } else if (projects.value.length > 0) {
        selectedProjectId.value = projects.value[0].id
      }
    }
  } catch (err) {
    errorMessage.value = 'Failed to load projects list.'
  }
}

async function loadProjectBudget() {
  if (!selectedProjectId.value) return
  isLoading.value = true
  errorMessage.value = ''

  try {
    // 1. Fetch project profile
    const projRes = await apiFetch(`/api/projects/${selectedProjectId.value}`)
    if (projRes.ok) {
      selectedProject.value = await projRes.json()
    } else {
      throw new Error('Project not found.')
    }

    // 2. Fetch line items
    const itemsRes = await apiFetch(`/api/projects/${selectedProjectId.value}/line-items`)
    if (itemsRes.ok) {
      const data = await itemsRes.json()
      lineItems.value = data.items
      sumDost.value = data.sum_dost_allotment
      sumCitu.value = data.sum_citu_allotment
      warnings.value = data.warnings || []
    }
  } catch (err) {
    errorMessage.value = err.message || 'Error loading budget data.'
  } finally {
    isLoading.value = false
  }
}

watch(selectedProjectId, () => {
  if (selectedProjectId.value) {
    loadProjectBudget()
  }
})

async function handleAddItem(payload) {
  errorMessage.value = ''
  successMessage.value = ''
  try {
    const res = await apiFetch(`/api/projects/${selectedProjectId.value}/line-items`, {
      method: 'POST',
      body: JSON.stringify(payload)
    })
    const data = await res.json()
    if (!res.ok) {
      throw new Error(data.detail || 'Failed to save line item.')
    }
    successMessage.value = `Line item '${data.line_item.item_code}' added successfully.`
    await loadProjectBudget()
  } catch (err) {
    errorMessage.value = err.message
  }
}

async function handleUpdateItem({ id, payload }) {
  errorMessage.value = ''
  successMessage.value = ''
  try {
    const res = await apiFetch(`/api/projects/${selectedProjectId.value}/line-items/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload)
    })
    const data = await res.json()
    if (!res.ok) {
      throw new Error(data.detail || 'Failed to update line item.')
    }
    successMessage.value = `Line item '${data.line_item.item_code}' updated successfully.`
    await loadProjectBudget()
  } catch (err) {
    errorMessage.value = err.message
  }
}

onMounted(() => {
  fetchProjects()
})
</script>

<template>
  <div class="page">
    <div class="page-head head-row">
      <div>
        <h2>Budgets</h2>
        <p class="subtitle">Line-item allotments and balances per project.</p>
      </div>

      <!-- Project Selector Dropdown -->
      <div class="project-selector-wrapper">
        <label for="project-select">Project</label>
        <select id="project-select" v-model="selectedProjectId" class="project-select">
          <option v-for="p in projects" :key="p.id" :value="p.id">
            [{{ p.project_code }}] {{ p.title }}
          </option>
        </select>
      </div>
    </div>
    <WorkflowSteps :current="1" />

    <!-- Alert Banners -->
    <div v-if="errorMessage" class="alert alert-error">
      <span>{{ errorMessage }}</span>
    </div>
    <div v-if="successMessage" class="alert alert-ok">
      <span>{{ successMessage }}</span>
    </div>

    <div v-if="selectedProject">
      <!-- Budget Summary KPI Cards -->
      <BudgetSummaryCard
        :project="selectedProject"
        :sum-dost-allotment="sumDost"
        :sum-citu-allotment="sumCitu"
        :warnings="warnings"
      />

      <!-- Line Item Editor Table -->
      <LineItemEditorTable
        :items="lineItems"
        :is-loading="isLoading"
        :can-edit="authStore.hasRole('ADMIN', 'APPROVER')"
        @add-item="handleAddItem"
        @update-item="handleUpdateItem"
      />
    </div>

    <div v-else-if="projects.length === 0" class="empty-prompt">
      <p>No projects found. Please create a project first under <router-link to="/projects">Projects &amp; users</router-link>.</p>
    </div>
  </div>
</template>

<style scoped>
.head-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--s4);
}
.project-selector-wrapper {
  display: flex;
  align-items: center;
  gap: var(--s2);
}
.project-selector-wrapper label {
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--ink-2);
}
.project-select {
  padding: 0.5rem 0.75rem;
  font-size: var(--fs-sm);
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  background-color: var(--paper);
  color: var(--ink);
  max-width: 320px;
}
.empty-prompt {
  padding: var(--s6);
  text-align: center;
  background: var(--paper);
  border: 1px solid var(--rule);
  border-radius: var(--radius-card);
  color: var(--muted);
}
.empty-prompt a {
  color: var(--maroon);
  font-weight: 600;
}
</style>

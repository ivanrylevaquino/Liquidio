<script setup>
import { ref, onMounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore, ROLE_LABELS } from '../stores/auth'
import { apiFetch } from '../services/api'
import { formatDate } from '../utils/format'

const router = useRouter()
const authStore = useAuthStore()

const activeTab = ref('projects') // 'projects' | 'users'
const projects = ref([])
const users = ref([])
const isLoading = ref(false)
const errorMessage = ref('')
const successMessage = ref('')

// Project Form state
const showProjectModal = ref(false)
const projectForm = ref({
  project_code: '',
  title: '',
  funding_agency: 'DOST',
  start_date: '',
  end_date: '',
  total_dost_budget: '0.00',
  total_citu_budget: '0.00'
})

// User Form state
const showUserModal = ref(false)
const userForm = ref({
  username: '',
  full_name: '',
  password: '',
  email: '',
  role: 'ENCODER'
})
const isAdmin = computed(() => authStore.hasRole('ADMIN'))
// Short role names for this screen; the form hint explains what each role does
const ROLE_SHORT = ROLE_LABELS

const activeUserCount = computed(() => users.value.filter(u => u.is_active).length)

async function fetchProjects() {
  try {
    const res = await apiFetch('/api/projects')
    if (res.ok) {
      projects.value = await res.json()
    }
  } catch (err) {
    console.error('Failed to load projects', err)
  }
}

async function fetchUsers() {
  try {
    const res = await apiFetch('/api/users')
    if (res.ok) {
      users.value = await res.json()
    }
  } catch (err) {
    console.error('Failed to load users', err)
  }
}

async function handleCreateProject() {
  errorMessage.value = ''
  successMessage.value = ''
  try {
    const res = await apiFetch('/api/projects', {
      method: 'POST',
      body: JSON.stringify(projectForm.value)
    })
    const data = await res.json()
    if (!res.ok) {
      throw new Error(data.detail || 'Failed to create project')
    }
    successMessage.value = `Project '${data.project_code}' created successfully.`
    showProjectModal.value = false
    projectForm.value = {
      project_code: '',
      title: '',
      funding_agency: 'DOST',
      start_date: '',
      end_date: '',
      total_dost_budget: '0.00',
      total_citu_budget: '0.00'
    }
    await fetchProjects()
    goToBudgetConfig(data.id)
  } catch (err) {
    errorMessage.value = err.message
  }
}

async function handleCreateUser() {
  errorMessage.value = ''
  successMessage.value = ''
  try {
    const res = await apiFetch('/api/users', {
      method: 'POST',
      body: JSON.stringify(userForm.value)
    })
    const data = await res.json()
    if (!res.ok) {
      throw new Error(data.detail || 'Failed to create user')
    }
    successMessage.value = `User '${data.username}' created successfully.`
    showUserModal.value = false
    userForm.value = { username: '', full_name: '', password: '', email: '', role: 'ENCODER' }
    await fetchUsers()
  } catch (err) {
    errorMessage.value = err.message
  }
}

const pendingRole = ref(null) // { user, role, el } awaiting confirmation

function requestRoleChange(user, event) {
  const el = event.target
  if (el.value === user.role) return
  if (pendingRole.value) cancelRoleChange()
  pendingDeactivate.value = null
  errorMessage.value = ''
  successMessage.value = ''
  pendingRole.value = { user, role: el.value, el }
}

function cancelRoleChange() {
  if (pendingRole.value) pendingRole.value.el.value = pendingRole.value.user.role
  pendingRole.value = null
}

async function confirmRoleChange() {
  const { user, role, el } = pendingRole.value
  pendingRole.value = null
  const ok = await handleRoleChange(user, role)
  if (!ok && el) el.value = user.role
}

async function handleRoleChange(user, role) {
  errorMessage.value = ''
  successMessage.value = ''
  try {
    const res = await apiFetch(`/api/users/${user.id}/role`, {
      method: 'PUT',
      body: JSON.stringify({ role })
    })
    const data = await res.json()
    if (!res.ok) {
      throw new Error(data.detail || 'Failed to change role')
    }
    successMessage.value = `${data.username} is now ${ROLE_LABELS[data.role]}.`
    await fetchUsers()
    return true
  } catch (err) {
    errorMessage.value = err.message
    await fetchUsers()
    return false
  }
}

async function handleDeactivateUser(user) {
  if (user.id === authStore.user?.id) {
    errorMessage.value = 'You cannot deactivate your own account.'
    successMessage.value = ''
    return
  }
  if (pendingRole.value) cancelRoleChange()
  errorMessage.value = ''
  successMessage.value = ''
  pendingDeactivate.value = user
}

const pendingDeactivate = ref(null)

async function confirmDeactivate() {
  const user = pendingDeactivate.value
  pendingDeactivate.value = null
  if (!user) return
  errorMessage.value = ''
  successMessage.value = ''
  try {
    const res = await apiFetch(`/api/users/${user.id}/deactivate`, {
      method: 'POST'
    })
    const data = await res.json()
    if (!res.ok) {
      throw new Error(data.detail || 'Failed to deactivate user')
    }
    successMessage.value = `User '${user.username}' has been deactivated.`
    await fetchUsers()
  } catch (err) {
    errorMessage.value = err.message
  }
}

function formatPHP(amount) {
  return new Intl.NumberFormat('en-PH', {
    style: 'currency',
    currency: 'PHP',
    minimumFractionDigits: 2
  }).format(amount)
}

function goToBudgetConfig(projectId) {
  router.push(`/projects/${projectId}/budget`)
}

onMounted(async () => {
  isLoading.value = true
  await Promise.all([fetchProjects(), isAdmin.value ? fetchUsers() : Promise.resolve()])
  isLoading.value = false
})
</script>

<template>
  <div class="page">
    <div class="page-head head-row">
      <div>
        <h2>{{ isAdmin ? 'Projects & users' : 'Projects' }}</h2>
        <p class="subtitle">{{ isAdmin ? 'DOST research projects, their budgets and who can sign in' : 'Research projects you can encode and report on' }}</p>
      </div>

      <div class="tab-controls">
        <button
          class="tab-btn"
          :class="{ active: activeTab === 'projects' }"
          @click="activeTab = 'projects'"
        >
          Projects ({{ projects.length }})
        </button>
        <button
          v-if="isAdmin"
          class="tab-btn"
          :class="{ active: activeTab === 'users' }"
          @click="activeTab = 'users'"
        >
          Users ({{ users.length }})
        </button>
      </div>
    </div>

    <!-- Alert Banners -->
    <div v-if="errorMessage" class="alert alert-error">
      <span>{{ errorMessage }}</span>
    </div>
    <div v-if="successMessage" class="alert alert-ok">
      <span>{{ successMessage }}</span>
    </div>

    <div v-if="pendingRole" class="alert alert-warn" role="alertdialog" aria-label="Confirm role change">
      <span>Change {{ pendingRole.user.username }} from {{ ROLE_SHORT[pendingRole.user.role] }} to {{ ROLE_SHORT[pendingRole.role] }}?</span>
      <span class="confirm-actions">
        <button type="button" class="btn btn-primary" @click="confirmRoleChange">Confirm</button>
        <button type="button" class="btn" @click="cancelRoleChange">Cancel</button>
      </span>
    </div>
    <div v-if="pendingDeactivate" class="alert alert-warn" role="alertdialog" aria-label="Confirm deactivation">
      <span>Deactivate {{ pendingDeactivate.username }}? They won't be able to sign in, and the app can't turn the account back on.</span>
      <span class="confirm-actions">
        <button type="button" class="btn btn-danger" @click="confirmDeactivate">Deactivate</button>
        <button type="button" class="btn" @click="pendingDeactivate = null">Cancel</button>
      </span>
    </div>

    <!-- PROJECTS TAB -->
    <div v-if="activeTab === 'projects'" class="tab-content">
      <div class="section-actions">
        <h3 class="section-title">Projects</h3>
        <button v-if="isAdmin" @click="showProjectModal = !showProjectModal" class="btn btn-primary">
          {{ showProjectModal ? 'Cancel' : 'New project' }}
        </button>
      </div>

      <!-- New Project Form Card -->
      <div v-if="showProjectModal && isAdmin" class="form-card">
        <h3>New project</h3>
        <form @submit.prevent="handleCreateProject" class="grid-form">
          <div class="form-group">
            <label for="pf-code">Project code *</label>
            <input id="pf-code" v-model="projectForm.project_code" placeholder="e.g. DOST-CITU-2026-01" required />
          </div>
          <div class="form-group">
            <label for="pf-agency">Funding agency *</label>
            <input id="pf-agency" v-model="projectForm.funding_agency" placeholder="DOST" required />
          </div>
          <div class="form-group full-width">
            <label for="pf-title">Project title *</label>
            <input id="pf-title" v-model="projectForm.title" placeholder="Full research project title" required />
          </div>
          <div class="form-group">
            <label for="pf-start">Start date *</label>
            <input id="pf-start" type="date" v-model="projectForm.start_date" required />
          </div>
          <div class="form-group">
            <label for="pf-end">End date *</label>
            <input id="pf-end" type="date" v-model="projectForm.end_date" required />
          </div>
          <div class="form-group">
            <label for="pf-dost">Approved DOST budget (PHP) *</label>
            <input id="pf-dost" type="number" step="0.01" min="0" v-model="projectForm.total_dost_budget" required />
          </div>
          <div class="form-group">
            <label for="pf-citu">CIT-U counterpart budget (PHP) *</label>
            <input id="pf-citu" type="number" step="0.01" min="0" v-model="projectForm.total_citu_budget" required />
          </div>
          <div class="full-width form-actions">
            <button type="submit" class="btn btn-primary">Save project</button>
          </div>
        </form>
      </div>

      <!-- Project List Table -->
      <div class="card table-container">
        <table class="data-table" v-if="projects.length > 0">
          <thead>
            <tr>
              <th>Project code</th>
              <th>Title</th>
              <th>Timeline</th>
              <th class="text-right">DOST budget (PHP)</th>
              <th class="text-right">CIT-U budget (PHP)</th>
              <th class="text-center">Action</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in projects" :key="p.id">
              <td><span class="code-badge">{{ p.project_code }}</span></td>
              <td class="font-bold">{{ p.title }}</td>
              <td class="text-sm text-muted">{{ formatDate(p.start_date) }} – {{ formatDate(p.end_date) }}</td>
              <td class="text-right">{{ formatPHP(p.total_dost_budget) }}</td>
              <td class="text-right">{{ formatPHP(p.total_citu_budget) }}</td>
              <td class="text-center">
                <button @click="goToBudgetConfig(p.id)" class="btn-lib" title="Set the approved line-item budget">
                  Set up budget
                </button>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-else class="empty-state">
          <p>No projects registered yet. Click <b>New project</b> to add one.</p>
        </div>
      </div>
    </div>

    <!-- USERS TAB -->
    <div v-if="activeTab === 'users' && isAdmin" class="tab-content">
      <div class="section-actions">
        <h3 class="section-title">Users</h3>
        <button @click="showUserModal = !showUserModal" class="btn btn-primary">
          {{ showUserModal ? 'Cancel' : 'New user' }}
        </button>
      </div>

      <!-- New User Form Card -->
      <div v-if="showUserModal" class="form-card">
        <h3>New user account</h3>
        <p class="form-hint">Staff Encoders record expenses and prepare Form 3-A, Project Heads (Approvers) review expenses and sign off reports, System Administrators manage projects, users, budgets and rules. Minimum password length is 8 characters.</p>
        <form @submit.prevent="handleCreateUser" class="grid-form">
          <div class="form-group">
            <label for="uf-username">Username *</label>
            <input id="uf-username" v-model="userForm.username" placeholder="e.g. jdelacruz" required minlength="3" />
          </div>
          <div class="form-group">
            <label for="uf-fullname">Full name *</label>
            <input id="uf-fullname" v-model="userForm.full_name" placeholder="e.g. Juan Dela Cruz" required />
          </div>
          <div class="form-group">
            <label for="uf-password">Password (min 8 chars) *</label>
            <input id="uf-password" type="password" v-model="userForm.password" required minlength="8" />
          </div>
          <div class="form-group">
            <label for="uf-email">Email (optional)</label>
            <input id="uf-email" type="email" v-model="userForm.email" placeholder="user@cit.edu" />
          </div>
          <div class="form-group">
            <label for="uf-role">Role *</label>
            <select id="uf-role" v-model="userForm.role" required>
              <option v-for="(label, value) in ROLE_SHORT" :key="value" :value="value">{{ label }}</option>
            </select>
          </div>
          <div class="full-width form-actions">
            <button type="submit" class="btn btn-primary">Create user</button>
          </div>
        </form>
      </div>

      <!-- User List Table -->
      <div class="card table-container">
        <table class="data-table" v-if="users.length > 0">
          <thead>
            <tr>
              <th>Username</th>
              <th>Full name</th>
              <th>Email</th>
              <th>Role</th>
              <th>Status</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="u in users" :key="u.id">
              <td class="font-bold">{{ u.username }}</td>
              <td>{{ u.full_name }}</td>
              <td class="text-sm text-muted">{{ u.email || '—' }}</td>
              <td>
                <select
                  class="select select-sm"
                  :value="u.role"
                  :disabled="!u.is_active"
                  @change="requestRoleChange(u, $event)"
                  :aria-label="`Role of ${u.username}`"
                >
                  <option v-for="(label, value) in ROLE_SHORT" :key="value" :value="value">{{ label }}</option>
                </select>
              </td>
              <td>
                <span class="status-badge" :class="u.is_active ? 'badge-active' : 'badge-inactive'">
                  {{ u.is_active ? 'Active' : 'Deactivated' }}
                </span>
              </td>
              <td>
                <button
                  v-if="u.is_active"
                  @click="handleDeactivateUser(u)"
                  class="btn-danger-sm"
                  :disabled="u.id === authStore.user?.id || activeUserCount <= 1"
                  :title="u.id === authStore.user?.id ? 'Cannot deactivate self' : (activeUserCount <= 1 ? 'Cannot deactivate last active user' : 'Deactivate user')"
                >
                  Deactivate
                </button>
                <span v-else class="text-muted text-sm">Inactive</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<style scoped>
.confirm-actions { display: flex; gap: var(--s2); margin-left: var(--s4); }
.alert-warn { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--s2); }
.head-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--s4);
}
.tab-controls {
  display: flex;
  gap: var(--s2);
}
.tab-btn {
  min-height: 40px;
  padding: 0.4rem 0.8rem;
  font-size: var(--fs-sm);
  font-weight: 500;
  border: none;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}
.tab-btn:hover {
  color: var(--maroon);
}
.tab-btn.active {
  color: var(--maroon);
  border-bottom-color: var(--maroon);
  font-weight: 600;
}
.section-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--s4);
}
.section-title {
  font-size: var(--fs-md);
  font-weight: 600;
  color: var(--ink);
}
.btn-lib {
  min-height: 40px;
  background: var(--paper);
  color: var(--maroon);
  border: 1px solid var(--rule-strong);
  padding: 0.35rem 0.65rem;
  border-radius: var(--radius);
  font-size: var(--fs-xs);
  font-weight: 600;
  cursor: pointer;
}
.btn-lib:hover {
  background: var(--maroon);
  color: #fff;
  border-color: var(--maroon);
}
.form-card {
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  padding: var(--s5);
  margin-bottom: var(--s5);
}
.form-card h3 {
  color: var(--ink);
  margin-bottom: var(--s2);
}
.form-hint {
  font-size: var(--fs-sm);
  color: var(--muted);
  margin-bottom: var(--s4);
}
.grid-form {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: var(--s4);
}
.full-width {
  grid-column: 1 / -1;
}
.form-group input {
  padding: 0.5rem 0.75rem;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  font-size: var(--fs-sm);
}
.form-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: var(--s2);
}
.table-container {
  overflow-x: auto;
}
.code-badge {
  background: var(--paper-warm);
  color: var(--ink-2);
  font-family: monospace;
  font-weight: 600;
  padding: 0.2rem 0.4rem;
  border-radius: var(--radius);
}
.status-badge {
  font-size: var(--fs-xs);
  font-weight: 600;
  padding: 0.15rem 0.5rem;
  border-radius: var(--radius);
}
.badge-active {
  background: var(--ok-tint);
  color: var(--ok);
}
.badge-inactive {
  background: var(--bad-tint);
  color: var(--bad);
}
.btn-danger-sm {
  min-height: 40px;
  background: var(--paper);
  color: var(--bad);
  border: 1px solid var(--rule-strong);
  padding: 0.25rem 0.75rem;
  border-radius: var(--radius);
  font-size: var(--fs-xs);
  font-weight: 600;
  cursor: pointer;
}
.btn-danger-sm:hover:not(:disabled) {
  background: var(--bad-tint);
  border-color: var(--bad);
}
.select-sm { width: auto; min-height: 40px; padding: 0.35rem 0.6rem; font-size: var(--fs-sm); }
.btn-danger-sm:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.font-bold {
  font-weight: 600;
}
.text-right {
  text-align: right;
}
.text-center {
  text-align: center;
}
.text-sm {
  font-size: 0.8rem;
}
.text-muted {
  color: var(--muted);
}
.empty-state {
  padding: var(--s6);
  text-align: center;
  color: var(--muted);
}
</style>

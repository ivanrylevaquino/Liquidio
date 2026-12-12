<script setup>
import { ref } from 'vue'

const props = defineProps({
  items: {
    type: Array,
    default: () => []
  },
  isLoading: {
    type: Boolean,
    default: false
  },
  canEdit: {
    type: Boolean,
    default: true
  }
})

const emit = defineEmits(['add-item', 'update-item'])

const showNewRow = ref(false)
const editingId = ref(null)

const newForm = ref({
  item_code: '',
  category_name: '',
  dost_allotment: '0.00',
  citu_allotment: '0.00'
})

const editForm = ref({
  item_code: '',
  category_name: '',
  dost_allotment: '0.00',
  citu_allotment: '0.00'
})

function startEdit(item) {
  editingId.value = item.id
  editForm.value = {
    item_code: item.item_code,
    category_name: item.category_name,
    dost_allotment: item.dost_allotment,
    citu_allotment: item.citu_allotment
  }
}

function cancelEdit() {
  editingId.value = null
}

function handleSaveEdit(itemId) {
  emit('update-item', {
    id: itemId,
    payload: {
      item_code: editForm.value.item_code,
      category_name: editForm.value.category_name,
      dost_allotment: editForm.value.dost_allotment,
      citu_allotment: editForm.value.citu_allotment
    }
  })
  editingId.value = null
}

function handleAddNew() {
  emit('add-item', { ...newForm.value })
  newForm.value = {
    item_code: '',
    category_name: '',
    dost_allotment: '0.00',
    citu_allotment: '0.00'
  }
  showNewRow.value = false
}

function formatPHP(amount) {
  const num = Number(amount) || 0
  return new Intl.NumberFormat('en-PH', {
    style: 'currency',
    currency: 'PHP',
    minimumFractionDigits: 2
  }).format(num)
}
</script>

<template>
  <div class="table-card">
    <div class="table-header">
      <h3>Line items</h3>
      <button v-if="canEdit" @click="showNewRow = !showNewRow" class="btn-primary-sm" :disabled="isLoading">
        {{ showNewRow ? 'Cancel' : 'Add line item' }}
      </button>
    </div>

    <!-- Inline Add Form -->
    <div v-if="showNewRow && canEdit" class="new-row-container">
      <h4>New line item</h4>
      <form @submit.prevent="handleAddNew" class="new-row-grid">
        <div class="input-col">
          <label for="li-new-code">Code (e.g. PS, MOOE, CO)</label>
          <input id="li-new-code" v-model="newForm.item_code" placeholder="Code" required />
        </div>
        <div class="input-col col-span-2">
          <label for="li-new-name">Category name</label>
          <input id="li-new-name" v-model="newForm.category_name" placeholder="Descriptive name" required />
        </div>
        <div class="input-col">
          <label for="li-new-dost">DOST allotment (PHP)</label>
          <input id="li-new-dost" type="number" step="0.01" min="0" v-model="newForm.dost_allotment" required />
        </div>
        <div class="input-col">
          <label for="li-new-citu">CIT-U allotment (PHP)</label>
          <input id="li-new-citu" type="number" step="0.01" min="0" v-model="newForm.citu_allotment" required />
        </div>
        <div class="action-col">
          <button type="submit" class="btn-save">Save line item</button>
        </div>
      </form>
    </div>

    <div class="table-responsive">
      <table class="budget-table">
        <thead>
          <tr>
            <th>Item code</th>
            <th>Category name</th>
            <th class="text-right">Approved DOST</th>
            <th class="text-right">Remaining DOST</th>
            <th class="text-right">Approved CIT-U</th>
            <th class="text-right">Remaining CIT-U</th>
            <th class="text-center">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in items" :key="item.id" :class="{ 'row-editing': editingId === item.id }">
            <!-- DISPLAY MODE -->
            <template v-if="editingId !== item.id">
              <td><span class="code-tag">{{ item.item_code }}</span></td>
              <td class="font-semibold">{{ item.category_name }}</td>
              <td class="text-right">{{ formatPHP(item.dost_allotment) }}</td>
              <td class="text-right text-dost-rem">{{ formatPHP(item.remaining_dost) }}</td>
              <td class="text-right">{{ formatPHP(item.citu_allotment) }}</td>
              <td class="text-right text-citu-rem">{{ formatPHP(item.remaining_citu) }}</td>
              <td class="text-center">
                <button v-if="canEdit" @click="startEdit(item)" class="btn-edit">Edit</button>
                <span v-else class="text-muted">View only</span>
              </td>
            </template>

            <!-- EDIT MODE -->
            <template v-else>
              <td>
                <input v-model="editForm.item_code" aria-label="Item code" class="edit-input-sm" required />
              </td>
              <td>
                <input v-model="editForm.category_name" aria-label="Category name" class="edit-input" required />
              </td>
              <td class="text-right">
                <input type="number" step="0.01" min="0" v-model="editForm.dost_allotment" aria-label="Approved DOST allotment" class="edit-input-num" required />
              </td>
              <td class="text-right text-muted">{{ formatPHP(item.remaining_dost) }}</td>
              <td class="text-right">
                <input type="number" step="0.01" min="0" v-model="editForm.citu_allotment" aria-label="Approved CIT-U allotment" class="edit-input-num" required />
              </td>
              <td class="text-right text-muted">{{ formatPHP(item.remaining_citu) }}</td>
              <td class="text-center actions-cell">
                <button @click="handleSaveEdit(item.id)" class="btn-save-sm">Save</button>
                <button @click="cancelEdit" class="btn-cancel-sm">Cancel</button>
              </td>
            </template>
          </tr>
          <tr v-if="items.length === 0">
            <td colspan="7" class="empty-cell">
              No line items configured for this project yet. Click <b>Add line item</b> to set up allotments.
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.table-card {
  background: var(--paper);
  border: 1px solid var(--rule);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-card);
  overflow: hidden;
}
.table-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1.25rem;
  border-bottom: 1px solid var(--rule);
}
.table-header h3 {
  font-size: 1.15rem;
  color: var(--ink);
  margin: 0;
}
.btn-primary-sm {
  min-height: 40px;
  background: var(--maroon);
  color: var(--paper);
  border: none;
  padding: 0.45rem 0.85rem;
  font-size: 0.85rem;
  font-weight: 600;
  border-radius: var(--radius);
  cursor: pointer;
}
.btn-primary-sm:hover {
  background: var(--maroon-hover);
}
.new-row-container {
  background: var(--paper-warm);
  border-bottom: 1px solid var(--rule);
  padding: 1rem 1.25rem;
}
.new-row-container h4 {
  font-size: 0.9rem;
  color: var(--maroon);
  margin-bottom: 0.75rem;
}
.new-row-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 0.75rem;
  align-items: flex-end;
}
.col-span-2 {
  grid-column: span 2;
}
.input-col {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
.input-col label {
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--ink-2);
}
.input-col input {
  padding: 0.45rem 0.65rem;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  font-size: 0.85rem;
}
.btn-save {
  min-height: 40px;
  background: var(--ok);
  color: var(--paper);
  border: none;
  padding: 0.5rem 1rem;
  font-weight: 600;
  border-radius: var(--radius);
  cursor: pointer;
  font-size: 0.85rem;
}
.btn-save:hover {
  background: var(--ok);
}
.table-responsive {
  overflow-x: auto;
}
.budget-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-size: 0.875rem;
}
.budget-table th, .budget-table td {
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--rule);
}
.budget-table th {
  background: var(--paper-warm);
  color: var(--ink-2);
  font-weight: 600;
}
.code-tag {
  background: #E8EDF3;
  color: #2F5D8A;
  font-family: monospace;
  font-weight: 700;
  padding: 0.2rem 0.4rem;
  border-radius: var(--radius);
  font-size: 0.8rem;
}
.font-semibold {
  font-weight: 600;
  color: var(--ink);
}
.text-right {
  text-align: right;
}
.text-center {
  text-align: center;
}
.text-muted {
  color: var(--muted);
}
.text-dost-rem,
.text-citu-rem {
  color: var(--ink);
  font-weight: 600;
}
.btn-edit {
  min-height: 40px;
  background: var(--rule);
  border: 1px solid var(--rule-strong);
  padding: 0.25rem 0.6rem;
  border-radius: var(--radius);
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--ink-2);
  cursor: pointer;
}
.btn-edit:hover {
  background: var(--rule);
}
.row-editing {
  background-color: var(--warn-tint);
}
.edit-input-sm {
  width: 60px;
  padding: 0.25rem;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  font-size: 0.8rem;
}
.edit-input {
  width: 100%;
  padding: 0.25rem;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  font-size: 0.85rem;
}
.edit-input-num {
  width: 100px;
  padding: 0.25rem;
  text-align: right;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  font-size: 0.85rem;
}
.actions-cell {
  display: flex;
  gap: 0.35rem;
  justify-content: center;
}
.btn-save-sm {
  min-height: 40px;
  background: var(--ok);
  color: white;
  border: none;
  padding: 0.25rem 0.5rem;
  border-radius: var(--radius);
  font-size: 0.75rem;
  cursor: pointer;
}
.btn-cancel-sm {
  min-height: 40px;
  background: var(--muted);
  color: white;
  border: none;
  padding: 0.25rem 0.5rem;
  border-radius: var(--radius);
  font-size: 0.75rem;
  cursor: pointer;
}
.empty-cell {
  text-align: center;
  padding: 2.5rem;
  color: var(--muted);
}
</style>

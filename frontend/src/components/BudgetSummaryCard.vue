<script setup>
import { computed } from 'vue'

const props = defineProps({
  project: {
    type: Object,
    required: true
  },
  sumDostAllotment: {
    type: [Number, String],
    default: 0
  },
  sumCituAllotment: {
    type: [Number, String],
    default: 0
  },
  warnings: {
    type: Array,
    default: () => []
  }
})

function formatPHP(amount) {
  const num = Number(amount) || 0
  return new Intl.NumberFormat('en-PH', {
    style: 'currency',
    currency: 'PHP',
    minimumFractionDigits: 2
  }).format(num)
}

const isDostOverrun = computed(() => {
  return Number(props.sumDostAllotment) > Number(props.project.total_dost_budget)
})

const isCituOverrun = computed(() => {
  return Number(props.sumCituAllotment) > Number(props.project.total_citu_budget)
})

const totalAllocated = computed(() => {
  return Number(props.sumDostAllotment) + Number(props.sumCituAllotment)
})

const totalProjectBudget = computed(() => {
  return Number(props.project.total_dost_budget) + Number(props.project.total_citu_budget)
})
</script>

<template>
  <div class="summary-card-wrapper">
    <div class="kpi-grid">
      <!-- DOST Card -->
      <div class="kpi-card" :class="{ 'card-overrun': isDostOverrun }">
        <div class="kpi-header">
          <span class="agency-tag tag-dost">DOST grant</span>
          <span v-if="isDostOverrun" class="badge-warn">Overrun</span>
        </div>
        <div class="kpi-value">{{ formatPHP(sumDostAllotment) }}</div>
        <div class="kpi-subtext">
          Ceiling: <b>{{ formatPHP(project.total_dost_budget) }}</b>
        </div>
      </div>

      <!-- CIT-U Card -->
      <div class="kpi-card" :class="{ 'card-overrun': isCituOverrun }">
        <div class="kpi-header">
          <span class="agency-tag tag-citu">CIT-U Counterpart</span>
          <span v-if="isCituOverrun" class="badge-warn">Overrun</span>
        </div>
        <div class="kpi-value">{{ formatPHP(sumCituAllotment) }}</div>
        <div class="kpi-subtext">
          Ceiling: <b>{{ formatPHP(project.total_citu_budget) }}</b>
        </div>
      </div>

      <!-- Overall Card -->
      <div class="kpi-card">
        <div class="kpi-header">
          <span class="agency-tag tag-total">Total funding</span>
        </div>
        <div class="kpi-value">{{ formatPHP(totalAllocated) }}</div>
        <div class="kpi-subtext">
          Total project ceiling: <b>{{ formatPHP(totalProjectBudget) }}</b>
        </div>
      </div>
    </div>

    <!-- Warning Banner for Adviser Confirmation -->
    <div v-if="warnings && warnings.length > 0" class="budget-warning-banner">
      <div class="warn-title">Budget ceiling advisory</div>
      <ul>
        <li v-for="(warn, idx) in warnings" :key="idx">{{ warn }}</li>
      </ul>
      <div class="warn-note">
        Note: The system permits saving line-item allocations exceeding project totals per current policy; pending adviser confirmation.
      </div>
    </div>
  </div>
</template>

<style scoped>
.summary-card-wrapper {
  margin-bottom: var(--s5);
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: var(--s4);
}
.kpi-card {
  background: var(--paper);
  border: 1px solid var(--rule);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-card);
  padding: var(--s4);
  display: flex;
  flex-direction: column;
  gap: var(--s2);
}
.kpi-card.card-overrun {
  border-color: var(--gold);
}
.kpi-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.agency-tag {
  font-size: var(--fs-xs);
  font-weight: 600;
  padding: 0.2rem 0.5rem;
  border-radius: var(--radius);
}
.tag-dost {
  background: var(--slate-tint);
  color: var(--slate);
}
.tag-citu {
  background: var(--maroon-tint);
  color: var(--maroon);
}
.tag-total {
  background: var(--paper-warm);
  color: var(--ink-2);
}
.badge-warn {
  background: var(--warn-tint);
  color: var(--warn);
  font-size: var(--fs-xs);
  font-weight: 600;
  padding: 0.1rem 0.4rem;
  border-radius: var(--radius);
}
.kpi-value {
  font-size: 1.5rem;
  font-weight: 600;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.kpi-subtext {
  font-size: var(--fs-sm);
  color: var(--muted);
}
.budget-warning-banner {
  margin-top: var(--s4);
  background: var(--warn-tint);
  border: 1px solid var(--warn);
  color: var(--warn);
  padding: var(--s4);
  border-radius: var(--radius);
  font-size: var(--fs-sm);
}
.warn-title {
  font-weight: 600;
  margin-bottom: 0.4rem;
}
.budget-warning-banner ul {
  padding-left: 1.25rem;
  margin-bottom: 0.4rem;
}
.warn-note {
  font-size: var(--fs-xs);
}
</style>

<script setup>
// Shows where the current page sits in the set up, record, review, liquidate flow.
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  current: { type: Number, required: true }
})

const router = useRouter()
const authStore = useAuthStore()

const STEPS = [
  { n: 1, label: 'Set up', to: '/projects' },
  { n: 2, label: 'Record', to: '/expenses' },
  { n: 3, label: 'Review', to: '/approvals' },
  { n: 4, label: 'Liquidate', to: '/reports' }
]

const steps = computed(() => STEPS.map(s => {
  const roles = router.resolve(s.to).meta.roles
  return { ...s, linked: !roles || authStore.hasRole(...roles), state: s.n === props.current ? 'current' : s.n < props.current ? 'done' : 'next' }
}))
</script>

<template>
  <nav aria-label="Workflow" class="wf-steps">
    <template v-for="(s, i) in steps" :key="s.n">
      <AppIcon v-if="i" class="wf-sep" name="chevron-right" :size="14" />
      <component
        :is="s.linked ? 'router-link' : 'span'"
        :to="s.linked ? s.to : undefined"
        class="wf-step"
        :class="s.state"
        :aria-current="s.state === 'current' ? 'step' : undefined"
      >
        <AppIcon v-if="s.state === 'done'" name="check" :size="14" />
        <span v-else class="wf-n">{{ s.n }}</span>
        {{ s.label }}
      </component>
    </template>
  </nav>
</template>

<style scoped>
.wf-steps { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2); font-size: var(--fs-sm); }
.wf-step {
  display: inline-flex; align-items: center; gap: 6px; padding: 5px 14px; border-radius: 999px;
  border: 1px solid var(--rule-strong); background: var(--paper); color: var(--ink-2); text-decoration: none;
}
a.wf-step:hover { background: var(--maroon-tint); }
.wf-n { font-variant-numeric: tabular-nums; color: var(--muted); }
.wf-step.done { background: var(--ok-tint); border-color: var(--ok-tint); color: var(--ok); }
a.wf-step.done:hover { background: var(--ok-tint); filter: brightness(0.96); }
.wf-step.current { background: var(--maroon); border-color: var(--maroon); color: #fff; font-weight: 600; }
.wf-step.current .wf-n { color: #fff; }
.wf-sep { color: var(--rule-strong); }
</style>

<script setup>
// Shows where the current page sits in the set up, record, review, liquidate flow.
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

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
      <span v-if="i" class="wf-sep" aria-hidden="true">&rarr;</span>
      <component
        :is="s.linked ? 'router-link' : 'span'"
        :to="s.linked ? s.to : undefined"
        class="wf-step"
        :class="s.state"
        :aria-current="s.state === 'current' ? 'step' : undefined"
      >{{ s.n }} {{ s.label }}</component>
    </template>
  </nav>
</template>

<style scoped>
.wf-steps { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s1) var(--s2); font-size: var(--fs-sm); }
.wf-step { padding: var(--s1) var(--s3); border-radius: 4px; color: var(--ink); text-decoration: none; }
a.wf-step:hover { background: var(--rule); }
.wf-step.done { color: var(--muted); }
.wf-step.current { color: var(--maroon); background: var(--maroon-tint); font-weight: 600; }
.wf-sep { color: var(--muted); }
</style>

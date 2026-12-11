<script setup>
import { computed } from 'vue'
import { useAuthStore, ROLE_LABELS } from '../stores/auth'

defineProps({
  open: { type: Boolean, default: false },
  isMobile: { type: Boolean, default: false }
})
defineEmits(['close', 'logout'])

const authStore = useAuthStore()
const currentUser = computed(() => authStore.user)
const canReview = computed(() => authStore.hasRole('APPROVER', 'ADMIN'))
</script>

<template>
  <div v-if="isMobile && open" class="sidebar-backdrop" @click="$emit('close')"></div>
  <aside
    id="sidebar"
    class="sidebar"
    :class="{ open, collapsed: !isMobile && !open, mobile: isMobile }"
  >
    <div class="sidebar-brand">
      <router-link to="/" class="brand-link">Liquidio</router-link>
      <span class="brand-sub">DOST &middot; CIT-U</span>
    </div>

    <nav aria-label="Main" class="sidebar-nav">
      <div class="nav-group">
        <router-link to="/home" class="nav-item">Home</router-link>
      </div>
      <div class="nav-group">
        <h3 class="nav-heading">1 Set up</h3>
        <router-link to="/projects" class="nav-item">{{ authStore.hasRole('ADMIN') ? 'Projects & users' : 'Projects' }}</router-link>
        <router-link to="/budgets" class="nav-item">Budgets</router-link>
        <router-link to="/rules" class="nav-item">Rules</router-link>
      </div>
      <div class="nav-group">
        <h3 class="nav-heading">2 Record</h3>
        <router-link to="/expenses" class="nav-item">Expenses</router-link>
      </div>
      <div v-if="canReview" class="nav-group">
        <h3 class="nav-heading">3 Review</h3>
        <router-link to="/approvals" class="nav-item">Review queue</router-link>
      </div>
      <div class="nav-group">
        <h3 class="nav-heading">4 Liquidate</h3>
        <router-link to="/reports" class="nav-item">Reports</router-link>
      </div>
      <div class="nav-group">
        <h3 class="nav-heading">Keep watch</h3>
        <router-link to="/dashboard" class="nav-item">Dashboard</router-link>
        <template v-if="canReview">
          <router-link to="/activity-log" class="nav-item">Activity log</router-link>
          <router-link to="/evaluation" class="nav-item">Evaluation</router-link>
        </template>
      </div>
    </nav>

    <div class="sidebar-footer" v-if="currentUser">
      <div class="user-name">{{ currentUser.full_name }}</div>
      <div class="user-role">{{ ROLE_LABELS[currentUser.role] }}</div>
      <button type="button" class="signout" @click="$emit('logout')">Sign out</button>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  background: var(--paper-warm);
  border-right: 1px solid var(--rule);
  width: var(--sidebar-w);
  flex-shrink: 0;
  position: sticky;
  top: 0;
  height: 100vh;
  overflow-y: auto;
}
.sidebar.collapsed {
  width: 0;
  visibility: hidden;
  overflow: hidden;
  border-right: none;
}
.sidebar.mobile {
  position: fixed;
  top: 0;
  left: 0;
  width: 280px;
  max-width: 85vw;
  transform: translateX(-100%);
  visibility: hidden;
  transition: transform 150ms, visibility 0s linear 150ms;
  z-index: 35;
}
.sidebar.mobile.open { transform: translateX(0); visibility: visible; transition: transform 150ms; }
.sidebar-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(28, 25, 23, 0.35);
  z-index: 34;
}
.sidebar-brand { padding: var(--s5) var(--s4) var(--s3); display: flex; flex-direction: column; }
.brand-link { color: var(--ink); text-decoration: none; font-size: var(--fs-lg); font-weight: 600; line-height: 1.2; }
.brand-sub { color: var(--muted); font-size: var(--fs-xs); }
.sidebar-nav { flex: 1; padding: var(--s2) 0; }
.nav-group { padding: var(--s2) 0; }
.nav-heading { margin: 0; padding: var(--s1) var(--s4); font-size: var(--fs-xs); font-weight: 500; color: var(--muted); }
.nav-item {
  display: block;
  padding: var(--s2) var(--s4);
  color: var(--ink-2);
  text-decoration: none;
  font-size: var(--fs-sm);
}
.nav-item:hover { background: var(--rule); color: var(--ink); }
.nav-item.router-link-active {
  color: var(--maroon);
  font-weight: 600;
  background: var(--maroon-tint);
  box-shadow: inset 2px 0 0 var(--maroon);
}
.sidebar-footer { padding: var(--s4); border-top: 1px solid var(--rule); }
.user-name { font-size: var(--fs-sm); font-weight: 600; color: var(--ink); word-break: break-word; }
.user-role { font-size: var(--fs-xs); color: var(--muted); }
.signout {
  margin-top: var(--s2);
  padding: 0;
  background: none;
  border: none;
  color: var(--maroon);
  font: inherit;
  font-size: var(--fs-sm);
  text-decoration: underline;
  cursor: pointer;
}
</style>

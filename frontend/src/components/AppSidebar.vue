<script setup>
import { computed } from 'vue'
import { useAuthStore, ROLE_LABELS } from '../stores/auth'
import AppIcon from './AppIcon.vue'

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
        <router-link to="/home" class="nav-item"><AppIcon name="home" />Home</router-link>
      </div>
      <div class="nav-group">
        <h3 class="nav-heading">Set up</h3>
        <router-link to="/projects" class="nav-item"><AppIcon name="folder" />{{ authStore.hasRole('ADMIN') ? 'Projects & users' : 'Projects' }}</router-link>
        <router-link to="/budgets" class="nav-item"><AppIcon name="wallet" />Budgets</router-link>
        <router-link to="/rules" class="nav-item"><AppIcon name="list-check" />Rules</router-link>
      </div>
      <div class="nav-group">
        <h3 class="nav-heading">Record</h3>
        <router-link to="/expenses" class="nav-item"><AppIcon name="receipt" />Expenses</router-link>
      </div>
      <div v-if="canReview" class="nav-group">
        <h3 class="nav-heading">Review</h3>
        <router-link to="/approvals" class="nav-item"><AppIcon name="clipboard-check" />Review queue</router-link>
      </div>
      <div class="nav-group">
        <h3 class="nav-heading">Liquidate</h3>
        <router-link to="/reports" class="nav-item"><AppIcon name="file-text" />Reports</router-link>
      </div>
      <div class="nav-group">
        <h3 class="nav-heading">Keep watch</h3>
        <router-link to="/dashboard" class="nav-item"><AppIcon name="chart-pie" />Dashboard</router-link>
        <template v-if="canReview">
          <router-link to="/activity-log" class="nav-item"><AppIcon name="history" />Activity log</router-link>
          <router-link to="/evaluation" class="nav-item"><AppIcon name="target" />Evaluation</router-link>
        </template>
      </div>
    </nav>

    <div class="sidebar-footer" v-if="currentUser">
      <div class="user-name">{{ currentUser.full_name }}</div>
      <div class="user-role">{{ ROLE_LABELS[currentUser.role] }}</div>
      <button type="button" class="signout" @click="$emit('logout')"><AppIcon name="logout" :size="16" />Sign out</button>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  background: #6E0F14;
  color: #F6E7E3;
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
.brand-link { color: #fff; text-decoration: none; font-size: 18px; font-weight: 600; line-height: 1.2; }
.brand-sub { color: #D9B8B3; font-size: var(--fs-xs); }
.sidebar-nav { flex: 1; padding: var(--s2) 0; }
.nav-group { padding: var(--s2) 0; }
.nav-heading { margin: 0; padding: var(--s1) var(--s4); font-size: var(--fs-xs); font-weight: 500; color: #D9B8B3; }
.nav-item {
  display: flex;
  align-items: center;
  gap: var(--s3);
  padding: 9px var(--s4);
  color: #F6E7E3;
  text-decoration: none;
  font-size: var(--fs-sm);
}
.nav-item:hover { background: #82222A; color: #fff; }
.nav-item.router-link-active {
  color: #fff;
  font-weight: 600;
  background: #8C2A2F;
  box-shadow: inset 3px 0 0 #D4A017;
}
.sidebar :focus-visible { box-shadow: none; outline: 2px solid #D4A017; outline-offset: -2px; }
.sidebar-footer { padding: var(--s4); background: #5A0B10; }
.user-name { font-size: var(--fs-sm); font-weight: 600; color: #fff; word-break: break-word; }
.user-role { font-size: var(--fs-xs); color: #D9B8B3; }
.signout {
  margin-top: var(--s2);
  padding: 0;
  display: inline-flex;
  align-items: center;
  gap: var(--s2);
  background: none;
  border: none;
  color: #F6E7E3;
  font: inherit;
  font-size: var(--fs-sm);
  cursor: pointer;
}
.signout:hover { color: #fff; text-decoration: underline; }
</style>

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

// Links grouped by project objective; each link lists the roles that can use it (empty = everyone)
const GROUPS = [
  { title: 'Budget & recording', tag: 'GO1', links: [
    { to: '/projects', icon: 'folder', label: 'Projects & users', roles: ['ADMIN'] },
    { to: '/budgets', icon: 'wallet', label: 'Budgets' },
    { to: '/expenses', icon: 'receipt', label: 'Expenses' }
  ] },
  { title: 'Receipt capture', tag: 'GO2', links: [
    { to: '/expenses/scan', icon: 'scan', label: 'Scan receipt', roles: ['ENCODER'] }
  ] },
  { title: 'Classification', tag: 'GO3', links: [
    { to: '/rules', icon: 'list-check', label: 'Charging rules' },
    { to: '/dashboard', icon: 'chart-pie', label: 'Budget vs actual' }
  ] },
  { title: 'Liquidation & governance', tag: 'GO4', links: [
    { to: '/approvals', icon: 'clipboard-check', label: 'Review queue', roles: ['APPROVER'] },
    { to: '/reports', icon: 'file-text', label: 'Form 3-A reports' },
    { to: '/activity-log', icon: 'history', label: 'Activity log', roles: ['APPROVER', 'ADMIN'] },
    { to: '/evaluation', icon: 'target', label: 'Evaluation' }
  ] }
]
const groups = computed(() => GROUPS
  .map(g => ({ ...g, links: g.links.filter(l => !l.roles || authStore.hasRole(...l.roles)) }))
  .filter(g => g.links.length))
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
      <div v-for="g in groups" :key="g.title" class="nav-group">
        <h3 class="nav-heading">{{ g.title }} <span class="nav-tag">{{ g.tag }}</span></h3>
        <router-link v-for="l in g.links" :key="l.to" :to="l.to" class="nav-item"><AppIcon :name="l.icon" />{{ l.label }}</router-link>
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
.nav-tag { margin-left: var(--s1); padding: 0 6px; border: 1px solid #A8666B; border-radius: 999px; font-size: 10px; letter-spacing: 0.04em; color: #E8C46A; }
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

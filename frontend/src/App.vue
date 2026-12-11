<script setup>
import { computed, ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from './stores/auth'
import AppSidebar from './components/AppSidebar.vue'
import BackToTop from './components/BackToTop.vue'

const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()

const currentUser = computed(() => authStore.user)

const STORAGE_KEY = 'liquidio.sidebar'
const mql = window.matchMedia('(max-width: 767px)')
const isMobile = ref(mql.matches)
const menuBtn = ref(null)

// Storage can be blocked (private mode); the sidebar then just defaults to open.
function storedOpen() {
  try { return localStorage.getItem(STORAGE_KEY) !== 'collapsed' } catch { return true }
}
function storeOpen(open) {
  try { localStorage.setItem(STORAGE_KEY, open ? 'open' : 'collapsed') } catch { /* ignore */ }
}

const sidebarOpen = ref(isMobile.value ? false : storedOpen())

function onMql(e) {
  isMobile.value = e.matches
  sidebarOpen.value = e.matches ? false : storedOpen()
}

function toggleSidebar() {
  sidebarOpen.value = !sidebarOpen.value
  if (!isMobile.value) storeOpen(sidebarOpen.value)
}

function closeSidebar() {
  sidebarOpen.value = false
}

function onKeydown(e) {
  if (e.key === 'Escape' && isMobile.value && sidebarOpen.value) {
    closeSidebar()
    menuBtn.value?.focus()
  }
}

watch(() => route.fullPath, () => {
  if (isMobile.value) closeSidebar()
})

onMounted(() => {
  mql.addEventListener('change', onMql)
  window.addEventListener('keydown', onKeydown)
})
onBeforeUnmount(() => {
  mql.removeEventListener('change', onMql)
  window.removeEventListener('keydown', onKeydown)
})

function handleLogout() {
  authStore.logout()
  router.push('/login')
}
</script>

<template>
  <div class="layout">
    <AppSidebar v-if="currentUser" :open="sidebarOpen" :is-mobile="isMobile" @close="closeSidebar" @logout="handleLogout" />
    <div class="main-col">
      <header v-if="currentUser" class="topbar">
        <button
          type="button"
          ref="menuBtn"
          class="menu-btn"
          aria-controls="sidebar"
          :aria-expanded="sidebarOpen ? 'true' : 'false'"
          :aria-label="sidebarOpen ? 'Hide menu' : 'Show menu'"
          @click="toggleSidebar"
        >
          <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
            <path d="M3 5h14M3 10h14M3 15h14" />
          </svg>
        </button>
      </header>
      <main class="main-content">
        <router-view />
      </main>
    </div>
    <BackToTop v-if="currentUser" />
  </div>
</template>

<style scoped>
.layout { display: flex; min-height: 100vh; }
.main-col { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.topbar { height: 48px; display: flex; align-items: center; padding: 0 var(--s3); flex-shrink: 0; }
.menu-btn {
  width: 36px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  color: var(--ink);
  border: 1px solid transparent;
  border-radius: var(--radius);
  cursor: pointer;
}
.menu-btn:hover { background: var(--paper-warm); border-color: var(--rule); }
.main-content {
  flex: 1;
  max-width: 1200px;
  width: 100%;
  margin: 0 auto;
  padding: 24px;
  padding-bottom: 88px; /* room for the back-to-top button so it never covers the last action */
}
@media (max-width: 480px) {
  .main-content { padding: 12px; padding-bottom: 76px; }
}
</style>

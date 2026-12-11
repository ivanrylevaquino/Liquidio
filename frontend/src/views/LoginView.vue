<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const authStore = useAuthStore()

const username = ref('')
const password = ref('')
const errorMessage = ref('')
const isLoading = ref(false)

async function handleLogin() {
  errorMessage.value = ''
  isLoading.value = true

  try {
    await authStore.login(username.value.trim(), password.value)
    // Everyone has the same permissions, so all users go to the same home page
    router.push(authStore.getHomeRoute())
  } catch (err) {
    errorMessage.value = err.message || 'Authentication failed. Please verify credentials.'
  } finally {
    isLoading.value = false
  }
}
</script>

<template>
  <div class="login-wrapper">
    <aside class="login-brand">
      <div class="brand-inner">
        <div class="badge-logo">DOST &times; CIT-U</div>
        <h1 class="system-title">Liquidio</h1>
        <p class="system-tagline">Expense classification and liquidation for DOST projects at CIT-U</p>
      </div>
    </aside>

    <div class="login-panel">
    <div class="login-card">
      <div class="login-header">
        <h2 class="signin-title">Sign in</h2>
        <p class="signin-sub">Use your Liquidio account.</p>
      </div>

      <div v-if="errorMessage" class="error-banner">
        <span>{{ errorMessage }}</span>
      </div>

      <form @submit.prevent="handleLogin" class="login-form">
        <div class="form-group">
          <label for="username">Username</label>
          <input
            id="username"
            v-model="username"
            type="text"
            required
            autocomplete="username"
            placeholder="Enter your username"
            :disabled="isLoading"
          />
        </div>

        <div class="form-group">
          <label for="password">Password</label>
          <input
            id="password"
            v-model="password"
            type="password"
            required
            autocomplete="current-password"
            placeholder="Enter your password"
            :disabled="isLoading"
          />
        </div>

        <button type="submit" class="btn-submit" :disabled="isLoading">
          <span v-if="isLoading">Signing in...</span>
          <span v-else>Sign in</span>
        </button>
      </form>

      <p class="login-footer">
        <router-link to="/privacy">Privacy policy</router-link>
        <span aria-hidden="true"> · </span>
        <router-link to="/terms">Terms of service</router-link>
      </p>
    </div>
    </div>
  </div>
</template>

<style scoped>
.login-footer {
  margin-top: 1.25rem;
  text-align: center;
  font-size: 0.8rem;
}
.login-footer,
.login-footer a {
  color: var(--muted);
}
.login-wrapper {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  background: var(--canvas);
  overflow-y: auto;
}
.login-brand {
  background: #6E0F14;
  color: #fff;
  display: flex;
  align-items: center;
  padding: 3rem;
}
.brand-inner { max-width: 420px; margin: 0 auto; }
.badge-logo {
  display: inline-block;
  background: #5A0B10;
  color: #F6E7E3;
  font-weight: 600;
  font-size: 0.8rem;
  padding: 0.25rem 0.75rem;
  border-radius: 999px;
  margin-bottom: 1rem;
}
.system-title {
  color: #fff;
  font-size: 2.5rem;
  font-weight: 600;
  margin: 0;
}
.system-tagline {
  color: #F6E7E3;
  font-size: 1.05rem;
  margin-top: 0.75rem;
}
.login-panel {
  display: flex;
  justify-content: center;
  align-items: center;
  padding: 2rem 1rem;
}
.login-card {
  width: 100%;
  max-width: 420px;
  background: var(--paper);
  border: 1px solid var(--rule);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-card);
  padding: 2.25rem 2rem;
}
.login-header { margin-bottom: 1.5rem; }
.signin-title { margin: 0; font-size: 1.5rem; font-weight: 600; color: var(--ink); }
.signin-sub { margin: 0.25rem 0 0; color: var(--muted); font-size: 0.875rem; }
@media (max-width: 767px) {
  .login-wrapper { grid-template-columns: 1fr; grid-template-rows: auto 1fr; }
  .login-brand { padding: 1.5rem; }
  .system-title { font-size: 1.75rem; }
  .system-tagline { font-size: 0.95rem; margin-top: 0.4rem; }
  .badge-logo { margin-bottom: 0.5rem; }
}
.error-banner {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  background-color: var(--bad-tint);
  border: 1px solid var(--bad);
  color: var(--bad);
  padding: 0.75rem 1rem;
  border-radius: var(--radius);
  font-size: 0.875rem;
  margin-bottom: 1.25rem;
}
.login-form {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}
.form-group {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
}
.form-group label {
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--ink-2);
}
.form-group input {
  padding: 0.65rem 0.85rem;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  font-size: 0.95rem;
  background: var(--paper);
  outline: none;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.form-group input:focus {
  border-color: var(--maroon);
  box-shadow: var(--focus);
}
.btn-submit {
  background-color: var(--maroon);
  color: var(--paper);
  border: none;
  padding: 0.75rem 1rem;
  font-size: 1rem;
  font-weight: 600;
  border-radius: var(--radius);
  cursor: pointer;
  transition: background-color 0.15s;
  margin-top: 0.5rem;
}
.btn-submit:hover:not(:disabled) {
  background-color: var(--maroon-hover);
}
.btn-submit:disabled {
  opacity: 0.65;
  cursor: not-allowed;
}
</style>
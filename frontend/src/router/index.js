import { createRouter, createWebHistory } from 'vue-router'
import LoginView from '../views/LoginView.vue'
import ProjectUserView from '../views/ProjectUserView.vue'
import BudgetConfigView from '../views/BudgetConfigView.vue'
import ExpenseEntryView from '../views/ExpenseEntryView.vue'
import { useAuthStore } from '../stores/auth'

const ALL = ['ENCODER', 'APPROVER', 'ADMIN']
const REVIEWERS = ['APPROVER', 'ADMIN']

const routes = [
  {
    path: '/',
    name: 'Home',
    redirect: () => {
      const auth = useAuthStore()
      return auth.isAuthenticated ? auth.getHomeRoute() : '/login'
    }
  },
  { path: '/login', name: 'Login', component: LoginView, meta: { guestOnly: true } },
  // Public: linked from the login page and the Google OAuth consent screen
  { path: '/privacy', name: 'Privacy', component: () => import('../views/PrivacyView.vue') },
  { path: '/terms', name: 'Terms', component: () => import('../views/TermsView.vue') },
  { path: '/home', name: 'Start', component: () => import('../views/HomeView.vue'), meta: { requiresAuth: true, roles: ALL } },
  { path: '/projects', name: 'Projects', component: ProjectUserView, meta: { requiresAuth: true, roles: ALL } },
  { path: '/budgets', name: 'Budgets', component: BudgetConfigView, meta: { requiresAuth: true, roles: ALL } },
  { path: '/projects/:id/budget', name: 'ProjectBudget', component: BudgetConfigView, meta: { requiresAuth: true, roles: ALL } },
  { path: '/expenses', name: 'Expenses', component: ExpenseEntryView, meta: { requiresAuth: true, roles: ALL } },
  {
    path: '/expenses/scan',
    name: 'ScanReceipt',
    component: () => import('../views/ReceiptCaptureView.vue'),
    meta: { requiresAuth: true, roles: ['ENCODER', 'ADMIN'] }
  },
  {
    path: '/approvals',
    name: 'Approvals',
    component: () => import('../views/ApprovalQueueView.vue'),
    meta: { requiresAuth: true, roles: REVIEWERS }
  },
  {
    path: '/activity-log',
    name: 'ActivityLog',
    component: () => import('../views/ActivityLogView.vue'),
    meta: { requiresAuth: true, roles: REVIEWERS }
  },
  {
    path: '/reports',
    name: 'Reports',
    component: () => import('../views/ReportGeneratorView.vue'),
    meta: { requiresAuth: true, roles: ALL }
  },
  {
    path: '/reports/:id',
    name: 'ReportDetail',
    component: () => import('../views/ReportDetailView.vue'),
    meta: { requiresAuth: true, roles: ALL }
  },
  {
    path: '/dashboard',
    name: 'Dashboard',
    component: () => import('../views/DashboardView.vue'),
    meta: { requiresAuth: true, roles: ALL }
  },
  {
    path: '/rules',
    name: 'Rules',
    component: () => import('../views/RulesView.vue'),
    meta: { requiresAuth: true, roles: ALL }
  },
  {
    path: '/evaluation',
    name: 'Evaluation',
    component: () => import('../views/EvaluationView.vue'),
    meta: { requiresAuth: true, roles: REVIEWERS }
  },
  {
    path: '/survey',
    name: 'Survey',
    component: () => import('../views/SusSurveyView.vue'),
    meta: { requiresAuth: true, roles: ALL }
  },
  { path: '/:pathMatch(.*)*', redirect: '/' }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

// Navigation guard: authenticated users only, and only the routes their role allows (REQ-402)
router.beforeEach((to, from, next) => {
  const authStore = useAuthStore()

  if (to.meta.guestOnly && authStore.isAuthenticated) {
    return next(authStore.getHomeRoute())
  }

  if (to.meta.requiresAuth && !authStore.isAuthenticated) {
    return next({ path: '/login', query: { redirect: to.fullPath } })
  }

  if (to.meta.roles && authStore.isAuthenticated && !authStore.hasRole(...to.meta.roles)) {
    return next(authStore.getHomeRoute())
  }

  next()
})

export default router

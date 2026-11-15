import { createRouter, createWebHashHistory } from 'vue-router'
import HubPage from '@/hub/HubPage.vue'
import DeskPage from '@/desk/DeskPage.vue'
import { authRequired, hasSession, setUnauthorizedHandler } from '@/auth/session'

const routes = [
  { path: '/', redirect: '/hub' },
  { path: '/hub', name: 'hub', component: HubPage, meta: { tab: 'hub' } },
  { path: '/hub/:view', name: 'hub-view', component: HubPage, meta: { tab: 'hub' } },
  /* 题库含 Element Plus（约 1MB JS + 400KB CSS），按需加载：首屏只拉学习中枢 */
  {
    path: '/qbank', name: 'qbank', meta: { tab: 'qbank' },
    component: () => import('@/qbank/QbankPage.vue'),
  },
  {
    path: '/qbank/:view', name: 'qbank-view', meta: { tab: 'qbank' },
    component: () => import('@/qbank/QbankPage.vue'),
  },
  { path: '/desk', name: 'desk', component: DeskPage, meta: { tab: 'desk' } },
  { path: '/desk/:view', name: 'desk-view', component: DeskPage, meta: { tab: 'desk' } },
  /* 登录页懒加载：已登录的人永远不需要下载它 */
  {
    path: '/login', name: 'login', meta: { public: true },
    component: () => import('@/auth/LoginView.vue'),
  },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
})

/* ---------------- 会话守卫（2026-11-15 修订） ----------------
   规则：
   1. 服务端说"不需要登录"（本机回环，见 /api/hub/netinfo 的 auth_required）
      → **直接放行**，不再拦人。此前只判本地有没有会话，导致仅本机模式下
      明明免鉴权却被挡在登录页——前端不该比服务端更严格。
   2. 需要登录且没有会话 → 去 /login。
   3. 已有会话却访问 /login → 直接进目标页。 */
router.beforeEach((to) => {
  const needLogin = authRequired()
  if (to.path === '/login') {
    if (hasSession() || !needLogin) {
      const raw = to.query.next
      const v = Array.isArray(raw) ? String(raw[0] || '') : String(raw || '')
      const target = v && v.charAt(0) === '/' && v.charAt(1) !== '/' && v.indexOf('\\') < 0 && !/^\/login/.test(v) ? v : '/hub'
      return target
    }
    return true
  }
  if (needLogin && !hasSession()) {
    return { path: '/login', query: to.fullPath && to.fullPath !== '/' ? { next: to.fullPath } : {} }
  }
  return true
})

/**
 * 401 → 跳登录页（session.handleUnauthorized 已经清掉令牌，这里只管跳）。
 * 登录页自身的 401（口令错）**不跳**，否则会形成
 * /login → 401 → /login?next=/login 的死循环。
 */
setUnauthorizedHandler(() => {
  if (router.currentRoute.value.path === '/login') return
  const next = router.currentRoute.value.fullPath
  router.push({ path: '/login', query: next && next !== '/' ? { next } : {} }).catch(() => { /* 已在登录页 */ })
})

export default router

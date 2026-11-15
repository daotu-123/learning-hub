import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import { bootstrapAuthMode } from './auth/session'
import './styles/tokens.css'
import './style.css'

/* Element Plus 按需在页面里局部 import，不在入口全量引入
 * （否则会把整个组件库塞进首屏，qbank/*.vue 才需要它）。 */

/* 启动前先问一次服务端"这个来源要不要登录"：
 *   · 本机回环（本机 / 仅本机模式）→ 不需要，直接进，不弹登录页
 *   · 局域网/公网来源 → 需要，由路由守卫送去 /login
 * 探测失败（服务没起/离线）按"不需要登录"处理，避免把人挡在门外。
 */
bootstrapAuthMode().finally(() => {
  createApp(App).use(router).mount('#app')
})

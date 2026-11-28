<template>
  <div class="shell" :class="'theme-' + activeTab">
    <div class="shell-body" :class="{ 'no-nav': !showNav }">
      <router-view v-slot="{ Component }">
        <keep-alive>
          <component :is="Component" :key="route.path" />
        </keep-alive>
      </router-view>
    </div>
    <nav class="shell-nav" v-if="showNav">
      <button
        v-for="t in tabs"
        :key="t.key"
        class="shell-tab"
        :class="{ active: activeTab === t.key }"
        @click="goTab(t.key)"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" v-html="t.icon" />
        <span>{{ t.label }}</span>
      </button>
    </nav>
    <!-- 悬浮专注钟：挂在外壳上，所以它能压在**所有页面**之上
         （学习中枢 / 题库 / 工作台都压得住，切 Tab 也不会消失） -->
    <component :is="FloatingTimer" v-if="floatTimerOn" />
  </div>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { checkWebUpdate } from '@/native/hotupdate'
import { floatTimerOn } from '@/ui/floatState'

/* 异步加载：浮窗不出现时这段代码根本不下载，题库/工作台首屏不受影响 */
const FloatingTimer = defineAsyncComponent(() => import('@/ui/FloatingTimer.vue'))

const route = useRoute()
const router = useRouter()

const tabs = [
  {
    key: 'hub',
    label: '学习中枢',
    icon: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>',
  },
  {
    key: 'qbank',
    label: '题库',
    icon: '<rect x="5" y="3" width="14" height="18" rx="2.5"/><path d="M8.5 7.5h7M9 11.5v.2M12 11.5v.2M15 11.5v.2M9 15v.2M12 15v.2M15 15v.2"/>',
  },
]

const activeTab = computed(() => (route.meta.tab as string) || 'hub')
/* 登录页没有底部导航（也没有 hub 主题） */
const isLogin = computed(() => route.path === '/login')
/* 工作台不再占底部标签（2026-11-15 收成 2 个：学习中枢 / 题库），
   它有自己的底栏，进来后就不该再顶一层 App 底栏；入口在「更多」里。 */
const isDesk = computed(() => route.path.startsWith('/desk'))
const showNav = computed(() => !isLogin.value && !isDesk.value)

/* APK 内：连上服务端时比对网页版本，有新版则热更新并重载（Web 端为空操作） */
onMounted(() => { checkWebUpdate() })

function goTab(key: string) {
  if (activeTab.value === key) return
  router.push('/' + key)
}
</script>

<style scoped>
.shell {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #e9f2e3;
}
/* 三个 Tab 用同一张浅绿底（原来工作台/题库各是浅蓝灰，切 Tab 像换了 App） */
.shell.theme-qbank, .shell.theme-desk { background: #e9f2e3; }
.shell-body {
  flex: 1;
  min-height: 0;
  position: relative;
  /* 底部导航改为 fixed 后，内容区必须自己留出它的高度，否则最后一屏会被压住 */
  padding-bottom: calc(var(--nav-h) + var(--safe-bottom));
}
.shell-body > * { height: 100%; }
/* 没有 App 底栏的页面（工作台自带底栏）不用给它留位置 */
.shell-body.no-nav { padding-bottom: 0; }

/* ── 底部导航：**始终钉在最底下**（2026-11-15 主人要求） ──
   原来是 flex 里的最后一项，页面内部滚动容器一旦算错高度就会被顶走；
   改成 fixed 后与内容滚动彻底解耦，滚动到哪它都在。 */
.shell-nav {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  flex-shrink: 0;
  height: var(--nav-h);
  background: rgba(250, 253, 246, 0.94);
  border-top: 1px solid rgba(37, 74, 50, 0.12);
  padding-bottom: var(--safe-bottom);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  z-index: 50;
}
.theme-qbank .shell-nav, .theme-desk .shell-nav {
  background: rgba(250, 253, 246, 0.96);
  border-top-color: rgba(37, 74, 50, 0.12);
}
.shell-tab {
  flex: 1;
  border: none;
  background: transparent;
  color: #6f8b79;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  padding: 7px 0 8px;
  font-size: 11px;
  cursor: pointer;
  /* 2026-12-01：选中态原来是硬切（只有 color .15s），切 tab 像闪一下；
     现在颜色 + 图标一起过渡，按下再缩一点，手感就活了 */
  transition: color 0.2s ease, background 0.2s ease, transform 0.15s ease;
}
.shell-tab svg {
  width: 21px;
  height: 21px;
  transition: transform 0.2s cubic-bezier(0.34, 1.4, 0.64, 1);
}
.shell-tab.active { color: #2f7a52; font-weight: 600; }
.shell-tab.active svg { transform: translateY(-1px) scale(1.08); }
.shell-tab:active { transform: scale(0.95); }
.theme-qbank .shell-tab, .theme-desk .shell-tab { color: #6f8b79; }
.theme-qbank .shell-tab.active, .theme-desk .shell-tab.active { color: #2f7a52; }
</style>

<template>
  <div class="hub" :data-scene="hubScene">
    <div class="wp-layer" id="wpLayer"></div>
    <div class="bg-glow"></div>
    <div class="app">

      <!-- 顶部 -->
      <header class="hero">
        <div class="hero-row">
          <div>
            <p class="eyebrow">{{ hubTodayLabel }}</p>
            <h1>学习<span style="color:var(--primary)">中枢</span></h1>
            <p class="slogan">{{ slogan }}</p>
          </div>
          <!-- 主题/壁纸/强调色都挪进「设置」页了，这里只留一个入口 -->
          <button class="gear-btn" title="设置" aria-label="设置" @click="openSettingsPage">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
          </button>
        </div>
      </header>

      <nav class="nav">
        <button
          v-for="n in PRIMARY_NAV"
          :key="n.view"
          :class="{ active: hubState.view === n.view }"
          @click="onNav(n.view)"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" v-html="n.icon" />
          {{ n.label }}
        </button>
        <button class="more-btn" :class="{ active: isMoreActive }" @click="moreOpen = !moreOpen">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/></svg>
          更多
        </button>
      </nav>
      <!-- 「更多」面板：计划/反馈/知识库/AI 课堂/设置收进来，顶部导航不再横向滚动；
           工作台也不再占底部标签，一并收这里 -->
      <div v-if="moreOpen" class="more-sheet">
        <button v-for="n in SECONDARY_NAV" :key="n.view" class="more-item" @click="onNav(n.view); moreOpen = false">
          {{ n.label }}
        </button>
        <button class="more-item more-desk" @click="goDesk">工作台 ›</button>
      </div>

      <div v-if="hubState.err" class="err-box">⚠️ {{ hubState.err }}</div>
      <div id="loading" v-if="hubState.loading"><div class="spinner"></div>加载数据中…</div>

      <!-- 各视图常驻 DOM（.view/.active 由 CSS 控制显隐），
           保证番茄钟 DOM（#pomoDial/#pomoTask）在后台运行时仍在 -->
      <section class="view" :class="{ active: hubState.view === 'overview' }" id="view-overview">
        <OverviewView />
      </section>
      <section class="view" :class="{ active: hubState.view === 'today' }" id="view-today">
        <TodayView />
      </section>
      <section class="view" :class="{ active: hubState.view === 'plans' }" id="view-plans">
        <PlansView />
      </section>
      <section class="view" :class="{ active: hubState.view === 'review' }" id="view-review">
        <ReviewView />
      </section>

      <section class="view" :class="{ active: hubState.view === 'english' }" id="view-english">
        <EnglishView />
      </section>

      <section class="view" :class="{ active: hubState.view === 'info' }" id="view-info">
        <InfoView />
      </section>
      <section class="view" :class="{ active: hubState.view === 'focus' }" id="view-focus">
        <FocusView />
      </section>
      <section class="view" :class="{ active: hubState.view === 'feedback' }" id="view-feedback">
        <FeedbackView />
      </section>
      <section class="view" :class="{ active: hubState.view === 'library' }" id="view-library">
        <LibraryView />
      </section>
      <section class="view" :class="{ active: hubState.view === 'classroom' }" id="view-classroom">
        <ClassroomView />
      </section>
      <section class="view" :class="{ active: hubState.view === 'settings' }" id="view-settings">
        <SettingsView />
      </section>

    </div>

    <div class="saved-toast" :class="{ show: !!toastMsg }">{{ toastMsg }}</div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import OverviewView from './OverviewView.vue'
import TodayView from './TodayView.vue'
import PlansView from './PlansView.vue'
import ReviewView from './ReviewView.vue'
import EnglishView from './EnglishView.vue'
import InfoView from './InfoView.vue'
import FocusView from './FocusView.vue'
import FeedbackView from './FeedbackView.vue'
import LibraryView from './LibraryView.vue'
import ClassroomView from './ClassroomView.vue'
import SettingsView from './SettingsView.vue'
import {
  hubState, hubScene, slogan, hubTodayLabel, toast as toastMsg,
  showHubView, initHub, goBackApp, clearErr, showErr,
} from './hubStore'
import './hub.css'

defineOptions({ name: 'HubPage' })

const route = useRoute()
const router = useRouter()

const NAV_ITEMS = [
  {
    view: 'overview', label: '概览',
    icon: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  },
  {
    view: 'today', label: '今日',
    icon: '<rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>',
  },
  {
    view: 'plans', label: '计划',
    icon: '<line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/>',
  },
  {
    view: 'review', label: '复习',
    icon: '<path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>',
  },
  {
    view: 'english', label: '英语',
    icon: '<path d="M4 6h9M8.5 6v13M4 19h9"/><circle cx="17.5" cy="16" r="3.5"/><path d="M21 16v4"/>',
  },
  {
    view: 'focus', label: '专注',
    icon: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2.5"/><path d="M9 2h6"/>',
  },
  {
    view: 'feedback', label: '反馈',
    icon: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  },
  {
    view: 'library', label: '知识库',
    icon: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>',
  },
  {
    view: 'classroom', label: 'AI 课堂',
    icon: '<path d="M22 9L12 4 2 9l10 5 10-5z"/><path d="M6 11.5V17c0 1.7 2.7 3 6 3s6-1.3 6-3v-5.5"/>',
  },
  {
    view: 'info', label: '信息学习',
    icon: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M10 9.5v5l4-2.5z"/>',
  },
  {
    view: 'settings', label: '设置',
    icon: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
  },
]

/* 顶部导航分组（2026-11-15）：
   PRIMARY 常驻，SECONDARY（含设置）收进「更多」。原来 8 项挤一行，后三个被挤出屏幕。 */
const PRIMARY_NAV = NAV_ITEMS.filter((n: any) => ['overview', 'today', 'review', 'english', 'focus'].includes(n.view))
const SECONDARY_NAV = NAV_ITEMS.filter((n: any) => ['plans', 'info', 'feedback', 'library', 'classroom', 'settings'].includes(n.view))
const moreOpen = ref(false)
const isMoreActive = computed(() => SECONDARY_NAV.some((n: any) => n.view === hubState.view))

function onNav(view: string) {
  clearErr()
  showHubView(view).catch((e: any) => showErr('加载失败：' + e.message))
}

/* 齿轮 = 打开设置页 */
function openSettingsPage() {
  moreOpen.value = false
  onNav('settings')
}

/* 工作台（原底部第三个标签）：从「更多」进 */
function goDesk() {
  moreOpen.value = false
  router.push('/desk')
}

/* ---------------- 生命周期 ---------------- */
onMounted(async () => {
  await initHub()
  // 深链：#/hub/review 直达对应视图
  const v = route.params.view as string
  if (v && v !== hubState.view) await showHubView(v)
  // 系统返回键：非今日视图先回今日，再交外壳处理
  ;(window as any).__goBackApp = () => goBackApp()
})
onUnmounted(() => {
  if ((window as any).__goBackApp) delete (window as any).__goBackApp
})
</script>

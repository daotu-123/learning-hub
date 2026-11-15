<script setup lang="ts">
/* OverviewView —— 仪表盘首页（方向 B，2026-11-15）
   设计目标：一屏回答四件事，点进去才展开。
     ① 今天要做什么（任务 + 积分）
     ② 复习欠了多少（今天到期 / 活跃卡片）
     ③ 今天专注了多久（分钟 + 番茄次数）
     ④ 最近 7 天的节奏（柱状图）
   刻意保持"每卡 1-3 个数字"：塞满详情就又回到旧首页了。 */
import { computed, onMounted, ref } from 'vue'
import DCard from '@/ui/DCard.vue'
import DStat from '@/ui/DStat.vue'
import {
  hubTodayLabel, todayStatsView, reviewStatsView,
  focusTodayView, focusTotalView, loadToday, loadReview, loadFocus, loadWeekSeries,
  showHubView,
} from './hubStore'

const loading = ref(true)
const week = ref<Array<{ date: string; done: number; total: number }>>([])
const focusTotal = ref('')

const today = computed(() => todayStatsView())
const review = computed(() => reviewStatsView())
const focus = computed(() => focusTodayView() || { count: 0, focus_min: 0 })
const weekMax = computed(() => Math.max(1, ...week.value.map((d) => d.done)))
const dueCount = computed(() => Number(review.value[2]?.v || 0))

function go(view: string) {
  showHubView(view).catch((e: any) => console.warn('[overview] switch failed', e))
}

onMounted(async () => {
  try {
    await Promise.all([
      loadToday().catch(() => {}),
      loadReview().catch(() => {}),
      loadFocus().catch(() => {}),
      loadWeekSeries(7).then((d) => { week.value = d }).catch(() => {}),
    ])
    focusTotal.value = focusTotalView()
  } finally { loading.value = false }
})
</script>

<template>
  <div class="dash">
    <div class="hello">
      <div class="hello-line">{{ hubTodayLabel }}</div>
      <h2>今天要做的，都在这儿</h2>
    </div>

    <div class="grid">
      <DCard title="今日任务" clickable tone="primary" @open="go('today')">
        <div class="row">
          <DStat :value="today[0]?.v ?? 0" :unit="today[0]?.u || ''" label="完成 / 总数" tone="primary" />
          <DStat :value="today[1]?.v ?? 0" unit="分" label="今日积分" tone="green" />
        </div>
      </DCard>

      <DCard title="复习" clickable :tone="dueCount > 0 ? 'red' : 'default'" @open="go('review')">
        <div class="row">
          <DStat :value="dueCount" unit="条" label="今天到期" tone="red" />
          <DStat :value="review[1]?.v ?? 0" unit="条" label="活跃卡片" />
        </div>
      </DCard>

      <DCard title="专注" clickable @open="go('focus')">
        <div class="row">
          <DStat :value="focus.focus_min ?? 0" unit="分钟" label="今天" tone="amber" />
          <DStat :value="focus.count ?? 0" unit="次" label="番茄" />
        </div>
        <div v-if="focusTotal" class="sub">{{ focusTotal }}</div>
      </DCard>

      <DCard title="最近 7 天" clickable hint="柱高 = 当天完成的任务数" @open="go('today')">
        <div class="bars">
          <div v-for="(d, i) in week" :key="i" class="bar-wrap" :title="d.date + ' · ' + d.done + '/' + d.total">
            <div class="bar" :style="{ height: Math.max(6, (d.done / weekMax) * 44) + 'px' }" />
            <span class="bar-d">{{ (d.date || '').slice(5) }}</span>
          </div>
          <div v-if="!week.length" class="empty">还没有数据</div>
        </div>
      </DCard>
    </div>

    <div class="entries">
      <button class="entry" @click="go('plans')">计划</button>
      <button class="entry" @click="go('feedback')">反馈</button>
      <button class="entry" @click="go('library')">资料库</button>
      <button class="entry" @click="go('classroom')">AI 课堂</button>
    </div>

    <div v-if="loading" class="loading">读取中…</div>
  </div>
</template>

<style scoped>
.dash { display: flex; flex-direction: column; gap: var(--sp-4); }
.hello-line { font-size: var(--fs-xs); color: var(--c-fg-faint); letter-spacing: 0.04em; }
.hello h2 { margin: var(--sp-1) 0 0; font-size: var(--fs-lg); font-weight: 650; letter-spacing: -0.01em; }
.grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--sp-3); }
.row { display: flex; gap: var(--sp-5); }
.sub { margin-top: var(--sp-2); font-size: var(--fs-xs); color: var(--c-fg-faint); }
.bars { display: flex; align-items: flex-end; gap: var(--sp-2); height: 64px; }
.bar-wrap { display: flex; flex-direction: column; align-items: center; gap: 4px; flex: 1; min-width: 0; }
.bar {
  width: 100%; max-width: 18px; border-radius: var(--r-sm);
  background: linear-gradient(180deg, var(--c-primary), color-mix(in srgb, var(--c-primary) 45%, transparent));
  transition: height var(--dur-2) var(--ease);
}
.bar-d { font-size: 10px; color: var(--c-fg-faint); }
.empty { font-size: var(--fs-xs); color: var(--c-fg-faint); }
.entries { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--sp-2); }
.entry {
  padding: var(--sp-3) 0; border: 1px solid var(--c-border); border-radius: var(--r-sm);
  background: var(--c-surface); color: var(--c-fg-muted); font-size: var(--fs-sm); cursor: pointer;
}
.entry:hover { border-color: var(--c-border-strong); color: var(--c-fg); }
.loading { font-size: var(--fs-xs); color: var(--c-fg-faint); }
@media (max-width: 380px) { .grid { grid-template-columns: 1fr; } }
</style>

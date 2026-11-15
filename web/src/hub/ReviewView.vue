<template>
  <div class="review">
    <div class="surface">
      <div class="cell" v-for="(s, i) in stats" :key="i">
        <div class="v" :class="s.cls">{{ s.v }}<small>{{ s.u }}</small></div>
        <div class="k">{{ s.k }}</div>
      </div>
    </div>

    <!-- 到期清单：**固定高度 + 内部滚动**（2026-11-15 主人要求）。
         到期可能有上百条，整页跟着长长会导致"往下翻三屏还是复习"，也把底部导航顶得很远。
         这里把列表锁在一个可视区里，只滚这一个框，页头统计与下面的卡片始终可见。 -->
    <div class="card">
      <div class="card-head sticky">
        <span>今天到期</span>
        <span class="tag">{{ due.length }} 条</span>
      </div>
      <div v-if="!due.length" class="empty">今天没有到期的复习 ✅</div>
      <div v-else class="scroll-area" :style="{ maxHeight: '42vh' }">
        <HubRevItem v-for="(r, i) in due" :key="'d' + i" :item="r" />
      </div>
      <div v-if="due.length > 6" class="scroll-hint">列表可上下滑动 · 共 {{ due.length }} 条</div>
    </div>

    <div class="card">
      <div class="card-head sticky">
        <span>学习中</span>
        <span class="tag">{{ activeItems.length }}</span>
      </div>
      <div v-if="!activeItems.length" class="empty">还没有在学的卡片</div>
      <div v-else class="scroll-area" :style="{ maxHeight: '30vh' }">
        <HubRevItem v-for="(r, i) in activeItems" :key="'a' + i" :item="r" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import HubRevItem from './HubRevItem.vue'
import { hubState, reviewStatsView } from './hubStore'

defineOptions({ name: 'ReviewView' })

const stats = computed(() => reviewStatsView())
const due = computed(() => (hubState.review && hubState.review.due) || [])
const activeItems = computed(() => (hubState.review && hubState.review.active_items) || [])
</script>

<style scoped>
.review { display: flex; flex-direction: column; gap: var(--sp-3, 12px); }
.sticky { position: sticky; top: 0; z-index: 1; }
/* 内部滚动容器：只滚这里，页面其它部分不动。
   overscroll-behavior 防止滚到底时把整页一起带走（移动端尤其明显）。 */
.scroll-area {
  overflow-y: auto;
  overscroll-behavior: contain;
  -webkit-overflow-scrolling: touch;
  padding-right: 2px;
}
.scroll-area::-webkit-scrollbar { width: 6px; }
.scroll-area::-webkit-scrollbar-thumb {
  background: var(--c-border-strong, rgba(255, 255, 255, 0.2));
  border-radius: 999px;
}
.scroll-hint {
  margin-top: var(--sp-2, 8px);
  font-size: var(--fs-xs, 11px);
  color: var(--c-fg-faint, #6f8a80);
  text-align: center;
}
</style>

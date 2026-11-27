<template>
  <div class="card">
    <div class="card-head"><span>最近反馈</span><span class="tag">{{ headTag }}</span></div>
    <p v-if="missingToday" class="fb-note">
      今天（{{ today }}）还没生成反馈 —— 下面是最近一份。每日反馈一般在晚上跑完当天内容后才出。
    </p>
    <div v-if="!items.length" class="empty">还没有反馈记录</div>
    <div v-for="(it, i) in items" :key="i" class="fb-item">
      <div class="fb-head">
        <span class="fb-date">{{ fmtDate(it.date) }}</span>
        <a :href="linkOf(it)" target="_blank">打开 →</a>
      </div>
      <div v-if="it.digest" class="fb-digest">{{ it.digest }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { hubState, fmtDate, obsidianFileUrl } from './hubStore'

defineOptions({ name: 'FeedbackView' })

const items = computed(() => hubState.feedback || [])
// 绝对路径 → obsidian://（relPath 会把 DeepTutor/ 前缀补回来；rel 少了这一层，点了打不开）
function linkOf(it: any) {
  if (it && it.path) return obsidianFileUrl(it.path)
  return obsidianFileUrl('DeepTutor/' + (it.rel || ('每日反馈/' + it.name)))
}
const today = computed(() => hubState.date || '')
const headTag = computed(() => {
  const first = items.value[0]
  if (!first) return '每日反馈摘要'
  return (today.value && first.date === today.value ? '今日 ' : '最近一份 ') + String(first.date || '').slice(5)
})
const missingToday = computed(() => !!(items.value.length && today.value && items.value[0].date !== today.value))
</script>

/* 今天没反馈时的说明 */
.fb-note { margin: 0 0 10px; font-size: 12px; color: var(--muted); line-height: 1.6; }

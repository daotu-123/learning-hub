<template>
  <div class="rev-item" :class="{ 'is-retest': v.kind === 'retest', 'is-ext': v.kind === 'kaoyan' || v.kind === 'word' }">
    <span class="rev-badge" :class="badgeClass">{{ badgeText }}</span>
    <div class="rev-info">
      <div class="rev-concept">{{ v.concept }}</div>
      <div v-if="v.answer" class="rev-answer">
        <button class="rev-ans-btn" @click="showAns = !showAns">{{ showAns ? '收起答案' : '看答案' }}</button>
        <span v-if="showAns" class="rev-ans-text">{{ v.answer }}</span>
      </div>
      <div class="rev-meta" v-html="v.meta"></div>
    </div>
    <button class="rev-miss" :title="missTitle" @click="onMiss">✗</button>
    <button class="rev-done" :title="doneTitle" @click="onDone">✓</button>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { revItemView, reviewDone } from './hubStore'

const props = defineProps<{ item: any }>()
const v = computed(() => revItemView(props.item))
const showAns = ref(false)

const badgeText = computed(() => {
  if (v.value.kind === 'retest') return '复测'
  if (v.value.kind === 'kaoyan') return '考研'
  if (v.value.kind === 'word') return '单词'
  return v.value.early ? '提前' : (v.value.due ? '今日' : '进行中')
})
const badgeClass = computed(() => {
  const k = v.value.kind
  if (k === 'retest' || k === 'kaoyan' || k === 'word') return k
  return v.value.early ? 'early' : (v.value.due ? 'due' : 'normal')
})
const doneTitle = computed(() => {
  if (v.value.kind === 'retest') return '答对了：连对次数 +1，写回复习文档'
  if (v.value.kind === 'kaoyan') return '复测通过：写回单子，连对满 3 次自动在错题本划掉'
  if (v.value.kind === 'word') return '记住了：写回单子，连对 3 次消除'
  return '完成复习，推进间隔'
})
const missTitle = computed(() => {
  if (v.value.kind === 'retest') return '没记住：连对清零，3 天后再来'
  if (v.value.kind === 'kaoyan') return '没复述出来：连对清零，明天再来'
  if (v.value.kind === 'word') return '没记住：连对清零，明天必复测'
  return '没记住：连对清零，明天再来'
})

async function onDone() {
  await reviewDone(v.value.concept, v.value.kind)
}
async function onMiss() {
  await reviewDone(v.value.concept, v.value.kind, false)
}
</script>

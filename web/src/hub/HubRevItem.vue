<template>
  <div class="rev-item" :class="{ 'is-retest': v.kind === 'retest', 'is-ext': v.kind === 'kaoyan' || v.kind === 'word' }">
    <span class="rev-badge" :class="badgeClass">{{ badgeText }}</span>
    <div class="rev-info">
      <div class="rev-concept">{{ v.concept }}</div>

      <!-- 答案区（2026-11-27）：看 / 改 / 补 三态
           2026-11-28 主人加了一条：鼠标悬停在 ✓/✗ 上时答案自动展开 ——
           判断正误之前总得先对一眼答案，来回点「看答案」太碎。 -->
      <div v-if="canEdit" class="rev-answer">
        <template v-if="!editing">
          <button v-if="v.answer" class="rev-ans-btn" @click="showAns = !showAns">
            {{ showAns ? '收起答案' : '看答案' }}
          </button>
          <button class="rev-ans-btn rev-ans-edit-btn" @click="startEdit">
            {{ v.answer ? '改答案' : '补答案' }}
          </button>
          <span v-if="(showAns || peekAns) && v.answer" class="rev-ans-text" :class="{ 'is-peek': peekAns && !showAns }">{{ v.answer }}</span>
          <span v-else-if="!v.answer" class="rev-ans-empty">还没有答案</span>
        </template>

        <div v-else class="rev-ans-editor">
          <textarea
            ref="box"
            v-model="draft"
            rows="3"
            placeholder="写答案（多空位用 | 分段，例：深沟球接触角为：0° | 角接触球轴承为：15°）"
            @keydown.ctrl.enter.prevent="commit"
            @keydown.esc.prevent="cancel"
          ></textarea>
          <div class="rev-ans-actions">
            <button class="primary" :disabled="saving" @click="commit">{{ saving ? '保存中…' : '保存' }}</button>
            <button @click="cancel">取消</button>
            <span class="rev-ans-tip">Ctrl+Enter 保存 · Esc 取消</span>
          </div>
        </div>
      </div>

      <div class="rev-meta" v-html="v.meta"></div>
    </div>
    <button class="rev-miss" :title="missTitle" @click="onMiss" @mouseenter="peek(true)" @mouseleave="peek(false)" @focus="peek(true)" @blur="peek(false)">✗</button>
    <button class="rev-done" :title="doneTitle" @click="onDone" @mouseenter="peek(true)" @mouseleave="peek(false)" @focus="peek(true)" @blur="peek(false)">✓</button>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref } from 'vue'
import { revItemView, reviewDone, saveAnswer } from './hubStore'

const props = defineProps<{ item: any }>()
/* 不直接改 props（评审 P2-2）：改完 emit 给父组件落回去，保持单向数据流 */
const emit = defineEmits<{ (e: 'update:answer', value: string): void }>()
const v = computed(() => revItemView(props.item))
const showAns = ref(false)

/* ---- 悬停窥视答案（2026-11-28 主人提的交互）----
   鼠标停在 ✓/✗ 上就把答案摊开 —— 判断正误前本来就要对一眼答案，
   来回点「看答案」太碎。要点：
   · 只有**真的有答案**才展开（否则空占位更烦）；
   · 移开延迟 400ms 再收：鼠标从 ✓ 往 ✗ 上挪的瞬间不会闪一下；
   · 键盘 focus 也算（Tab 到按钮上能看见答案，顺带补一点可访问性）；
   · 触屏没有 hover，靠原来的「看答案」按钮，逻辑不变。 */
const peekAns = ref(false)
let peekTimer: ReturnType<typeof setTimeout> | null = null
function peek(on: boolean) {
  if (!props.item?.answer) return
  if (peekTimer) { clearTimeout(peekTimer); peekTimer = null }
  if (on) {
    peekAns.value = true
  } else {
    peekTimer = setTimeout(() => { peekAns.value = false; peekTimer = null }, 400)
  }
}
onUnmounted(() => { if (peekTimer) clearTimeout(peekTimer) })

/* ---- 改/补答案 ---- */
const editing = ref(false)
const draft = ref('')
const saving = ref(false)
const box = ref<HTMLTextAreaElement | null>(null)
// 单词条目没有「答案」这个概念（词本身就是题目），不给编辑入口
const canEdit = computed(() => v.value.kind !== 'word')

async function startEdit() {
  draft.value = String(props.item.answer || '')
  editing.value = true
  showAns.value = true
  await nextTick()
  box.value?.focus()
  box.value?.setSelectionRange(draft.value.length, draft.value.length)
}
function cancel() {
  editing.value = false
  draft.value = ''
}
async function commit() {
  if (saving.value) return
  const text = draft.value.trim()
  if (!text) return
  saving.value = true
  const saved = await saveAnswer(v.value.concept, v.value.kind, text)
  saving.value = false
  if (saved) {
    // 就地更新，不整页刷新（复习列表刷一遍会把人吹回顶部）
    emit('update:answer', saved)
    editing.value = false
    showAns.value = true
  }
}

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

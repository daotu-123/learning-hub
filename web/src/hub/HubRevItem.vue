<template>
  <div class="rev-item" :class="{ 'is-retest': v.kind === 'retest', 'is-ext': v.kind === 'kaoyan' || v.kind === 'word' }">
    <span class="rev-badge" :class="badgeClass">{{ badgeText }}</span>
    <div class="rev-info">
      <div class="rev-concept">{{ v.concept }}</div>

      <!-- 答案区
           2026-11-27：看 / 改 / 补 三态
           2026-11-28：悬停 ✓/✗ 自动展开答案
           2026-11-28 晚（主人）：**「看答案」挪到右边跟 ✗/✓ 凑一组**，
           题目下面只留「改答案」—— 三个判断类动作相邻，别再分散两处。 -->
      <div v-if="canEdit" class="rev-answer">
        <template v-if="!editing">
          <button class="rev-ans-btn rev-ans-edit-btn" @click="startEdit">
            {{ v.answer ? '改答案' : '补答案' }}
          </button>
          <span v-if="(showAns || peekKind === 'done') && v.answer" class="rev-ans-text" :class="{ 'is-peek': peekKind === 'done' && !showAns }">{{ v.answer }}</span>
          <span v-else-if="!v.answer" class="rev-ans-empty">还没有答案</span>
          <!-- ✗ 的后果提示（与 ✓ 分开：两个键语义相反，反馈不该一样） -->
          <span v-if="peekKind === 'miss'" class="rev-peek-warn">{{ missHint }}</span>
        </template>

        <div v-else class="rev-ans-editor">
          <textarea
            ref="box"
            v-model="draft"
            rows="3"
            placeholder="题干和答案都能改。多问用 | 分段，例：深沟球接触角为：0° | 角接触球轴承为：15°"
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

    <!-- 三个判断类动作相邻：看答案 · ✗ · ✓ -->
    <div class="rev-actions">
      <button
        v-if="v.answer && !editing"
        class="rev-ans-toggle"
        :title="showAns ? '收起答案' : '展开答案（悬停 ✓ 也会自动展开）'"
        @click="showAns = !showAns"
      >{{ showAns ? '收起' : '看答案' }}</button>
      <button class="rev-miss" :title="missTitle" @click="onMiss" @mouseenter="peek('miss', true)" @mouseleave="peek('miss', false)" @focus="peek('miss', true)" @blur="peek('miss', false)">✗</button>
      <button class="rev-done" :title="doneTitle" @click="onDone" @mouseenter="peek('done', true)" @mouseleave="peek('done', false)" @focus="peek('done', true)" @blur="peek('done', false)">✓</button>
    </div>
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

/* ---- 悬停窥视（2026-11-28 主人提的交互，同日加了 ②③）----
   鼠标停在 ✓/✗ 上：
     · `✓` → 摊开答案（判断「答对了」之前总得对一眼）
     · `✗` → 摊开**后果提示**（连对清零、几天后再来），不摊答案 ——
       这两个键语义相反，给同一个反馈反而容易点错。 */
const peekKind = ref<'' | 'done' | 'miss'>('')
let peekShowTimer: ReturnType<typeof setTimeout> | null = null
let peekHideTimer: ReturnType<typeof setTimeout> | null = null

function peek(kind: 'done' | 'miss', on: boolean) {
  if (peekShowTimer) { clearTimeout(peekShowTimer); peekShowTimer = null }
  if (peekHideTimer) { clearTimeout(peekHideTimer); peekHideTimer = null }
  if (on) {
    // 2026-11-28 晚（主人）：`✓` 要**悬停满 1 秒**才展开答案 ——
    // 200ms 太敏感，鼠标从条目上扫过就弹一下，反而打断。
    // `✗` 那边是「后果提示」不是答案，等 1 秒太重，保持 300ms 快提示。
    const delay = kind === 'done' ? 1000 : 300
    peekShowTimer = setTimeout(() => { peekKind.value = kind; peekShowTimer = null }, delay)
  } else {
    // 移开延迟 400ms 再收：从 ✓ 往 ✗ 上挪的瞬间不闪
    peekHideTimer = setTimeout(() => { peekKind.value = ''; peekHideTimer = null }, 400)
  }
}
onUnmounted(() => {
  if (peekShowTimer) clearTimeout(peekShowTimer)
  if (peekHideTimer) clearTimeout(peekHideTimer)
})

/** ✗ 的后果提示：把 title 里的说法摊到明面上，不用悬停等 tooltip。 */
const missHint = computed(() => {
  const k = v.value.kind
  if (k === 'retest') return '✗ 连对清零，3 天后再来'
  if (k === 'kaoyan') return '✗ 记为又错一次，明天再来'
  if (k === 'word') return '✗ 这个词会重新排进队'
  return '✗ 没记住：连对清零，3 天后再复习'
})

/* ---- 改/补答案 ---- */
const editing = ref(false)
const draft = ref('')
const saving = ref(false)
const box = ref<HTMLTextAreaElement | null>(null)
// 单词条目没有「答案」这个概念（词本身就是题目），不给编辑入口
const canEdit = computed(() => v.value.kind !== 'word')

/** 编辑框里放**整条原文**（题干：答案），而不只是答案。
 *
 * 2026-11-29 主人：「题目也要能改」。知识点条目的 `raw` 就是
 * `题干：答案` 的完整原文（后端 `review_payload` 已经带出来），
 * 直接编辑它 → 保存时传 `full_text` 整条替换。
 * 考研/复测那几类没有可靠原文的，退回「题干：答案」的拼法。
 */
function originalText(): string {
  const raw = String(props.item?.raw || '')
  if (raw) return raw
  const c = String(props.item?.concept || '')
  const a = String(props.item?.answer || '')
  return a ? c + '：' + a : c
}

async function startEdit() {
  draft.value = originalText()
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
  // 整条替换：题干和答案都能改
  const saved = await saveAnswer(v.value.concept, v.value.kind, text, text)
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

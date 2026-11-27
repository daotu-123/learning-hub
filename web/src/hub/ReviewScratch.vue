<template>
  <!-- 复习页左侧的草稿纸：想写什么就写什么，自动存本机，刷新不丢（2026-11-23 主人要求） -->
  <div class="card scratch">
    <div class="card-head">
      <span>草稿纸</span>
      <span class="tag">{{ hintText }}</span>
    </div>

    <textarea
      v-model="text"
      class="scratch-ta"
      placeholder="在这儿随便写：推导、口诀、错因、待会儿要查的词…（自动保存）"
      spellcheck="false"
      @input="onInput"
    ></textarea>

    <div class="scratch-foot">
      <span class="words">{{ text.length }} 字</span>
      <span class="grow"></span>
      <button v-if="undoable" class="link" @click="undo">撤销清空</button>
      <button class="link danger" @click="clear">{{ confirming ? '再点一次清空' : '清空' }}</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'

defineOptions({ name: 'ReviewScratch' })

const KEY = 'hub-scratch-review'
const text = ref('')
const savedAt = ref('')
const confirming = ref(false)
const undoable = ref(false)
let undoBuf = ''
let timer: any = null
let confirmTimer: any = null

const hintText = computed(() => (savedAt.value ? '已保存 ' + savedAt.value : '自动保存'))

function load() {
  try {
    const raw = localStorage.getItem(KEY)
    if (raw) text.value = raw
  } catch (e) { /* noop */ }
}

function persist() {
  try {
    localStorage.setItem(KEY, text.value)
    const d = new Date()
    savedAt.value = String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0')
  } catch (e) { /* noop */ }
}

function onInput() {
  undoable.value = false
  if (timer) clearTimeout(timer)
  timer = setTimeout(persist, 400)
}

function clear() {
  if (!text.value) return
  if (!confirming.value) {
    confirming.value = true
    if (confirmTimer) clearTimeout(confirmTimer)
    confirmTimer = setTimeout(() => { confirming.value = false }, 3000)
    return
  }
  undoBuf = text.value
  text.value = ''
  confirming.value = false
  undoable.value = true
  persist()
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => { undoable.value = false }, 8000)
}

function undo() {
  text.value = undoBuf
  undoable.value = false
  persist()
}

onMounted(load)
onUnmounted(() => {
  if (timer) clearTimeout(timer)
  if (confirmTimer) clearTimeout(confirmTimer)
  persist()
})
</script>

<style scoped>
.scratch { display: flex; flex-direction: column; height: 100%; }
.scratch-ta {
  flex: 1 1 auto;
  min-height: 30vh;
  width: 100%;
  resize: vertical;
  border: 1px solid var(--glass-border);
  border-radius: 10px;
  background: var(--input, rgba(255, 255, 255, .9));
  color: var(--fg);
  padding: 10px 12px;
  font: inherit;
  font-size: 13.5px;
  line-height: 1.7;
  outline: none;
  transition: border-color .2s;
  /* 固定区域内部滚动，别把整页撑长 */
  overflow-y: auto;
}
.scratch-ta:focus { border-color: var(--primary); }
.scratch-ta::placeholder { color: var(--muted); }

.scratch-foot { display: flex; align-items: center; gap: 10px; margin-top: 8px; }
.scratch-foot .grow { flex: 1; }
.scratch-foot .words { font-size: 11.5px; color: var(--muted); font-variant-numeric: tabular-nums; }
.scratch-foot .link {
  border: none; background: transparent; padding: 0; cursor: pointer;
  font: inherit; font-size: 11.5px; color: var(--primary); text-decoration: underline dotted;
}
.scratch-foot .link.danger { color: var(--red); }
</style>

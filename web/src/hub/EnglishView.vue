<template>
  <!-- ① 单词复习：照日记里的格式（单词 | 中文 | 批改），只读日记 -->
  <div class="card">
    <div class="card-head">
      <span>单词复习</span>
      <span class="tag">{{ diaryTitle || (diaryDate + ' 暂无') }}</span>
    </div>
    <div v-if="!diaryItems.length" class="empty">
      今天日记里还没有单词复习表<br>
      <span style="font-size:11.5px">hermes 每天 08:30 往日记的 `<!-- word-review -->` 段填</span>
    </div>
    <template v-else>
      <div class="dw-filter">
        <button class="dw-chip" :class="{ active: dwFilter === 'all' }" @click="dwFilter = 'all'">全部 {{ diaryCounts.all }}</button>
        <button class="dw-chip bad" :class="{ active: dwFilter === 'bad' }" @click="dwFilter = 'bad'">错 {{ diaryCounts.bad }}</button>
        <button class="dw-chip" :class="{ active: dwFilter === 'blank' }" @click="dwFilter = 'blank'">未批 {{ diaryCounts.blank }}</button>
        <button class="dw-chip ok" :class="{ active: dwFilter === 'ok' }" @click="dwFilter = 'ok'">对 {{ diaryCounts.ok }}</button>
      </div>
      <div class="dw-wrap scroll-area" style="max-height:44vh">
        <table class="dw-table">
          <thead><tr><th>单词</th><th>中文</th><th class="dw-mark">批改</th></tr></thead>
          <tbody>
            <tr v-for="(w, i) in diaryShown" :key="i" :class="{ bad: w.mark.includes('❌'), ok: w.mark.includes('✅') }">
              <td class="dw-word">{{ w.word }}</td>
              <td class="dw-cn">{{ w.cn }}</td>
              <td class="dw-mark">{{ w.mark || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="scroll-hint">只读日记（中枢从不写日记）· 批改口径：`❌` 错 / 留空 = 对 / `？` 不会</div>
    </template>
  </div>

  <!-- ② 错词新卷：今天该重考的词，向下排列 -->
  <div class="card">
    <div class="card-head">
      <span>错词新卷</span>
      <span class="tag">{{ wrongDue }} 个该重考 / 共 {{ wrongTotal }}</span>
    </div>
    <div v-if="!wrongItems.length" class="empty">错词本是空的 🎉</div>
    <div v-else class="scroll-area" style="max-height:40vh">
      <div v-for="(it, i) in wrongItems" :key="i" class="en-wrong" :class="{ due: it.due }">
        <span class="en-wrong-word">{{ it.word }}</span>
        <span class="en-wrong-meta">
          连对 <b>{{ it.streak }}</b>/3 · 错 <b>{{ it.wrong }}</b> 次
          <template v-if="it.due"> · <em>今天该考</em></template>
          <template v-else> · 下次 {{ it.next }}</template>
        </span>
        <span class="en-wrong-progress">{{ bar(it.streak) }}</span>
      </div>
    </div>
    <div class="scroll-hint">来自 `英语/单词错词本.md`（hermes 每天 08:30 更新）· 连对 3 次自动消除</div>
  </div>

  <!-- ③ 今日翻译 -->
  <div class="card">
    <div class="card-head">
      <span>翻译安排</span>
      <span class="tag">{{ trans.length ? trans[0].date + ' 最近' : '暂无' }}</span>
    </div>
    <div v-if="!trans.length" class="empty">还没找到翻译作业<br><span style="font-size:11.5px">放一份到 `depot/homework/英语/英语翻译/` 即可</span></div>
    <template v-else>
      <div class="en-trans-tabs">
        <button
          v-for="(t, i) in trans"
          :key="t.name"
          class="en-trans-tab"
          :class="{ active: curTrans === i }"
          @click="curTrans = i"
        >{{ t.date || t.name }}</button>
      </div>
      <div v-if="trans[curTrans]" class="en-trans-body">
        <div v-if="trans[curTrans].images.length" class="en-trans-imgs">
          <figure v-for="img in trans[curTrans].images" :key="img" class="en-trans-img">
            <img :src="imgUrl(img)" loading="lazy" :alt="img" @click="zoom = imgUrl(img)">
          </figure>
        </div>
        <pre v-else class="en-trans-text">{{ trans[curTrans].text }}</pre>
      </div>
    </template>
  </div>

  <div v-if="zoom" class="en-zoom" @click="zoom = ''">
    <img :src="zoom" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { apiHub, showToast, reviewDone } from './hubStore'

defineOptions({ name: 'EnglishView' })

const words = ref<any[]>([])
const diaryItems = ref<any[]>([])
const diaryCounts = ref<any>({ all: 0, ok: 0, bad: 0, blank: 0 })
const diaryDate = ref('')
const diaryTitle = ref('')
const dwFilter = ref<'all' | 'bad' | 'blank' | 'ok'>('all')
const wrongItems = ref<any[]>([])
const wrongTotal = ref(0)
const wrongDue = ref(0)
const trans = ref<any[]>([])
const curTrans = ref(0)
const zoom = ref('')

const wordsDone = computed(() => words.value.filter((w: any) => w.ext && w.ext.done).length)

/** 按筛选过滤日记单词；「全部」时把「错」的排前面（那是今天该重点看的）。 */
const diaryShown = computed(() => {
  const all = diaryItems.value
  if (dwFilter.value === 'bad') return all.filter((w: any) => String(w.mark).includes('❌'))
  if (dwFilter.value === 'ok') return all.filter((w: any) => String(w.mark).includes('✅'))
  if (dwFilter.value === 'blank') return all.filter((w: any) => !String(w.mark).trim())
  const bad = all.filter((w: any) => String(w.mark).includes('❌'))
  const rest = all.filter((w: any) => !String(w.mark).includes('❌'))
  return [...bad, ...rest]
})

/** 连对进度：用实心/空心圆点，比错词本里的 `░░░` 在各种字体下都稳。 */
function bar(streak: number): string {
  const n = Math.max(0, Math.min(3, Number(streak) || 0))
  return '●'.repeat(n) + '○'.repeat(3 - n)
}

/** Obsidian 的 `![[xxx.png]]` → 走 `/img/` 静态服务（服务端已有这个路由）。 */
function imgUrl(name: string): string {
  return '/img/' + encodeURI(name)
}

async function load() {
  try {
    const j: any = await apiHub('/english')
    words.value = j.words_today || []
    const dw = j.diary || {}
    diaryItems.value = dw.items || []
    diaryCounts.value = dw.counts || { all: 0, ok: 0, bad: 0, blank: 0 }
    diaryDate.value = dw.date || ''
    diaryTitle.value = dw.title || ''
    wrongItems.value = (j.wrong && j.wrong.items) || []
    wrongTotal.value = (j.wrong && j.wrong.counts && j.wrong.counts.total) || 0
    wrongDue.value = (j.wrong && j.wrong.counts && j.wrong.counts.due) || 0
    trans.value = (j.translation && j.translation.items) || []
  } catch (e: any) {
    showToast('读英语数据失败：' + (e && e.message ? e.message : ''))
  }
}

/** 判断正误：复用复习页那条链路（写回复习单，hermes 结算账本）。 */
async function judge(w: any, correct: boolean) {
  await reviewDone(w.concept, 'word', correct)
  if (w.ext) w.ext.done = true
  await load()
}

onMounted(load)
</script>

<style scoped>
.en-word {
  display: flex; align-items: center; gap: 9px;
  padding: 7px 0; border-bottom: 1px dashed rgba(37, 74, 52, .08);
}
.en-word:last-child { border-bottom: none; }
.en-word-text { flex: 1; font-size: 14px; font-weight: 500; }
.en-word.done .en-word-text { color: var(--muted); text-decoration: line-through; opacity: .65; }
.en-btn {
  flex-shrink: 0; width: 30px; height: 30px; border-radius: 8px; cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  font-size: 13px; transition: all .15s; font-family: inherit;
}
.en-btn.miss { border: 1px solid rgba(180, 84, 60, .22); background: rgba(180, 84, 60, .05); color: #b4543c; }
.en-btn.miss:hover { background: rgba(180, 84, 60, .15); }
.en-btn.done { border: 1px solid rgba(37, 74, 52, .16); background: rgba(37, 74, 52, .05); color: var(--muted); }
.en-btn.done:hover { color: var(--primary); border-color: var(--primary); }
.en-btn:active { transform: scale(.9); }

.en-wrong {
  display: flex; align-items: baseline; gap: 10px;
  padding: 5px 0; border-bottom: 1px dashed rgba(37, 74, 52, .07);
  font-size: 13px;
}
.en-wrong:last-child { border-bottom: none; }
.en-wrong.due { background: rgba(192, 85, 63, .045); }
.en-wrong-word { flex-shrink: 0; min-width: 108px; font-weight: 600; }
.en-wrong-meta { flex: 1; color: var(--muted); font-size: 11.5px; }
.en-wrong-meta b { color: var(--fg); }
.en-wrong-meta em { color: var(--red); font-style: normal; font-weight: 600; }
.en-wrong-progress { font-family: monospace; color: var(--muted); font-size: 11px; }

.en-trans-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
.en-trans-tab {
  border: 1px solid rgba(37, 74, 52, .18); background: rgba(255, 255, 255, .6);
  border-radius: 999px; cursor: pointer; padding: 3px 10px;
  font-family: inherit; font-size: 12px; color: var(--fg); transition: all .15s;
}
.en-trans-tab.active { background: var(--primary); border-color: var(--primary); color: #fff; }
.en-trans-imgs { display: grid; gap: 8px; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); }
.en-trans-img { margin: 0; border-radius: 8px; overflow: hidden; border: 1px solid rgba(37, 74, 52, .1); cursor: zoom-in; }
.en-trans-img img { display: block; width: 100%; }
.en-trans-text { white-space: pre-wrap; font-size: 12.5px; line-height: 1.6; margin: 0; }

.en-zoom {
  position: fixed; inset: 0; z-index: 60; display: flex; align-items: center; justify-content: center;
  background: rgba(12, 20, 16, .82);
}
.en-zoom img { max-width: 92vw; max-height: 90vh; border-radius: 8px; background: #fff; }

.scroll-hint { margin-top: 8px; font-size: 11px; color: var(--muted); text-align: center; line-height: 1.5; }

/* 单词复习表：照日记里的「单词 | 中文 | 批改」 */
.dw-filter { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
.dw-chip {
  border: 1px solid rgba(37, 74, 52, .18); background: rgba(255, 255, 255, .6);
  border-radius: 999px; cursor: pointer; padding: 3px 11px;
  font-family: inherit; font-size: 12px; color: var(--fg); transition: all .15s;
}
.dw-chip.active { background: var(--primary); border-color: var(--primary); color: #fff; }
.dw-chip.bad.active { background: #b4543c; border-color: #b4543c; }
.dw-chip.ok.active { background: var(--primary); border-color: var(--primary); }

.dw-wrap { overflow-y: auto; }
.dw-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.dw-table th {
  position: sticky; top: 0; background: var(--bg-soft, #f6faf2);
  text-align: left; font-weight: 600; font-size: 11.5px; color: var(--muted);
  padding: 5px 8px; border-bottom: 1px solid rgba(37, 74, 52, .12);
}
.dw-table td { padding: 4px 8px; border-bottom: 1px dashed rgba(37, 74, 52, .07); }
.dw-table tr.bad { background: rgba(180, 84, 60, .05); }
.dw-word { font-weight: 500; }
.dw-cn { color: var(--muted); }
.dw-mark { width: 48px; text-align: center; font-size: 13px; }
</style>

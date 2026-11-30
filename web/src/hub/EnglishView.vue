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

  <!-- ② 错词新卷：样式同单词复习（单词 | 中文 | 正误），中文和正误留白给主人填 -->
  <div class="card">
    <div class="card-head">
      <span>错词新卷</span>
      <span class="head-right">
        <button class="grade-btn" :disabled="grading || !filledCount" @click="doGrade">
          {{ grading ? '判卷中…' : `一键判卷（${filledCount} 个已填）` }}
        </button>
        <button class="grade-btn ghost" title="错的排最前、没做的中间、做对的沉底" @click="resort">
          重新排词
        </button>
        <span class="tag">{{ wrongDue }} 个该重考 / 共 {{ wrongTotal }}</span>
      </span>
    </div>
    <div v-if="!wrongItems.length" class="empty">错词本是空的 🎉</div>
    <template v-else>
      <div class="dw-filter">
        <button class="dw-chip" :class="{ active: wFilter === 'due' }" @click="wFilter = 'due'">该重考 {{ wrongDue }}</button>
        <button class="dw-chip" :class="{ active: wFilter === 'all' }" @click="wFilter = 'all'">全部 {{ wrongTotal }}</button>
        <button class="dw-chip ok" :class="{ active: wFilter === 'done' }" @click="wFilter = 'done'">已练 {{ practicedCount }}</button>
      </div>
      <div class="dw-wrap scroll-area" style="max-height:44vh">
        <table class="dw-table">
          <thead><tr><th>单词</th><th>中文</th><th class="dw-mark">正误</th></tr></thead>
          <tbody>
            <tr v-for="(w, i) in wrongShown" :key="w.word + i" :class="{ bad: practice[w.word] && practice[w.word].ok === false, ok: practice[w.word] && practice[w.word].ok === true }">
              <td class="dw-word">{{ w.word }}</td>
              <td class="dw-cn">
                <div v-if="practice[w.word] && practice[w.word].ok === false && practice[w.word].right" class="dw-right">
                  正确：{{ practice[w.word].right }}
                </div>
                <input
                  class="dw-input wrong-input"
                  :data-idx="i"
                  :value="practice[w.word] ? practice[w.word].cn : ''"
                  placeholder="填中文…"
                  @keydown.enter.prevent="onEnter(w.word, ($event.target as HTMLInputElement).value, i)"
                  @change="saveCn(w.word, ($event.target as HTMLInputElement).value)"
                >
              </td>
              <td class="dw-mark">
                <button class="dw-judge miss" :class="{ on: practice[w.word] && practice[w.word].ok === false }" @click="judgeWord(w.word, false)">✗</button>
                <button class="dw-judge done" :class="{ on: practice[w.word] && practice[w.word].ok === true }" @click="judgeWord(w.word, true)">✓</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="scroll-hint">只在学习中枢里练 · 填的中文与正误存本机（`word_practice.json`），不改 Obsidian 的错词本</div>
    </template>
  </div>

  <!-- ③ 翻译安排：一个跳转按钮就够了（2026-11-30 主人：「给个跳转的按钮就行」） -->
  <div class="card">
    <div class="card-head">
      <span>翻译安排</span>
      <span class="tag">{{ trans.length ? trans[0].date + ' 最近' : '暂无' }}</span>
    </div>
    <div v-if="!trans.length" class="empty">
      还没找到翻译作业<br><span style="font-size:11.5px">放一份到 `depot/homework/英语/英语翻译/` 即可</span>
    </div>
    <div v-else class="trans-list">
      <a
        v-for="t in trans"
        :key="t.name"
        class="trans-link"
        :href="obsidianUrl(t)"
        @click.prevent="openInObsidian(t)"
      >
        <span class="trans-ico">↗</span>
        <span class="trans-date">{{ t.date || t.name }}</span>
        <span class="trans-name">{{ t.name }}</span>
        <span v-if="t.images && t.images.length" class="trans-imgs">{{ t.images.length }} 张图</span>
      </a>
    </div>
    <div class="scroll-hint">点条目在 Obsidian 里打开那篇翻译 · vault `depot-homework`</div>
  </div>

  <div v-if="zoom" class="en-zoom" @click="zoom = ''">
    <img :src="zoom" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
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
const practice = ref<Record<string, any>>({})
const wFilter = ref<'due' | 'all' | 'done'>('due')
const grading = ref(false)

/** 填了中文（且不是占位）的词数 —— 一键判卷只判这些。 */
const filledCount = computed(() =>
  Object.values(practice.value || {}).filter((r: any) => String(r && r.cn || '').trim()).length)
const trans = ref<any[]>([])
const curTrans = ref(0)
const zoom = ref('')
const brokenImgs = reactive<Record<string, boolean>>({})

const wordsDone = computed(() => words.value.filter((w: any) => w.ext && w.ext.done).length)

/** 按筛选过滤日记单词；「全部」时把「错」的排前面（那是今天该重点看的）。 */
const practicedCount = computed(() => Object.keys(practice.value || {}).length)

/** 错词筛选：该重考 / 全部 / 已练。 */
const wrongShown = computed(() => {
  const all = wrongItems.value
  if (wFilter.value === 'all') return all
  if (wFilter.value === 'done') return all.filter((w: any) => practice.value[w.word])
  return all.filter((w: any) => w.due)
})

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
  // 翻译作业的图片在 `depot/homework/英语/英语翻译/`，不在 vault 里 ——
  // `/img/` 只服务 vault，所以走专门的 `/api/hub/trans-img/`。
  return '/api/hub/trans-img/' + encodeURIComponent(name)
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
    practice.value = j.practice || {}
    trans.value = (j.translation && j.translation.items) || []
  } catch (e: any) {
    showToast('读英语数据失败：' + (e && e.message ? e.message : ''))
  }
}

/** 拼 Obsidian 的跳转 URI：vault 名 + vault 内相对路径。 */
function obsidianUrl(t: any): string {
  const v = encodeURIComponent(String(t.vault || ''))
  const f = encodeURIComponent(String(t.rel || t.name || ''))
  return `obsidian://open?vault=${v}&file=${f}`
}

/** 点按钮 → 交给系统协议处理器打开 Obsidian。 */
function openInObsidian(t: any) {
  const url = obsidianUrl(t)
  try {
    window.location.href = url
    showToast('正在 Obsidian 里打开…')
  } catch (e) {
    showToast('没打开：' + url)
  }
}

/** 重新排词：错的排最前 → 没做的 → 做对的。纯前端重排，不改任何数据。
 *  主人批完一批后点它，剩下的空白词就集中到上面来了。 */
function resort() {
  const rank = (w: any) => {
    const r = practice.value[w.word]
    if (r && r.ok === false) return 0      // 错的最优先
    if (!r || (!r.ok && !r.cn)) return 1   // 完全没动
    if (r.ok === true) return 3            // 做对了沉底
    return 2                               // 填了但没判
  }
  wrongItems.value = [...wrongItems.value].sort((a: any, b: any) => {
    const d = rank(a) - rank(b)
    return d !== 0 ? d : 0
  })
  showToast('已重排：错的在上，做对的沉底')
}

/** 回车：先把这一格存下来，再跳到下一行（最后一格就收键盘）。
 *  不先存就跳，`change` 事件虽然也会触发，但顺序取决于浏览器 —— 显式存一下更稳。 */
async function onEnter(word: string, val: string, i: number) {
  await saveCn(word, val)
  const inputs = document.querySelectorAll<HTMLInputElement>('.wrong-input')
  const next = inputs[i + 1]
  if (next) next.focus()
  else (document.activeElement as HTMLElement | null)?.blur()
}

/** 一键判卷：把填了中文的词交给服务端调 DeepSeek 判对错。 */
async function doGrade() {
  if (grading.value) return
  grading.value = true
  try {
    const j: any = await apiHub('/english/grade', { method: 'POST', body: '{}' })
    if (j && j.ok) {
      showToast(`判完：对 ${j.correct} / 错 ${j.wrong}${j.skipped ? `，跳过 ${j.skipped} 个没填` : ''}`)
      await load()
    } else if (j && j.reason === 'nothing_to_grade') {
      showToast('先给几个词填上中文再判')
    } else {
      showToast('判卷没成功：' + ((j && (j.detail || (j.errors || [])[0])) || '服务端拒绝了'))
    }
  } catch (e: any) {
    showToast('判卷失败：' + (e && e.message ? e.message : ''))
  } finally {
    grading.value = false
  }
}

/** 存中文（只写中枢本地，不改 Obsidian）。 */
async function saveCn(word: string, cn: string) {
  try {
    await apiHub('/english/practice', {
      method: 'POST',
      body: JSON.stringify({ word, cn }),
    })
    const rec = practice.value[word] || (practice.value[word] = {})
    rec.cn = cn
  } catch (e) { /* 静默：填字失败不该弹一堆 toast */ }
}

/** 标正误（同样只存本地）。 */
async function judgeWord(word: string, ok: boolean) {
  try {
    await apiHub('/english/practice', {
      method: 'POST',
      body: JSON.stringify({ word, ok }),
    })
    const rec = practice.value[word] || (practice.value[word] = {})
    rec.ok = ok
  } catch (e: any) {
    showToast('没记上：' + (e && e.message ? e.message : ''))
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
.en-trans-imgs {
  display: grid; gap: 10px;
  /* 翻译是手写拍照，横版居多：给宽一点的格子，别缩到看不清 */
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
}
.en-trans-img {
  margin: 0; border-radius: 8px; overflow: hidden;
  border: 1px solid rgba(37, 74, 52, .1); cursor: zoom-in;
  /* 固定比例：图片没加载出来时格子也不会被 alt 长文件名撑成一条 */
  aspect-ratio: 4 / 3;
  background: rgba(37, 74, 52, .03);
  display: flex; align-items: center; justify-content: center;
}
.en-trans-img img {
  display: block; width: 100%; height: 100%;
  object-fit: contain;      /* 翻译图要看全，不裁 */
  background: #fff;
}
.en-trans-img.broken { cursor: default; }
.en-trans-broken {
  font-size: 11.5px; color: var(--muted); text-align: center; line-height: 1.6; padding: 10px;
}
.en-trans-broken span { font-size: 10px; opacity: .7; word-break: break-all; }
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

/* 错词练习：中文输入框 + 正误小按钮 */
.dw-input {
  width: 100%; border: 1px solid transparent; background: transparent;
  border-radius: 6px; padding: 3px 6px; font-family: inherit; font-size: 13px;
  color: var(--fg);
}
.dw-input:hover { border-color: rgba(37, 74, 52, .14); background: rgba(255, 255, 255, .6); }
.dw-input:focus { outline: none; border-color: var(--primary); background: #fff; }
.dw-judge {
  width: 24px; height: 24px; border-radius: 6px; cursor: pointer;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 12px; font-family: inherit; transition: all .15s;
  border: 1px solid rgba(37, 74, 52, .16); background: transparent; color: var(--muted);
  margin: 0 2px;
}
.dw-judge.miss:hover, .dw-judge.miss.on { border-color: #b4543c; color: #fff; background: #b4543c; }
.dw-judge.done:hover, .dw-judge.done.on { border-color: var(--primary); color: #fff; background: var(--primary); }
.dw-table td.dw-mark { width: 72px; text-align: center; white-space: nowrap; }

/* 翻译安排：一行一篇的跳转按钮 */
.trans-list { display: flex; flex-direction: column; gap: 6px; }
.trans-link {
  display: flex; align-items: center; gap: 9px;
  padding: 9px 11px; border-radius: 9px;
  border: 1px solid rgba(37, 74, 52, .12); background: rgba(255, 255, 255, .55);
  text-decoration: none; color: var(--fg); transition: all .15s;
}
.trans-link:hover { border-color: var(--primary); background: rgba(63, 145, 96, .07); }
.trans-ico {
  flex-shrink: 0; width: 22px; height: 22px; border-radius: 6px;
  display: flex; align-items: center; justify-content: center;
  background: rgba(63, 145, 96, .12); color: var(--primary); font-size: 12px;
}
.trans-date { flex-shrink: 0; font-weight: 600; font-size: 13px; min-width: 96px; }
.trans-name { flex: 1; color: var(--muted); font-size: 12px; }
.trans-imgs { flex-shrink: 0; font-size: 10.5px; color: var(--muted); }

.head-right { display: inline-flex; align-items: center; gap: 10px; }
.grade-btn {
  border: 1px solid var(--primary); background: var(--primary); color: #fff;
  border-radius: 999px; cursor: pointer; padding: 4px 13px;
  font-family: inherit; font-size: 12px; transition: all .15s;
}
.grade-btn:hover:not(:disabled) { filter: brightness(1.06); }
.grade-btn:disabled { opacity: .45; cursor: default; border-color: rgba(37, 74, 52, .2); background: transparent; color: var(--muted); }

.dw-right {
  font-size: 11px; color: #b4543c; line-height: 1.4;
  margin-bottom: 2px; padding-left: 6px;
  border-left: 2px solid rgba(180, 84, 60, .45);
}
.grade-btn.ghost {
  background: transparent; color: var(--primary);
  border-color: rgba(63, 145, 96, .35);
}
.grade-btn.ghost:hover { background: rgba(63, 145, 96, .1); }
</style>

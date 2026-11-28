<template>
  <div class="review">
    <div class="surface">
      <div class="cell" v-for="(s, i) in stats" :key="i">
        <div class="v" :class="s.cls">{{ s.v }}<small>{{ s.u }}</small></div>
        <div class="k">{{ s.k }}</div>
      </div>
    </div>

    <!-- 2026-11-25 主人要求：「复习里的内容区分一下，每个部分单独一个区域」。
         2026-11-26 追加：「把『知识点挖空』和『错题复测』调换一下位置」→ 挖空提到最上（全宽），
         错题复测降到第二行与草稿纸并排。
         五个区域互不混：
           ① 知识点挖空（知识点本.json）
           ② 错题复测（hermes 的 mistake_concepts 账本）＋ 草稿纸
           ③ 考研错题（复习单 ext 段，账在考研/错题本.md）
           ④ 英语单词（复习单 ext 段，账在 word_errors.json）
           ⑤ 学习中（还没到期的知识点）
         每张卡都**固定高度 + 内部滚动**（2026-11-15 主人要求），整页不会跟着长长。 -->

    <!-- ① 知识点挖空（全宽，最先看到） -->
    <div v-if="kbItems.length" class="card">
      <div class="card-head sticky">
        <span>知识点挖空</span>
        <span class="tag">{{ kbItems.length }} 条</span>
      </div>
      <div class="scroll-area" :style="{ maxHeight: '42vh' }">
        <HubRevItem v-for="(r, i) in kbItems" :key="itemKey(r)" :item="r" @update:answer="(v: string) => (r.answer = v)" />
      </div>
      <div class="scroll-hint">按记忆强度排（间隔 3 → 7 → 15 → 30 天）· 没记住就点 ✗</div>
    </div>

    <!-- ② 草稿纸 ＋ 错题复测并排；没有复测时草稿纸独占整行 -->
    <div class="rev-cols" :class="{ 'one-col': !retestItems.length }">
      <ReviewScratch class="rev-scratch" />

      <div v-if="retestItems.length" class="card">
        <div class="card-head sticky">
          <span>错题复测</span>
          <span class="tag">{{ retestItems.length }} 条</span>
        </div>
        <div class="scroll-area" :style="{ maxHeight: '42vh' }">
          <HubRevItem v-for="(r, i) in retestItems" :key="itemKey(r)" :item="r" @update:answer="(v: string) => (r.answer = v)" />
        </div>
        <div class="scroll-hint">答对连对 +1（满 3 次毕业）· 没记住连对清零，3 天后再来</div>
      </div>
    </div>

    <!-- ③ 考研错题 ＋ ④ 英语单词：同属复习单 ext 段，但两科分开列 -->
    <div v-if="kaoyanItems.length || wordItems.length" class="rev-cols two-col">
      <div v-if="kaoyanItems.length" class="card">
        <div class="card-head sticky">
          <span>考研错题</span>
          <span class="tag">{{ kaoyanItems.length }} 条</span>
        </div>
        <div class="scroll-area" :style="{ maxHeight: '34vh' }">
          <HubRevItem v-for="(r, i) in kaoyanItems" :key="itemKey(r)" :item="r" @update:answer="(v: string) => (r.answer = v)" />
        </div>
        <div class="scroll-hint">连对满 3 次自动在错题本划掉 · 打勾后 30 分钟内结算</div>
      </div>

      <div v-if="wordItems.length" class="card">
        <div class="card-head sticky">
          <span>英语单词</span>
          <span class="tag">{{ wordItems.length }} 个</span>
        </div>
        <div class="scroll-area" :style="{ maxHeight: '34vh' }">
          <HubRevItem v-for="(r, i) in wordItems" :key="itemKey(r)" :item="r" @update:answer="(v: string) => (r.answer = v)" />
        </div>
        <div class="scroll-hint">连对 3 次消除 · 没记住的次日必复测</div>
      </div>
    </div>

    <!-- ⑤ 学习中（还没到期的知识点） -->
    <div v-if="activeItems.length" class="card">
      <div class="card-head sticky">
        <span>学习中</span>
        <span class="tag">{{ activeItems.length }}</span>
      </div>
      <div class="scroll-area" :style="{ maxHeight: '30vh' }">
        <HubRevItem v-for="(r, i) in activeItems" :key="itemKey(r)" :item="r" @update:answer="(v: string) => (r.answer = v)" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import HubRevItem from './HubRevItem.vue'
import ReviewScratch from './ReviewScratch.vue'
import { hubState, reviewStatsView } from './hubStore'

defineOptions({ name: 'ReviewView' })

const stats = computed(() => reviewStatsView())

const due = computed<any[]>(() => (hubState.review && hubState.review.due) || [])
const activeItems = computed<any[]>(() => (hubState.review && hubState.review.active_items) || [])

// 到期清单按来源拆开（后端 `due` 里本来就把错题复测排在前面，靠 kind 分）
const retestItems = computed<any[]>(() => due.value.filter((x: any) => x.kind === 'retest'))
/** 列表 key：不要用数组索引。
   删掉首条或重排时，索引 key 会让 Vue 复用错位的实例 ——
   编辑态/展开态/草稿会串到另一道题上（2026-11-28 评审 P2-2）。 */
function itemKey(r: any): string {
  return String(r?.kind || '') + '|' + String(r?.concept || '').slice(0, 64)
}

const kbItems = computed<any[]>(() => due.value.filter((x: any) => x.kind !== 'retest'))

// ext 段逐条（考研错题 / 英语单词），同样按 kind 拆成两张卡
const extItems = computed<any[]>(() => (hubState.review && (hubState.review as any).ext_items) || [])
const kaoyanItems = computed<any[]>(() =>
  extItems.value.filter((x: any) => x.kind === 'kaoyan' && !(x.ext && x.ext.done)))
const wordItems = computed<any[]>(() =>
  extItems.value.filter((x: any) => x.kind === 'word' && !(x.ext && x.ext.done)))
</script>

<style scoped>
.review { display: flex; flex-direction: column; gap: var(--sp-4, 16px); }
/* 两栏（宽屏等高；窄屏堆叠） */
.rev-cols { display: grid; gap: var(--sp-4, 16px); grid-template-columns: minmax(0, .85fr) minmax(0, 1.15fr); align-items: stretch; }
.rev-cols.one-col { grid-template-columns: 1fr; }
.rev-cols.two-col { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
.rev-cols > .card { height: 100%; }
@media (max-width: 900px) {
  .rev-cols, .rev-cols.two-col { grid-template-columns: 1fr; }
  .rev-cols:not(.one-col) .rev-scratch { order: 2; }
  .rev-cols:not(.one-col) > .card { order: 1; }
}
.sticky { position: sticky; top: 0; z-index: 1; }
/* 内部滚动容器：只滚这里，页面其它部分不动。
   overscroll-behavior 防止滚到底时把整页一起带走（移动端尤其明显）。 */
.scroll-area {
  overflow-y: auto;
  overscroll-behavior: contain;
  -webkit-overflow-scrolling: touch;
  padding-right: 2px;
}

.scroll-hint {
  margin-top: var(--sp-2, 8px);
  font-size: var(--fs-xs, 11px);
  color: var(--c-fg-faint, #6f8a80);
  text-align: center;
}
</style>

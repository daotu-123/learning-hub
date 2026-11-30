<template>
  <!-- 每份计划一张卡，点标题展开/折叠（2026-11-30 主人要求「像复习一样单独列框」） -->
  <div v-if="loading && !docs.length" class="card"><div class="empty">读取计划中…</div></div>

  <div v-else-if="!docs.length" class="card">
    <div class="card-head"><span>Obsidian 计划</span></div>
    <div class="empty">
      没找到计划笔记<br>
      <span style="font-size:11.5px">放一份到 vault 的 <code>Template/计划/</code> 下即可自动出现</span>
    </div>
  </div>

  <div v-for="d in docs" :key="d.rel" class="card plan-card" :class="{ 'is-open': isOpen(d.rel) }">
    <button class="plan-head" @click="toggle(d.rel)">
      <span class="plan-caret">{{ isOpen(d.rel) ? '−' : '+' }}</span>
      <span class="plan-name">{{ d.name }}</span>
      <span v-if="d.total" class="plan-count">{{ d.done }}/{{ d.total }}</span>
      <span v-else class="plan-count zero">仅大纲</span>
      <span v-if="d.total" class="plan-bar-mini">
        <i :style="{ width: d.total ? (d.done / d.total * 100) + '%' : '0%' }"></i>
      </span>
    </button>

    <div v-if="isOpen(d.rel)" class="plan-body">
      <div v-if="loadingDoc === d.rel" class="empty">读取中…</div>
      <template v-else-if="docsData[d.rel]">
        <section v-for="(sec, si) in docsData[d.rel].sections" :key="si" class="plan-sec">
          <h4 class="plan-sec-title">{{ sec.title || '未分组' }}</h4>
          <label
            v-for="t in sec.tasks"
            :key="t.line"
            class="plan-task"
            :class="{ done: t.done }"
            :style="{ paddingLeft: (t.level * 16 + 2) + 'px' }"
          >
            <input type="checkbox" :checked="t.done" @change="onToggle(d.rel, t)">
            <span class="plan-task-text">{{ plain(t.text) }}</span>
          </label>
        </section>

        <!-- 没有 `- [ ]` 的文档：给标题大纲 -->
        <div v-if="!docsData[d.rel].sections.length" class="plan-outline">
          <div v-if="!docsData[d.rel].outline.length" class="empty">这份笔记里没有可勾选的任务</div>
          <div
            v-for="o in docsData[d.rel].outline"
            :key="o.line"
            class="plan-outline-item"
            :style="{ paddingLeft: ((o.level - 1) * 14) + 'px' }"
          >{{ o.title }}</div>
          <div class="scroll-hint">这份笔记没有 `- [ ]` 任务，先显示标题大纲 · 在 Obsidian 里加任务后这里就能勾</div>
        </div>

        <div v-if="docsData[d.rel].sections.length" class="scroll-hint">勾选直接写回 Obsidian 笔记本身 · 写前自动备份</div>
      </template>
    </div>
  </div>

  <div class="card">
    <div class="card-head"><span>计划进度（近 7 天）</span><span class="tag">日记 + 自建</span></div>
    <div class="plan-add">
      <input class="text-input" v-model="hubState.planNewName" placeholder="自建计划，如：每天单词 30 个" maxlength="40" @keydown.enter="onAdd">
      <button class="om-btn" @click="onAdd">添加</button>
    </div>
    <div v-if="!items.length" class="empty">近 7 天没有计划进度记录<br>可在上方添加自建计划，每天打卡跟进</div>
    <template v-else>
      <div class="plan-item" v-for="(it, i) in items" :key="i">
        <div class="plan-name">
          <span>{{ it.name }}<em v-if="it.custom" class="plan-mine">自建</em></span>
          <span class="p">{{ it.doneCount }}/{{ it.total }}{{ it.custom ? ' 天打卡' : ' 天有推进' }}{{ it.last && !it.custom ? ' · 最新：' + it.last.progress : '' }}</span>
        </div>
        <div class="plan-bar"><i :style="{ width: it.pct + '%' }"></i></div>
        <div class="plan-seq">
          <span
            v-for="(d, j) in it.days"
            :key="j"
            class="day"
            :class="{ hit: !!d.progress, tappable: it.custom && d.date === hubState.date }"
            :title="d.date"
            @click="it.custom && d.date === hubState.date ? onToggleDay(it, d) : undefined"
          ><b>{{ d.progress || '—' }}</b></span>
          <button v-if="it.custom" class="plan-del" title="删除计划" @click="onDelete(it)">×</button>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import {
  hubState, plansView, planAdd, planToggleDay, planDelete, showToast,
  planDocState, loadPlanDocs, pickPlanDoc, togglePlanTask,
} from './hubStore'

defineOptions({ name: 'PlansView' })

const items = computed(() => plansView())

/* ---- Obsidian 计划：每份一张卡，点标题展开 ---- */
const docs = computed(() => planDocState.docs)
const loading = computed(() => planDocState.loading)

const openSet = reactive<Record<string, boolean>>({})
const docsData = reactive<Record<string, any>>({})
const loadingDoc = ref('')

function isOpen(rel: string) { return !!openSet[rel] }

async function toggle(rel: string) {
  openSet[rel] = !openSet[rel]
  if (!openSet[rel]) return
  if (docsData[rel]) return           // 已经读过，不重复拉
  loadingDoc.value = rel
  try {
    await pickPlanDoc(rel)            // store 里会写 planDocState.doc
    docsData[rel] = planDocState.doc
  } finally {
    loadingDoc.value = ''
  }
}

/** 去掉 `**加粗**`，任务正文按纯文本显示（不渲染 HTML）。 */
function plain(s: string): string {
  return String(s || '').replace(/\*\*/g, '').replace(/`/g, '')
}

function onToggle(rel: string, t: any) {
  const d = docsData[rel]
  if (!d) return
  // togglePlanTask 用的是 planDocState.cur，这里先把 cur 指到这张卡
  planDocState.cur = rel
  planDocState.doc = d
  togglePlanTask(t)
}

onMounted(async () => {
  await loadPlanDocs()
  // 默认展开第一份**有任务**的，不然进来一片折叠什么都看不见
  const first = docs.value.find((d: any) => d.total > 0)
  if (first) toggle(first.rel)
})

async function onAdd() {
  const name = hubState.planNewName.trim()
  if (!name) { showToast('先写个计划名'); return }
  await planAdd(name)
  hubState.planNewName = ''
}

function onToggleDay(it: any, d: any) { planToggleDay(it.id, d.date, !d.done) }
function onDelete(it: any) { planDelete(it.id) }
</script>

<style scoped>
.plan-card { padding-bottom: 10px; }
.plan-head {
  width: 100%; display: flex; align-items: center; gap: 9px;
  background: none; border: none; cursor: pointer; padding: 2px 0 0;
  font-family: inherit; text-align: left; color: inherit;
}
.plan-caret {
  flex-shrink: 0; width: 18px; height: 18px; border-radius: 6px;
  display: flex; align-items: center; justify-content: center;
  background: rgba(63, 145, 96, .1); color: var(--primary);
  font-size: 14px; line-height: 1; font-weight: 600;
}
.plan-head .plan-name { font-weight: 600; font-size: 14.5px; }
.plan-count {
  font-size: 11px; padding: 1px 7px; border-radius: 999px;
  background: rgba(63, 145, 96, .12); color: var(--primary); font-weight: 500;
}
.plan-count.zero { background: rgba(37, 74, 52, .07); color: var(--muted); }
.plan-bar-mini {
  flex: 1; min-width: 60px; max-width: 160px; height: 4px;
  background: rgba(37, 74, 52, .1); border-radius: 999px; overflow: hidden;
}
.plan-bar-mini i {
  display: block; height: 100%; background: var(--primary);
  border-radius: 999px; transition: width .3s ease;
}

.plan-body { margin-top: 10px; }
.plan-sec + .plan-sec { margin-top: 12px; }
.plan-sec-title {
  margin: 0 0 5px; font-size: 12.5px; font-weight: 600; color: var(--muted);
  border-left: 3px solid var(--primary); padding-left: 7px;
}
.plan-task {
  display: flex; align-items: flex-start; gap: 8px;
  padding: 3px 0; font-size: 13px; line-height: 1.55; cursor: pointer;
  border-radius: 6px;
}
.plan-task:hover { background: rgba(63, 145, 96, .06); }
.plan-task input { margin-top: 3px; accent-color: var(--primary); cursor: pointer; flex-shrink: 0; }
.plan-task-text { flex: 1; }
.plan-task.done .plan-task-text { color: var(--muted); text-decoration: line-through; opacity: .7; }

.plan-outline { margin-top: 2px; }
.plan-outline-item {
  font-size: 12.5px; color: var(--fg); line-height: 1.7;
  border-left: 2px solid rgba(37, 74, 52, .12); padding: 1px 0 1px 8px;
  margin-bottom: 1px;
}
.scroll-hint {
  margin-top: 8px; font-size: 11px; color: var(--muted);
  text-align: center; line-height: 1.5;
}
</style>

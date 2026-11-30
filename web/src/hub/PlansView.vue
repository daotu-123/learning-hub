<template>
  <!-- Obsidian 计划（2026-11-30）：直接读 vault、勾选回写笔记 -->
  <div class="card plan-obs">
    <div class="card-head">
      <span>Obsidian 计划</span>
      <span class="tag">
        <template v-if="doc && doc.counts">{{ doc.counts.done }}/{{ doc.counts.total }} 已完成</template>
        <template v-else>—</template>
      </span>
    </div>

    <div v-if="!docs.length" class="empty">
      没找到计划笔记<br>
      <span style="font-size:11.5px">放一份到 vault 的 <code>Template/计划/</code> 下即可自动出现</span>
    </div>

    <template v-else>
      <div class="plan-chips">
        <button
          v-for="d in docs"
          :key="d.rel"
          class="plan-chip"
          :class="{ active: cur === d.rel, zero: !d.total }"
          :title="d.rel"
          @click="pick(d.rel)"
        >{{ d.name }}<em v-if="d.total">{{ d.open }}</em></button>
      </div>

      <div v-if="loading" class="empty">读取中…</div>
      <div v-else-if="doc" class="scroll-area plan-doc" style="max-height:46vh">
        <section v-for="(sec, si) in doc.sections" :key="si" class="plan-sec">
          <h4 class="plan-sec-title">{{ sec.title || '未分组' }}</h4>
          <label
            v-for="t in sec.tasks"
            :key="t.line"
            class="plan-task"
            :class="{ done: t.done }"
            :style="{ paddingLeft: (t.level * 14 + 2) + 'px' }"
          >
            <input type="checkbox" :checked="t.done" @change="onToggle(t)">
            <span class="plan-task-text">{{ plain(t.text) }}</span>
          </label>
        </section>
        <div v-if="!doc.sections.length" class="empty">这份笔记里没有可勾选的任务</div>
      </div>

      <div class="scroll-hint">勾选直接写回 Obsidian 笔记本身 · 写前自动备份</div>
    </template>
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
import { computed, onMounted } from 'vue'
import {
  hubState, plansView, planAdd, planToggleDay, planDelete, showToast,
  planDocState, loadPlanDocs, pickPlanDoc, togglePlanTask,
} from './hubStore'

defineOptions({ name: 'PlansView' })

const items = computed(() => plansView())

/* ---- Obsidian 计划 ---- */
const docs = computed(() => planDocState.docs)
const doc = computed(() => planDocState.doc)
const cur = computed(() => planDocState.cur)
const loading = computed(() => planDocState.loading)

/** 去掉 `**加粗**` 这类 markdown 记号，任务正文按纯文本显示（不渲染 HTML）。 */
function plain(s: string): string {
  return String(s || '').replace(/\*\*/g, '').replace(/`/g, '')
}

function pick(rel: string) { pickPlanDoc(rel) }
function onToggle(t: any) { togglePlanTask(t) }

onMounted(() => { loadPlanDocs() })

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
.plan-chips {
  display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px;
}
.plan-chip {
  border: 1px solid rgba(37, 74, 52, .18); background: rgba(255, 255, 255, .6);
  color: var(--fg); border-radius: 999px; cursor: pointer;
  padding: 4px 11px; font-family: inherit; font-size: 12px;
  display: inline-flex; align-items: center; gap: 6px; transition: all .15s;
}
.plan-chip em {
  font-style: normal; font-size: 10.5px; color: var(--primary);
  background: rgba(63, 145, 96, .12); border-radius: 999px; padding: 0 5px;
}
.plan-chip:hover { border-color: rgba(63, 145, 96, .45); }
.plan-chip.active { background: var(--primary); border-color: var(--primary); color: #fff; }
.plan-chip.active em { background: rgba(255, 255, 255, .28); color: #fff; }
.plan-chip.zero { opacity: .55; }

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

/* `.scroll-area` / `.scroll-hint` 原本是 ReviewView 的 **scoped** 样式，
   别的组件用同名 class 拿不到 —— 于是提示行直接压在任务上。
   这里补一份自己的。 */
.plan-doc { padding-bottom: 2px; }
.scroll-hint {
  margin-top: 8px;
  font-size: 11px;
  color: var(--muted);
  text-align: center;
  line-height: 1.5;
}
</style>

<template>
  <div>
    <div class="surface">
      <div class="cell" v-for="(s, i) in stats" :key="i">
        <div class="v" :class="s.cls">{{ s.v }}<small>{{ s.u }}</small></div>
        <div class="k">{{ s.k }}</div>
      </div>
    </div>
    <div class="grid cols-2">
      <!-- 左栏「今日任务」：高度交给右栏决定（见 hub.css .today-tasks），
           任务多了在卡片里滚动，卡片顶/底与右边两块对齐 -->
      <div class="today-col today-col-main">
        <div class="card today-tasks">
          <div class="card-head"><span>今日任务</span><span class="tag">{{ diaryDateText }}</span></div>
          <div v-if="!hubState.today || !hubState.today.diary" class="empty">
            今天还没有写日记<br><a href="obsidian://open?vault=self-improve" target="_blank">打开 Obsidian 写日记 →</a>
          </div>
          <ul v-else-if="hubState.tasks.length" class="task-list">
            <li
              v-for="t in hubState.tasks"
              :key="t.index"
              :class="{ done: t.done }"
              @click="onToggleTask(t)"
            >
              <span class="box"></span><span class="t">{{ t.title }}</span>
              <span v-if="t.score" class="sc">+{{ t.score }}</span>
            </li>
          </ul>
          <div v-else class="empty">暂无任务</div>
        </div>
      </div>
      <div class="today-col today-col-side">
        <div class="card" style="margin-bottom:14px">
          <div class="card-head"><span>复习到期</span><span class="tag">{{ dueTag }}</span></div>
          <div v-if="!dueList.length" class="empty">今日无到期复习 ✨</div>
          <HubRevItem v-for="(r, i) in dueList" :key="i" :item="r" />
        </div>
        <div class="card">
          <div class="card-head"><span>今日 DeepTutor</span></div>
          <template v-if="notes.length">
            <div v-for="(g, i) in notes" :key="i" style="margin-bottom:8px">
              <div style="font-size:12px;color:var(--muted);margin-bottom:4px">{{ g.kind }}</div>
              <div v-for="(it, j) in g.items" :key="j" style="font-size:13px">
                <a :href="obsidianFileUrl(it.path)" target="_blank">{{ it.name }}</a>
              </div>
            </div>
          </template>
          <div v-else class="empty">今日暂无 DeepTutor 产出</div>
        </div>
      </div>
    </div>
    <div class="card" style="margin-top:14px">
      <div class="card-head"><span>近 30 天打卡</span><span class="tag">完成任务数</span></div>
      <!-- 按真实日历排：上面一行是周一到周日，日期跟星期对得上，
           格子撑满卡片宽度（原来固定在 420px，剩下一大片空白） -->
      <div class="heat-head">
        <span v-for="w in WEEK_LABELS" :key="w">{{ w }}</span>
      </div>
      <div class="heat-grid">
        <div
          v-for="(d, i) in heatCells"
          :key="i"
          class="heat-cell"
          :class="d ? d.cls : 'blank'"
          :title="d ? d.tip : ''"
        >
          <span v-if="d" class="dnum">{{ d.date.slice(8) }}</span>
          <span v-if="d" class="tip">{{ d.tip }}</span>
        </div>
      </div>
      <div class="heat-legend">少 <span class="cell"></span><span class="cell l1"></span><span class="cell l2"></span><span class="cell l3"></span><span class="cell l4"></span> 多</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import HubRevItem from './HubRevItem.vue'
import { hubState, todayStatsView, todayNotesView, obsidianFileUrl, toggleTask, fmtDate } from './hubStore'

defineOptions({ name: 'TodayView' })

const stats = computed(() => todayStatsView())
const diaryDateText = computed(() => (hubState.today && hubState.today.diary ? fmtDate(hubState.date) : '无日记'))
// 卡片里只列前 5 条，但角标要显示**真实的**到期总数（原来用 slice 后的长度，20 条只写 5 条）
const dueAll = computed(() => {
  const t = hubState.today
  return t && t.review && t.review.due ? t.review.due : []
})
const dueList = computed(() => dueAll.value.slice(0, 5))
const dueTag = computed(() => dueAll.value.length + ' 条')
const notes = computed(() => todayNotesView())

/* ── 近 30 天打卡：排成真实日历（周一开头） ──
   第一天不是周一时前面补空位，这样日期和星期对得上，
   也顺手把格子撑满卡片宽度。 */
const WEEK_LABELS = ['一', '二', '三', '四', '五', '六', '日']
const heatCells = computed(() => {
  const list: any[] = hubState.heat || []
  if (!list.length) return []
  const first = new Date(String(list[0].date) + 'T00:00:00')
  const pad = Array.from({ length: (first.getDay() + 6) % 7 }, () => null)
  return [...pad, ...list]
})

async function onToggleTask(t: { index: number; done: boolean }) {
  await toggleTask(t.index, !t.done)
}
</script>

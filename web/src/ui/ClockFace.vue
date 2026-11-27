<template>
  <!-- 专注钟的「表盘」：刻度环 + 中间大字。页面内浮窗和桌面画中画窗口共用这一份，
       并且自己带 250ms 心跳——后台标签被浏览器节流时，靠 endAt 现算也能走准。 -->
  <div class="cf" :class="{ mini }">
    <div class="cf-ring" :class="{ idle: !started }">
      <svg viewBox="0 0 168 168" aria-hidden="true">
        <line
          v-for="(t, i) in ticks"
          :key="i"
          :x1="t.x1" :y1="t.y1" :x2="t.x2" :y2="t.y2"
          :class="{ on: t.on, head: t.head }"
        />
      </svg>
      <div class="cf-center">
        <div class="cf-time">
          <b>{{ bigText }}</b><small v-if="!started">分钟</small>
        </div>
        <div class="cf-sub">{{ subText }}</div>
      </div>
    </div>
    <div class="cf-foot"><slot name="footer" /></div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { hubState } from '@/hub/hubStore'

defineOptions({ name: 'ClockFace' })
defineProps<{ mini?: boolean }>()

const P = hubState.pomo

/* 自己走心跳：不依赖 store 里那个 setInterval（标签页最小化会被节流到 1 分钟） */
const now = ref(Date.now())
let timer: any = null
onMounted(() => { timer = setInterval(() => { now.value = Date.now() }, 250) })
onUnmounted(() => { if (timer) clearInterval(timer) })

const remain = computed(() => {
  void now.value
  if (!P.running) return P.remain
  return Math.max(0, Math.round((P.endAt - Date.now()) / 1000))
})
const started = computed(() => P.running || remain.value < P.total)
const bigText = computed(() => {
  if (!started.value) return String(P.minutes)
  const s = Math.max(0, remain.value)
  return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0')
})
const subText = computed(() => {
  if (P.running) return '第 ' + P.cycle + ' 轮 · 专注中'
  if (started.value) return '已暂停'
  return '准备好了就开始'
})
const ticks = computed(() => {
  const frac = P.total > 0 ? Math.min(1, (P.total - remain.value) / P.total) : 0
  const head = started.value && remain.value > 0 ? Math.round(frac * 60) % 60 : -1
  const out: { x1: number; y1: number; x2: number; y2: number; on: boolean; head: boolean }[] = []
  for (let i = 0; i < 60; i++) {
    const ang = (i * 6 - 90) * Math.PI / 180
    const cos = Math.cos(ang), sin = Math.sin(ang)
    out.push({
      x1: 84 + cos * 62, y1: 84 + sin * 62,
      x2: 84 + cos * 73, y2: 84 + sin * 73,
      on: frac > 0 && i / 60 < frac,
      head: i === head,
    })
  }
  return out
})
</script>

<style scoped>
.cf { display: flex; flex-direction: column; align-items: center; gap: 8px; width: 100%; }
.cf-ring { position: relative; width: 100%; aspect-ratio: 1; }
.cf-ring svg { width: 100%; height: 100%; display: block; }
.cf-ring line { stroke: rgba(37, 74, 50, 0.13); stroke-width: 3.4; stroke-linecap: round; }
.cf-ring line.on { stroke: #3f9160; }
.cf-ring line.head { stroke: #22412f; stroke-width: 4.2; }
.cf-ring.idle line { stroke: rgba(37, 74, 50, 0.12); }

.cf-center {
  position: absolute; inset: 0; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 2px; pointer-events: none;
}
.cf-time { display: flex; align-items: baseline; gap: 3px; }
.cf-time b { font-size: 34px; font-weight: 500; letter-spacing: -0.5px; font-variant-numeric: tabular-nums; color: #1e3a29; }
.cf-time small { font-size: 13px; color: #5d7a68; }
.cf.mini .cf-time b { font-size: 22px; }
.cf-sub { font-size: 10.5px; color: #87a294; }
.cf.mini .cf-sub { display: none; }

.cf-foot { display: flex; align-items: center; justify-content: center; gap: 10px; }
</style>

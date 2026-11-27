<template>
  <!-- 页面内的小时钟。真正「最小化也还在桌面上」的那个是 native 置顶小窗
       （server/clock_widget.py），这里点右上角就把它叫出来。 -->
  <div
    class="ft"
    :class="{ running: P.running, dragging }"
    :style="posStyle"
    @pointerdown="onDown"
  >
    <div class="ft-head">
      <span class="ft-title">专注时段</span>
      <button class="ft-icon" title="放到桌面上（最小化学习中枢也还在）" @click.stop="onPopOut">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
          <rect x="3" y="4" width="18" height="16" rx="2.5" />
          <rect x="12" y="11" width="6.5" height="6" rx="1.2" />
        </svg>
      </button>
    </div>

    <ClockFace>
      <template #footer>
        <button class="ft-main" :title="P.running ? '暂停' : '继续'" @click.stop="pomoToggleStart()">
          <svg v-if="P.running" viewBox="0 0 24 24" fill="currentColor"><rect x="7" y="5" width="3.6" height="14" rx="1.2" /><rect x="13.4" y="5" width="3.6" height="14" rx="1.2" /></svg>
          <svg v-else viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13a1 1 0 0 0 1.53.85l10-6.5a1 1 0 0 0 0-1.7l-10-6.5A1 1 0 0 0 8 5.5z" /></svg>
        </button>
        <button class="ft-more" title="更多" @click.stop="menuOpen = !menuOpen">
          <svg viewBox="0 0 24 24" fill="currentColor"><circle cx="6" cy="12" r="1.6" /><circle cx="12" cy="12" r="1.6" /><circle cx="18" cy="12" r="1.6" /></svg>
        </button>
      </template>
    </ClockFace>

    <div v-if="menuOpen" class="ft-menu" @pointerdown.stop>
      <button @click="addFive">＋5 分钟</button>
      <button @click="onReset">重新计时</button>
      <button @click="onPopOut">放到桌面上</button>
      <button @click="onHideDesktop">关掉桌面小窗</button>
      <button class="danger" @click="hideFloatTimer(); menuOpen = false">收起时钟</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  hubState, pomoToggleStart, pomoReset, showErr, showToast,
  showDesktopClock, hideDesktopClock,
} from '@/hub/hubStore'
import { hideFloatTimer } from '@/ui/floatState'
import ClockFace from './ClockFace.vue'

defineOptions({ name: 'FloatingTimer' })

const P = hubState.pomo
const menuOpen = ref(false)
const dragging = ref(false)

/* 把钟交给桌面小窗（native 置顶窗口；浏览器最小化也还在） */
async function onPopOut() {
  menuOpen.value = false
  const ok = await showDesktopClock()
  if (ok) {
    showToast('小时钟已放到桌面 ✓')
    hideFloatTimer()   // 桌面上已经有了，页面里这个先收起，免重复
  } else {
    showErr('桌面小窗没起来：本地服务没响应')
  }
}
async function onHideDesktop() {
  menuOpen.value = false
  const ok = await hideDesktopClock()
  showToast(ok ? '桌面小窗已关闭' : '桌面小窗本来就没开')
}

/* ---------------- 拖拽 + 记位置 ---------------- */
const LS_KEY = 'hub-float-pos'
const pos = ref<{ x: number; y: number } | null>(null)
try {
  const raw = localStorage.getItem(LS_KEY)
  if (raw) pos.value = JSON.parse(raw)
} catch (e) { /* noop */ }

const W = 216
const H = 300
function clamp(p: { x: number; y: number }) {
  const maxX = Math.max(8, window.innerWidth - W - 8)
  const maxY = Math.max(8, window.innerHeight - H - 8)
  return { x: Math.min(Math.max(8, p.x), maxX), y: Math.min(Math.max(8, p.y), maxY) }
}
const posStyle = computed(() => (pos.value ? { left: pos.value.x + 'px', top: pos.value.y + 'px', right: 'auto', bottom: 'auto' } : {}))

let start = { x: 0, y: 0, px: 0, py: 0, moved: false }
function onDown(e: PointerEvent) {
  if ((e.target as HTMLElement).closest('button')) return
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  start = { x: e.clientX, y: e.clientY, px: r.left, py: r.top, moved: false }
  dragging.value = true
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}
function onMove(e: PointerEvent) {
  const dx = e.clientX - start.x
  const dy = e.clientY - start.y
  if (!start.moved && Math.abs(dx) + Math.abs(dy) < 4) return
  start.moved = true
  pos.value = clamp({ x: start.px + dx, y: start.py + dy })
}
function onUp() {
  dragging.value = false
  window.removeEventListener('pointermove', onMove)
  window.removeEventListener('pointerup', onUp)
  if (start.moved && pos.value) {
    try { localStorage.setItem(LS_KEY, JSON.stringify(pos.value)) } catch (e) { /* noop */ }
  }
}
function onResize() { if (pos.value) pos.value = clamp(pos.value) }

onMounted(() => {
  onResize()
  window.addEventListener('resize', onResize)
})
onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  window.removeEventListener('pointermove', onMove)
  window.removeEventListener('pointerup', onUp)
})

/* ---------------- 操作 ---------------- */
function addFive() {
  const extra = 5 * 60
  P.minutes += 5
  P.total += extra
  P.remain += extra
  if (P.running) P.endAt += extra * 1000
  menuOpen.value = false
}
function onReset() {
  pomoReset()
  menuOpen.value = false
}
</script>

<style scoped>
.ft {
  position: fixed;
  right: 16px;
  bottom: calc(var(--nav-h, 56px) + 16px);
  width: 216px;
  z-index: 80;
  padding: 10px 12px 12px;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.94);
  border: 1px solid rgba(37, 74, 50, 0.12);
  box-shadow: 0 12px 32px rgba(37, 74, 50, 0.18);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  color: #1e3a29;
  user-select: none;
  touch-action: none;
  transition: box-shadow 0.2s;
}
.ft.dragging { cursor: grabbing; box-shadow: 0 18px 40px rgba(37, 74, 50, 0.26); }

.ft-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 2px; }
.ft-title { font-size: 12px; color: #6f8b79; letter-spacing: 0.02em; }
.ft-icon {
  width: 24px; height: 24px; border: none; background: transparent; color: #6f8b79;
  border-radius: 7px; display: flex; align-items: center; justify-content: center; cursor: pointer;
}
.ft-icon svg { width: 15px; height: 15px; }
.ft-icon:hover { color: #2f7a52; background: rgba(37, 74, 50, 0.06); }

.ft-main, .ft-more {
  border-radius: 50%; cursor: pointer; display: flex; align-items: center; justify-content: center;
  transition: transform 0.12s, filter 0.15s;
}
.ft-main { width: 40px; height: 40px; border: none; background: #22412f; color: #fff; }
.ft-main svg { width: 17px; height: 17px; }
.ft-main:hover { filter: brightness(1.15); }
.ft-more {
  width: 34px; height: 34px; border: 1px solid rgba(37, 74, 50, 0.16);
  background: #fff; color: #5d7a68;
}
.ft-more svg { width: 15px; height: 15px; }
.ft-main:active, .ft-more:active { transform: scale(0.94); }

.ft-menu {
  position: absolute; right: 8px; bottom: calc(100% + 8px);
  background: #fff; border: 1px solid rgba(37, 74, 50, 0.12); border-radius: 12px;
  box-shadow: 0 10px 26px rgba(37, 74, 50, 0.18); padding: 6px; display: flex; flex-direction: column; min-width: 158px;
}
.ft-menu button {
  border: none; background: transparent; text-align: left; padding: 8px 10px; border-radius: 8px;
  font-size: 12.5px; color: #1e3a29; cursor: pointer; font-family: inherit;
}
.ft-menu button:hover { background: rgba(37, 74, 50, 0.07); }
.ft-menu button.danger { color: #c0553f; }

@media (max-width: 480px) {
  .ft { width: 172px; right: 12px; bottom: calc(var(--nav-h, 56px) + 12px); }
}
</style>

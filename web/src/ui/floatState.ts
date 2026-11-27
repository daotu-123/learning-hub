/* ============================================================
   悬浮专注钟的开关状态（2026-11-15）
   ------------------------------------------------------------
   单独放一个小模块，不放在 hubStore 里：外壳 App.vue 需要读它来决定
   要不要渲染浮窗，如果把 hubStore 拖进入口包，题库/工作台的首屏就跟着变重。
   这里只有两个 ref + 几个函数，几行代码。
   ============================================================ */
import { ref } from 'vue'

export const floatTimerOn = ref(false)
export const floatTimerEnabled = ref(true)

try { floatTimerEnabled.value = localStorage.getItem('hub-float-enabled') !== '0' } catch (e) { /* noop */ }

/* 点过「收起」后本次不再自动弹；下次选时长 / 点「悬浮时钟」会重新打开 */
let dismissed = false

export function showFloatTimer() {
  if (!floatTimerEnabled.value) return
  if (dismissed) return
  floatTimerOn.value = true
}
export function hideFloatTimer() {
  floatTimerOn.value = false
  dismissed = true
}
export function reopenFloatTimer() {
  dismissed = false
  if (floatTimerEnabled.value) floatTimerOn.value = true
}
export function setFloatTimerEnabled(v: boolean) {
  floatTimerEnabled.value = v
  try { localStorage.setItem('hub-float-enabled', v ? '1' : '0') } catch (e) { /* noop */ }
  if (!v) {
    floatTimerOn.value = false
  } else {
    dismissed = false
    floatTimerOn.value = true
  }
}

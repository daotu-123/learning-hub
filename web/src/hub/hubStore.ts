/* ============================================================
   学习中枢状态层（TS 重写，替代原 hub.html 内联脚本）
   ============================================================ */
import { reactive, readonly, ref } from 'vue'
import { api, IS_APP, setServer as saveServerAddr, getServer } from '@/api/server'
import { authHeaders, handleUnauthorized } from '@/auth/session'
import { showFloatTimer, hideFloatTimer } from '@/ui/floatState'

/* ---------------- 基础 ---------------- */
export function localDate(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate())
}
export function esc(s: any): string {
  return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string))
}
export function fmtDate(d: string): string {
  return d.replace(/(\d{4})-(\d{2})-(\d{2})/, '$1.$2.$3')
}
function relPath(p: string): string {
  const i = p.indexOf('DeepTutor\\')
  return i >= 0 ? p.slice(i).replace(/\\/g, '/') : String(p).replace(/\\/g, '/')
}

const state = reactive({
  date: localDate(new Date()),
  view: 'overview' as string,
  settings: null as any,
  err: '',
  loading: true,
  /* 今日 */
  today: null as any,
  tasks: [] as { index: number; done: boolean; title: string; score: number | null }[],
  heat: [] as any[],
  /* 复习 */
  review: null as any,
  /* 计划 */
  plans: null as any,
  planNewName: '',
  /* 专注 */
  focus: null as any,
  /* 反馈 */
  feedback: [] as any[],
  /* 知识库 */
  library: null as any,
  /* AI 课堂 */
  om: { docs: [] as any[], roots: [] as any[], sel: {} as Record<string, number>, root: '', q: '', mode: 'merge', limit: 100, jobs: [] as any[], status: null as any, starting: false },
  /* 番茄钟 */
  pomo: { total: 0, remain: 0, running: false, timer: null as any, minutes: 25, cycle: 1, endAt: 0 },
})

const SLOGANS: Record<string, string> = {
  rain: '在雨声中沉浸，让每一段专注都有节奏。',
  snow: '在雪落中入定，让每一段专注都安静而坚定。',
  cloud: '在暖云里呼吸，让每一段专注都松弛而专注。',
}
/* 内置壁纸：2026-11-15 起全部改成浅绿/米绿的低饱和渐变
   （原来是一套深色渐变，浅色主题下会把页面压回黑底）。
   键名不变，老设置里存的 key 照样能用。 */
const WP_GRADIENTS: Record<string, string> = {
  none: 'linear-gradient(160deg,#eaf3e4 0%,#dfeee0 100%)',
  rain: 'linear-gradient(160deg,#ecf4e6 0%,#dcecd8 45%,#f2f8ee 100%)',
  snow: 'linear-gradient(160deg,#eef5f0 0%,#e1ece6 50%,#f4f9f5 100%)',
  cloud: 'linear-gradient(160deg,#f4f4e7 0%,#e9ecda 50%,#f8f8ef 100%)',
  forest: 'linear-gradient(135deg,#e7f2e1 0%,#d5e8d3 40%,#eaf4e5 70%,#f3f9ef 100%)',
  aurora: 'linear-gradient(135deg,#e8f1ec 0%,#dcebe7 35%,#e6eef2 60%,#f1f7f3 100%)',
  dusk: 'linear-gradient(135deg,#f6f0e2 0%,#eae4d3 45%,#f1ebde 75%,#f9f7f0 100%)',
}
export const ACCENT_PRESETS = ['#3f9160', '#2f7a52', '#4a8f7c', '#6d8f45', '#6bb98a', '#7aa05f']

// 服务器地址改为「每次调用时取」，不再是模块加载时的快照：
// 原写法 const SERVER = getServer() 会让用户改了服务器地址后仍打旧地址，直到重载页面。
function apiBase(): string {
  return getServer() + '/api/hub'
}

/** 带凭据的请求头（M2b 唯一出口：有会话走 Bearer，回落旧令牌走 X-Token）。 */
function hubHeaders(extra?: Record<string, string>): Record<string, string> {
  return authHeaders(Object.assign({ 'Content-Type': 'application/json' }, extra || {}))
}

/** hub 请求的统一出口：注入凭据 + 401 交由 session 层处理。 */
async function hubFetch(path: string, opts: RequestInit = {}): Promise<Response> {
  const r = await fetch(apiBase() + path, Object.assign({}, opts, {
    headers: hubHeaders((opts as any).headers),
  }))
  if (r.status === 401) handleUnauthorized()
  return r
}

/**
 * GET 请求的在途合并（2026-11-14）。
 *
 * 使用痕迹里同一个端点会在 158ms 内被打两次（settings / today / overview 各有
 * 一组）：父组件与子组件各自 onMounted 拉一次。本地感觉不到，手机上等于每次
 * 打开都多跑一倍的流量与等待。这里按 path 合并**在途**请求——只合并尚未完成的，
 * 不做结果缓存，所以不会读到陈旧数据，也不影响写操作。
 */
const inflightGet = new Map<string, Promise<any>>()

export async function apiHub<T = any>(path: string, opts: RequestInit = {}): Promise<T> {
  const method = String((opts as any).method || 'GET').toUpperCase()
  if (method === 'GET') {
    const running = inflightGet.get(path)
    if (running) return running as Promise<T>
    const p = (async () => {
      const r = await hubFetch(path, opts)
      if (!r.ok) throw new Error('HTTP ' + r.status + ' ' + (await r.text()).slice(0, 200))
      return r.json()
    })().finally(() => { inflightGet.delete(path) })
    inflightGet.set(path, p)
    return p
  }
  const r = await hubFetch(path, opts)
  if (!r.ok) throw new Error('HTTP ' + r.status + ' ' + (await r.text()).slice(0, 200))
  return r.json()
}

/* ---------------- toast / err ---------------- */
const toastMsg = ref('')
let toastTimer: any = null
export function showToast(msg: string) {
  toastMsg.value = msg
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toastMsg.value = '' }, 2000)
}
export const toast = readonly(toastMsg)
export function showErr(msg: string) { state.err = msg }
export function clearErr() { state.err = '' }

/* ---------------- 场景 / 壁纸 / 自定义 ---------------- */
const sceneRef = ref('rain')
export function scene(): string { return sceneRef.value }

export function setScene(scene: string, persist = true) {
  sceneRef.value = scene
  const savedSlogan = state.settings && state.settings.slogan
  sloganText.value = savedSlogan || SLOGANS[scene] || ''
  if (persist) { try { localStorage.setItem('hub-scene', scene) } catch (e) { /* noop */ } }
}
const sloganText = ref(SLOGANS.rain)
export const slogan = readonly(sloganText)

/* 自定义壁纸的 blob URL（M2b-F）。
   会话令牌绝不许进 URL，而 <img>/background-image 又没法设请求头，
   所以只能 fetch 拿到字节再 createObjectURL。
   绝不为此去放宽后端"会话令牌可走 query"的豁免——那是拿令牌卫生换一张背景图。 */
const wallpaperBlobUrl = ref('')
export const customWallpaperUrl = readonly(wallpaperBlobUrl)
let wallpaperRevokeUrl = ''
/** blob URL 对应的服务端路径。换壁纸时用它判断缓存是否还作数。 */
let wallpaperBlobPath = ''

async function loadWallpaperBlob(path: string): Promise<string> {
  const url = getServer() + path
  try {
    const r = await fetch(url, { headers: authHeaders(), cache: 'no-store' })
    if (r.status === 401) { handleUnauthorized(); return '' }
    if (!r.ok) return ''
    const blob = await r.blob()
    const obj = URL.createObjectURL(blob)
    if (wallpaperRevokeUrl) { try { URL.revokeObjectURL(wallpaperRevokeUrl) } catch (e) { /* noop */ } }
    wallpaperRevokeUrl = obj
    wallpaperBlobPath = path
    return obj
  } catch (e) {
    return ''
  }
}

function applyWallpaper() {
  const s = state.settings || {}
  const wp = s.wallpaper || 'rain'
  const layer = document.getElementById('wpLayer')
  if (!layer) return
  if (wp === 'none') {
    layer.style.backgroundImage = WP_GRADIENTS.none
    layer.style.opacity = '0'
  } else if (WP_GRADIENTS[wp]) {
    layer.style.backgroundImage = WP_GRADIENTS[wp]
    layer.style.opacity = '0.85'
    wallpaperBlobUrl.value = ''
  } else if (/^\/api\/hub\/wallpapers\//.test(wp)) {
    // 自定义壁纸：走 blob，别把令牌拼进 URL
    const cached = wallpaperBlobUrl.value
    if (cached && wallpaperBlobPath === wp) {
      layer.style.backgroundImage = 'url(' + JSON.stringify(cached) + ')'
      layer.style.opacity = '1'
    } else {
      layer.style.opacity = '0'
      loadWallpaperBlob(wp).then((obj) => {
        if (!obj) return
        wallpaperBlobUrl.value = obj
        // 期间用户可能已经切到别的壁纸了，别覆盖新选择
        if (((state.settings || {}).wallpaper || '') === wp) applyWallpaper()
      })
    }
  } else {
    layer.style.backgroundImage = 'url(' + JSON.stringify(wp) + ')'
    layer.style.opacity = '1'
  }
}
/* 浅底上主色必须够深，白字才读得出来：按亮度自动挑前景色 */
function luma(hex: string): number {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || '').trim())
  if (!m) return 0
  const n = parseInt(m[1], 16)
  return (0.299 * ((n >> 16) & 255) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255
}
function readableFg(hex: string): string {
  return luma(hex) > 0.62 ? '#14251c' : '#ffffff'
}
/* 变量要写到 .hub 自己身上：场景主题（雨林/雪日/暖云）在 .hub 上
   定义了 --primary/--card/--glass，只写 :root 的话子孙元素读不到，
   设置面板里的「强调色 / 玻璃透明度」就成了摆设。 */
function setVar(name: string, value: string) {
  document.documentElement.style.setProperty(name, value)
  const hub = document.querySelector('.hub') as HTMLElement | null
  if (hub) hub.style.setProperty(name, value)
}
function applyAccent() {
  let c = (state.settings || {}).accent || '#3f9160'
  // 老设置里可能存着深色主题的荧光色，浅底上白字读不出来 → 退回默认绿
  if (luma(c) > 0.72) c = '#3f9160'
  setVar('--primary', c)
  setVar('--primary-fg', readableFg(c))
}
function applyGlass() {
  const g = (state.settings || {}).glass || 55
  // 浅色主题：卡片是透明白，玻璃面板是近乎不透明的白绿（原来是深墨绿，浅底下会发黑）
  const a = (0.45 + g / 100 * 0.45).toFixed(3)
  setVar('--card', 'rgba(255,255,255,' + a + ')')
  setVar('--glass', 'rgba(252,255,249,' + a + ')')
}
export function applyAllCustom() {
  applyWallpaper(); applyAccent(); applyGlass()
}

/* ---------------- 设置面板 ---------------- */
export async function openSettings() {
  try {
    state.settings = await apiHub('/settings')
  } catch (err: any) {
    if (!IS_APP) { showErr('读取设置失败：' + err.message); return }
    state.settings = state.settings || {}
  }
  applyAllCustom()
  return state.settings
}
export async function saveSettings(sloganInput: string) {
  const body = {
    wallpaper: state.settings.wallpaper,
    accent: state.settings.accent,
    glass: state.settings.glass,
    slogan: sloganInput,
  }
  const r = await hubFetch('/settings', {
    method: 'PUT', body: JSON.stringify(body),
  })
  if (!r.ok) throw new Error(await r.text())
  // PUT 的响应只有存下来的那几项，**没有 builtins**（内置壁纸清单是 GET 才拼上的）。
  // 直接替换整份 settings 会让设置页的壁纸格子里只剩「自定义壁纸」一张 → 合并回去。
  const saved = await r.json()
  state.settings = Object.assign({}, state.settings, saved)
  if (!state.settings.builtins) {
    try { state.settings = await apiHub('/settings') } catch (e) { /* noop */ }
  }
  applyAllCustom()
  sloganText.value = state.settings.slogan || SLOGANS[sceneRef.value]
  showToast('已保存 ✓')
}
export async function uploadWallpaper(file: File) {
  if (file.size > 12 * 1024 * 1024) { showErr('图片超过 12MB，请压缩后再上传'); return }
  const reader = new FileReader()
  reader.onload = async () => {
    try {
      const r = await hubFetch('/wallpaper', {
        method: 'POST',
        body: JSON.stringify({ data: reader.result }),
      })
      if (!r.ok) throw new Error(await r.text())
      const j = await r.json()
      state.settings = j.settings
      applyWallpaper()
      showToast('壁纸已上传 ✓')
    } catch (err: any) { showErr('上传失败：' + err.message) }
  }
  reader.readAsDataURL(file)
}
export function setSettingWallpaper(wp: string) { state.settings.wallpaper = wp; applyWallpaper() }
export function setSettingAccent(accent: string) { state.settings.accent = accent; applyAccent() }
export function setSettingGlass(g: number) { state.settings.glass = g; applyGlass() }
export async function saveAiKey(key: string) {
  const r = await hubFetch('/aiconfig', {
    method: 'PUT', body: JSON.stringify({ key: key.trim() }),
  })
  if (!r.ok) throw new Error((await r.json()).detail || ('HTTP ' + r.status))
  const c = await r.json()
  showToast(c.configured ? 'Key 已保存 ✓' : 'Key 已清除 ✓')
  return c
}

/* ---------------- 今日 ---------------- */
function parseTasks(content: string) {
  const out: { index: number; done: boolean; title: string; score: number | null }[] = []
  const re = /^\s*[-*]\s*\[([ xX])\]\s*(.+)$/gm
  let m, idx = 0
  while ((m = re.exec(content))) {
    const done = m[1].toLowerCase() === 'x'
    let title = m[2].trim()
    let score: number | null = null
    const sm = title.match(/[（(]\s*(\d+)\s*[）)]/)
    if (sm) score = parseInt(sm[1])
    out.push({ index: idx, done, title, score })
    idx++
  }
  return out
}

export function todayStatsView() {
  const t = state.today
  if (!t) return []
  const d = t.diary
  return [
    { v: d ? d.tasks_done : 0, u: d ? '/' + d.tasks_total : '', k: '今日任务', cls: 'pri' },
    { v: d ? d.score : 0, u: '分', k: '完成任务分', cls: 'green' },
    { v: t.review.due_today, u: '条', k: '复习到期', cls: 'red' },
    { v: t.score.total, u: '分', k: '累计积分', cls: 'amber' },
  ]
}

export async function loadToday() {
  const t = await apiHub('/today?date=' + state.date)
  state.today = t
  if (!t.diary) {
    state.tasks = []
  } else {
    let txt: any = { content: '' }
    try {
      const dr = await fetch(getServer() + '/api/diary?date=' + state.date, { headers: hubHeaders() })
      if (dr.status === 401) handleUnauthorized()
      txt = await dr.json()
    } catch (e) { /* noop */ }
    state.tasks = parseTasks(txt.content || '')
  }
  return t
}

/* 今日任务打勾同步：乐观更新，失败回滚 */
export async function toggleTask(index: number, done: boolean) {
  const t = state.tasks.find(x => x.index === index)
  if (t) t.done = done
  try {
    const j: any = await apiHub('/task', {
      method: 'POST',
      body: JSON.stringify({ date: state.date, index: index, done: done }),
    })
    if (j.diary) {
      state.today.diary = j.diary
    }
    showToast(done ? '已完成 ✓ 已同步' : '已取消勾选')
  } catch (err: any) {
    if (t) t.done = !done
    showToast('同步失败，已还原')
  }
}

/* 复习完成：写日记标记 + 推进记忆强度间隔
   2026-11-22：点了 ✓ 立刻把它从本地列表里摘掉。
   之前是「等 reload 回来才更新」，只要 reload 慢一拍 / 请求失败 / 页面跟服务端连接掉了，
   列表就原地不动，看着像"打勾了但不消失"。现在先摘掉、失败再放回去并明确报错。 */
function dropReviewItem(concept: string) {
  const same = (x: any) => x && (x.concept === concept || String(x.concept || '').startsWith(String(concept).replace(/＿+/g, '')))
  const r: any = state.review
  if (r && Array.isArray(r.due)) {
    const n = r.due.length
    r.due = r.due.filter((x: any) => !same(x))
    const removed = n - r.due.length
    if (removed > 0) {
      r.due_today = Math.max(0, (r.due_today || 0) - removed)
      if (typeof r.due_real === 'number') r.due_real = Math.max(0, r.due_real - removed)
    }
  }
  const t: any = state.today
  if (t && t.review && Array.isArray(t.review.due)) {
    const n = t.review.due.length
    t.review.due = t.review.due.filter((x: any) => !same(x))
    const removed = n - t.review.due.length
    if (removed > 0) t.review.due_today = Math.max(0, (t.review.due_today || 0) - removed)
  }
}

export async function reviewDone(concept: string, kind?: string, correct: boolean = true) {
  const before = JSON.parse(JSON.stringify({
    review: state.review, today: state.today ? state.today.review : null,
  }))
  dropReviewItem(concept)          // 先摘掉，界面立刻有反馈
  try {
    const body: any = { concept: concept }
    if (kind) body.kind = kind
    if (!correct) body.correct = false
    const j: any = await apiHub('/review-done', {
      method: 'POST',
      body: JSON.stringify(body),
    })
    if (j.already) {
      showToast('这条今天已经推进过了')
    } else if (!j.item && !j.ok) {
      // 服务端没匹配到条目：把它放回来，别让人以为已经复习过
      state.review = before.review
      if (state.today && before.today) state.today.review = before.today
      showToast('没找到这条，可能书里刚被改过 · 刷新一下')
      return
    } else if (!correct) {
      showToast('已记为没记住 · 连对清零，明天再来')
    } else {
      const rt = j.item && j.item.retest
      const nx = (j.item && j.item.next_review) ? (' · 下次 ' + j.item.next_review) : ''
      const streak = (kind === 'retest' && rt) ? (' · 连对 ' + (rt.streak || 0) + '/' + (rt.target || 3)) : ''
      showToast('复习完成 ✓' + streak + nx)
      if (j.graduated) showToast('连续答对 ' + ((rt && rt.target) || 3) + ' 次，这条毕业了 🎉')
    }
  } catch (err: any) {
    // 请求失败：放回列表，并说清楚是没同步上（不是"已复习"）
    state.review = before.review
    if (state.today && before.today) state.today.review = before.today
    showToast('没同步上（服务端没响应）：' + (err && err.message ? err.message : ''))
    return
  }
  // 再按服务端的真值刷一遍（拿准确的计数和「提前」补齐）
  try {
    if (state.view === 'today') await loadToday()
    else await loadReview()
  } catch (e) { /* 已经乐观更新过了，刷新失败不吵 */ }
}

export function todayNotesView() {
  const t = state.today
  if (!t) return []
  const notes = t.notes || {}
  const out: { kind: string; items: { name: string; path: string }[] }[] = []
  for (const [kind, items] of Object.entries(notes)) {
    if (!(items as any[]).length) continue
    out.push({
      kind,
      items: (items as any[]).map((i: any) => ({ name: i.name, path: i.path })),
    })
  }
  return out
}
export function obsidianFileUrl(path: string): string {
  return 'obsidian://open?vault=self-improve&file=' + encodeURIComponent(relPath(path))
}

/* ---------------- 热力图 ---------------- */
/** 仪表盘用：最近 N 天的每日完成数（数字形态，不是热力图等级）。 */
export async function loadWeekSeries(days = 7): Promise<Array<{ date: string; done: number; total: number }>> {
  const ov = await apiHub('/overview?days=' + days)
  const data = Array.isArray(ov.data) ? ov.data : []
  return data.map((d: any) => ({
    date: String(d.date || ''),
    done: Number(d.tasks_done) || 0,
    total: Number(d.tasks_total) || 0,
  }))
}

export async function loadHeat() {
  const ov = await apiHub('/overview?days=30')
  const data = ov.data
  const max = Math.max(...data.map((d: any) => d.tasks_done), 1)
  const lv = (d: any) => d.tasks_done === 0 ? '' : d.tasks_done > max * 0.75 ? ' l4' : d.tasks_done > max * 0.5 ? ' l3' : d.tasks_done > max * 0.25 ? ' l2' : ' l1'
  state.heat = data.map((d: any) => ({
    date: d.date,
    cls: d.exists ? lv(d) : '',
    tip: d.date + ' · 完成 ' + d.tasks_done + '/' + d.tasks_total + (d.score ? ' · +' + d.score + '分' : ''),
  }))
}

/* ---------------- 计划 ---------------- */
export async function loadPlans() {
  const p = await apiHub('/plans?days=7')
  state.plans = p
  return p
}
export function plansView() {
  const p = state.plans
  if (!p) return []
  const series = p.series
  if (!Object.keys(series).length) return []
  return Object.entries(series).map(([name, days]: [string, any]) => {
    const custom = days.some((d: any) => d.custom)
    const last = [...days].reverse().find((d: any) => d.progress) || null
    const doneCount = days.filter((d: any) => d.done).length
    const total = days.length
    const pct = Math.round(doneCount / total * 100)
    return {
      name, days, last, pct, doneCount, total, custom,
      id: (days.find((d: any) => d.id) || {}).id || '',
    }
  })
}
export async function planToggleDay(id: string, date: string, willDone: boolean) {
  await apiHub('/plan-toggle', {
    method: 'POST',
    body: JSON.stringify({ id: id, date: date, done: willDone }),
  })
  showToast(willDone ? '今日打卡 ✓' : '已取消打卡')
}
export async function planDelete(id: string) {
  await apiHub('/plan-delete', { method: 'POST', body: JSON.stringify({ id: id }) })
  showToast('已删除')
  await loadPlans()
}
export async function planAdd(name: string) {
  if (!name) { showToast('先填计划名'); return }
  await apiHub('/plan', { method: 'POST', body: JSON.stringify({ name: name }) })
  showToast('已添加计划 ✓ 点今天的格子即可打卡')
  await loadPlans()
}

/* ---------------- 改答案（2026-11-27） ---------------- */
/** 把条目类型映射成后端认识的 kind：'' = 知识点本，其余同名。 */
function answerKindOf(kind: string): string {
  if (kind === 'retest') return 'retest'
  if (kind === 'kaoyan') return 'kaoyan'
  return 'kb'
}

/** 保存对一道题答案的修正/补充。成功返回新文本，失败返回空串并 toast。 */
/**
 * 保存对一道题的修改。
 *
 * 2026-11-29 主人：「题目也要能改，最好同步 Obsidian」。所以加了 fullText ——
 * 传了它就是**整条替换**（题干 + 答案一起改），不传才只换答案段。
 *
 * 服务端写完账本还会重建当天的复习单（`sync_sheet`），
 * 而 `知识点本.json` 本身就在 vault 里，两层都会同步到 Obsidian。
 */
export async function saveAnswer(
  concept: string,
  kind: string,
  answer: string,
  fullText = '',
): Promise<string> {
  const k = answerKindOf(kind)
  try {
    const body: any = { kind: k, concept, answer }
    if (fullText) body.full_text = fullText
    const j: any = await apiHub('/answer', { method: 'POST', body: JSON.stringify(body) })
    if (j && j.ok) {
      showToast(j.already ? '内容没变' : (fullText ? '题目已保存 ✓' : '答案已保存 ✓'))
      return String(j.text || fullText || answer)
    }
    showToast('没保存上：' + ((j && j.detail) || '服务端拒绝了'))
    return ''
  } catch (e: any) {
    showToast('没保存上：' + (e && e.message ? e.message : ''))
    return ''
  }
}

/* ---------------- Obsidian 计划（2026-11-30） ----------------
   中枢「计划」页原来读的是 `plans.json`，但主人从没自建过计划，那页一直是空的。
   真正在用的计划是 Obsidian 里 `Template/计划/第一计划（作息）` 那 28 条 `- [ ]`。
   所以这里直接读 vault、勾选回写笔记本身 —— 不复制数据、不另建账本。 */
export const planDocState = reactive({
  docs: [] as any[],
  cur: '',
  doc: null as any,
  loading: false,
})

export async function loadPlanDocs() {
  try {
    const j: any = await apiHub('/plan-docs')
    planDocState.docs = (j && j.items) || []
    // 默认选第一条有任务的
    if (!planDocState.cur) {
      const first = planDocState.docs.find((d: any) => d.total > 0) || planDocState.docs[0]
      if (first) await pickPlanDoc(first.rel)
    }
  } catch (e) {
    planDocState.docs = []
  }
}

export async function pickPlanDoc(rel: string) {
  planDocState.cur = rel
  planDocState.loading = true
  try {
    const j: any = await apiHub('/plan-doc?rel=' + encodeURIComponent(rel))
    planDocState.doc = j
  } catch (e: any) {
    planDocState.doc = null
    showToast('读计划失败：' + (e && e.message ? e.message : ''))
  } finally {
    planDocState.loading = false
  }
}

/** 勾选一条任务 → 写回 Obsidian 笔记。 */
export async function togglePlanTask(task: any) {
  const rel = planDocState.cur
  if (!rel) return
  const willDone = !task.done
  // 乐观更新：先翻 UI，失败再翻回去
  task.done = willDone
  try {
    await apiHub('/plan-doc-toggle', {
      method: 'POST',
      body: JSON.stringify({ rel, line: task.line, done: willDone, text: task.text }),
    })
    // 更新 chip 上的计数
    const d = planDocState.docs.find((x: any) => x.rel === rel)
    if (d) { d.open += willDone ? -1 : 1; d.done += willDone ? 1 : -1 }
  } catch (e: any) {
    task.done = !willDone
    showToast('没写上：' + (e && e.message ? e.message : '笔记可能被别处改过，刷新试试'))
  }
}

/* ---------------- 复习 ---------------- */
export async function loadReview() {
  const r = await apiHub('/review')
  state.review = r
  return r
}
export function reviewStatsView() {
  const r: any = state.review
  if (!r) return []
  // 2026-11-25：复习页改成 5 个独立区域后，统计也跟着分开算 ——
  // 「就业待做」= 错题复测 + 知识点挖空；「考研·英语」= 复习单 ext 段还没打勾的。
  const ext = r.ext_items || []
  const extLeft = ext.filter((x: any) => !(x.ext && x.ext.done)).length
  return [
    { v: r.total, u: '条', k: '知识点总数', cls: '' },
    { v: r.active, u: '条', k: '进行中', cls: 'pri' },
    { v: r.due_today, u: '条', k: '就业待做', cls: 'red' },
    { v: extLeft, u: '条', k: '考研·英语', cls: 'amber' },
    { v: r.done, u: '条', k: '已掌握', cls: 'green' },
  ]
}
export function revItemView(item: any) {
  // kind：'retest' = 错题复测（账本在 hermes 的 mistake_concepts）
  //       'kaoyan' / 'word' = 复习单 ext 段那两节（点 ✓ 只写回单子的 [x]，账本由 hermes 结算）
  const kind = String(item.kind || '')
  const isRetest = kind === 'retest'
  const isExt = kind === 'kaoyan' || kind === 'word'
  const rt = item.retest || {}
  const due = item.next_review && item.next_review <= state.date
  // 逾期就直接说逾期几天。写「下次 2026-11-11」在今天（11-25）看来是误导。
  const overdueDays = (item.next_review && item.next_review < state.date)
    ? Math.max(1, Math.round((new Date(state.date + 'T00:00:00').getTime()
        - new Date(item.next_review + 'T00:00:00').getTime()) / 86400000))
    : 0
  const when = item.next_review
    ? (overdueDays ? ('逾期 <b>' + overdueDays + '</b> 天') : ('下次 <b>' + esc(item.next_review) + '</b>'))
    : ''
  let meta: string
  if (isRetest) {
    meta = '错题复测 · 连续答对 <b>' + (rt.streak || 0) + '/' + (rt.target || 3) + '</b>'
      + (rt.streak >= (rt.target || 3) ? ' · 已毕业' : '')
      + (when ? ' · ' + when : '')
  } else if (kind === 'kaoyan') {
    meta = '考研错题 · 连对满 3 次自动在错题本划掉（打勾后 30 分钟内结算）'
  } else if (kind === 'word') {
    meta = '英语单词 · 打勾 = 记住了（连对 3 次消除）'
  } else {
    meta = '第 ' + (item.reviews || 0) + ' 次复习 · 间隔 ' + (item.interval_days || 1) + ' 天 · ' + (when || '下次 <b>—</b>')
  }
  return {
    // 复测条目就是"今天该复的"，不参与知识点本那套提前/今日的判定
    due: isRetest || isExt ? true : due,
    early: isRetest || isExt ? false : !!item.early,
    kind,
    concept: item.concept,
    answer: item.answer || '',   // 知识点本来的条目带答案，面板上可以点开对照
    meta,
  }
}

/* ---------------- 专注 ---------------- */
function pomoFormat(s: number) {
  const m = Math.floor(s / 60), r = s % 60
  return String(m).padStart(2, '0') + ':' + String(r).padStart(2, '0')
}
export function pomoRender() {
  const P = state.pomo
  const pct = P.total > 0 ? ((P.total - P.remain) / P.total * 100).toFixed(1) : '0'
  const dial = document.getElementById('pomoDial')
  if (dial) dial.style.setProperty('--pomo-pct', pct + '%')
  document.title = (P.running ? '⏱ ' + pomoFormat(P.remain) + ' · ' : '') + '学习中枢 · Learning Hub'
}
function pomoPersist() {
  try {
    const P = state.pomo
    if (P.running) {
      localStorage.setItem('hub-pomo', JSON.stringify({
        endAt: P.endAt, total: P.total, minutes: P.minutes,
        cycle: P.cycle, task: (document.getElementById('pomoTask') as HTMLInputElement | null)?.value.trim() || '', running: true,
      }))
    } else {
      localStorage.removeItem('hub-pomo')
    }
  } catch (e) { /* noop */ }
}
function pomoTick() {
  const P = state.pomo
  if (!P.running) return
  P.remain = Math.max(0, Math.round((P.endAt - Date.now()) / 1000))
  pomoRender()
  if (P.remain <= 0) pomoComplete()
}
function pomoResumeFromStorage() {
  let saved: any = null
  try { saved = JSON.parse(localStorage.getItem('hub-pomo') || 'null') } catch (e) { /* noop */ }
  if (!saved || !saved.running || !saved.endAt) return
  const remain = Math.round((saved.endAt - Date.now()) / 1000)
  if (remain <= 0) {
    localStorage.removeItem('hub-pomo')
    hubFetch('/focus', {
      method: 'POST',
      body: JSON.stringify({ task: saved.task || '', minutes: saved.minutes || 25 }),
    }).then(() => showToast('上次的番茄已自动补记 ✓')).catch(() => { })
    return
  }
  state.pomo.minutes = saved.minutes || 25
  state.pomo.total = saved.total || saved.minutes * 60
  state.pomo.remain = remain
  state.pomo.cycle = saved.cycle || 1
  state.pomo.endAt = saved.endAt
  state.pomo.running = true
  const ta = document.getElementById('pomoTask') as HTMLInputElement | null
  if (ta && saved.task) ta.value = saved.task
  state.pomo.timer = setInterval(pomoTick, 1000)
  pomoRender()
  // 刷新页面 / 重新打开时，正在跑的专注也要能看见钟
  showFloatTimer()
}
async function pomoComplete() {
  const P = state.pomo
  P.running = false
  if (P.timer) { clearInterval(P.timer); P.timer = null }
  localStorage.removeItem('hub-pomo')
  const mins = P.minutes
  const ta = document.getElementById('pomoTask') as HTMLInputElement | null
  const task = ta ? ta.value.trim() : ''
  try {
    await hubFetch('/focus', {
      method: 'POST',
      body: JSON.stringify({ task: task, minutes: mins }),
    })
    showToast('专注完成 +' + mins + ' 分钟 ✓')
    await loadFocus()
  } catch (err: any) { showErr('记录失败：' + err.message) }
  P.cycle++
  P.total = P.minutes * 60
  P.remain = P.total
  pomoRender()
  pushPomoState()
  showFloatTimer()
}
export function pomoToggleStart() {
  const P = state.pomo
  if (P.running) {
    P.running = false
    if (P.timer) { clearInterval(P.timer); P.timer = null }
    localStorage.removeItem('hub-pomo')
  } else {
    if (P.remain <= 0) { P.total = P.minutes * 60; P.remain = P.total }
    P.running = true
    P.endAt = Date.now() + P.remain * 1000
    P.timer = setInterval(pomoTick, 1000)
    pomoPersist()
    showFloatTimer()
    // 真开始计时就把桌面小窗叫出来（关掉了也没事，下次开始再叫）；
    // 页面里那个浮窗此时收起来，别两个钟一起跳
    showDesktopClock().then((ok) => { if (ok) hideFloatTimer() }).catch(() => { })
  }
  pomoRender()
  pushPomoState()
}
export function pomoReset() {
  const P = state.pomo
  P.running = false
  if (P.timer) { clearInterval(P.timer); P.timer = null }
  localStorage.removeItem('hub-pomo')
  P.total = P.minutes * 60
  P.remain = P.total
  pomoRender()
  pushPomoState()
}
export function pomoSetMinutes(min: number) {
  const P = state.pomo
  if (P.running || P.remain < P.total) return
  P.minutes = min
  P.total = P.minutes * 60
  P.remain = P.total
  pomoRender()
  // 主人点「25 分」就要能看见小时钟
  showFloatTimer()
  pushPomoState()
}

/* ---------------- 悬浮时钟（2026-11-15 主人要求） ----------------
   状态在 ui/floatState.ts（外壳要用，不能把整个 hubStore 拖进入口包）。
   这里只做转发 + 在几个「该冒出来」的时机调一下：
     · 选了时长 / 开始专注 / 刷新后还在跑 → 自动叫出来
     · 点「收起」→ 本次不再自动弹（下次选时长会再弹）
     · 设置页有总开关（默认开） */
export {
  floatTimerOn, floatTimerEnabled, showFloatTimer, hideFloatTimer,
  reopenFloatTimer, setFloatTimerEnabled,
} from '@/ui/floatState'

/* ---------------- 桌面小窗（server/clock_widget.py） ----------------
   浏览器是计时权威方：把 running/endAt 同步给本地服务，桌面小窗轮询它自己算剩余时间；
   小窗上按了暂停/重置 → 服务里排个队 → 这边每 1.5 秒拉一次并执行。 */
/* 每个标签页一个 sid：多开时服务端只认「正在跑」的那个，别被闲着的标签覆盖 */
const CLOCK_SID = (() => {
  try {
    const k = 'hub-clock-sid'
    let v = sessionStorage.getItem(k)
    if (!v) { v = Math.random().toString(36).slice(2) + Date.now().toString(36); sessionStorage.setItem(k, v) }
    return v
  } catch (e) { return 'x' + Math.random().toString(36).slice(2) }
})()
function clockHeaders(): Record<string, string> {
  try { return { 'Content-Type': 'application/json', ...(authHeaders() as Record<string, string>) } }
  catch (e) { return { 'Content-Type': 'application/json' } }
}
let suppressPushUntil = 0
export function pushPomoState() {
  // 刚照抄过小窗按钮的结果，别马上回推（否则会把自己刚对齐的状态又盖回旧值）
  if (Date.now() < suppressPushUntil) return
  try {
    const P = state.pomo
    fetch(getServer() + '/api/hub/pomo/state', {
      method: 'POST', headers: clockHeaders(),
      body: JSON.stringify({
        sid: CLOCK_SID,
        running: P.running, endAt: P.endAt, total: P.total, remain: P.remain, minutes: P.minutes, cycle: P.cycle,
      }),
    }).catch(() => { /* 服务没开就算了 */ })
  } catch (e) { /* noop */ }
}
export function adoptPomoState(s: any) {
  // 服务端已经算好的状态：浏览器只负责对齐（自己再 toggle 一次会翻两次、越点越乱）
  const P = state.pomo
  if (!s) return
  P.minutes = s.minutes || P.minutes
  P.total = s.total || P.total
  if (typeof s.remain === "number" && s.remain >= 0) P.remain = s.remain
  P.cycle = s.cycle || P.cycle
  if (s.running) {
    P.running = true
    P.endAt = s.endAt || (Date.now() + P.remain * 1000)
    if (!P.timer) P.timer = setInterval(pomoTick, 1000)
    pomoPersist()
  } else {
    P.running = false
    if (P.timer) { clearInterval(P.timer); P.timer = null }
    try { localStorage.removeItem("hub-pomo") } catch (e) { /* noop */ }
  }
  pomoRender()
  showFloatTimer()
}
async function pullClockAction() {
  try {
    const r = await fetch(getServer() + "/api/hub/pomo/state", { headers: clockHeaders() })
    if (!r.ok) return
    const j: any = await r.json()
    const a = j && j.action
    if (a === "toggle" || a === "reset") {
      adoptPomoState(j)
      suppressPushUntil = Date.now() + 1600
      await fetch(getServer() + "/api/hub/pomo/action/ack", { method: "POST", headers: clockHeaders() }).catch(() => { })
    }
  } catch (e) { /* noop */ }
}
let pomoBridgeTimer: any = null
export function startPomoBridge() {
  if (pomoBridgeTimer) clearInterval(pomoBridgeTimer)
  pushPomoState()
  // 只「拉」不再「推」：
  // 每 1.5 秒回推一次，多开一个标签就会把别人刚改的状态盖回去（小窗按暂停随即被弹回）。
  // 现在服务端是计时的权威，浏览器只在自己**主动**点了开始/暂停/重置时才推。
  pomoBridgeTimer = setInterval(() => { pullClockAction() }, 1500)
}
export async function showDesktopClock(): Promise<boolean> {
  try {
    const r = await fetch(getServer() + '/api/hub/clock/show', { method: 'POST', headers: clockHeaders() })
    return r.ok
  } catch (e) { return false }
}
export async function hideDesktopClock(): Promise<boolean> {
  try {
    const r = await fetch(getServer() + '/api/hub/clock/hide', { method: 'POST', headers: clockHeaders() })
    return r.ok
  } catch (e) { return false }
}
export function pomoVisibilityFix() {
  const P = state.pomo
  if (!document.hidden && P.running) {
    P.remain = Math.max(0, Math.round((P.endAt - Date.now()) / 1000))
    pomoRender()
    if (P.remain <= 0) pomoComplete()
  }
}
export async function loadFocus() {
  const f = await apiHub('/focus?days=7')
  state.focus = f
  return f
}
export function focusTodayView() {
  const f = state.focus
  if (!f) return { count: 0, focus_min: 0 }
  return f.data[f.data.length - 1] || { count: 0, focus_min: 0 }
}
export function focusTotalView() {
  const f = state.focus
  return f ? ('7 天 ' + f.total_count + ' 个 · ' + f.total_min + ' 分钟') : ''
}
export function focusChartView() {
  const f = state.focus
  if (!f) return []
  const max = Math.max(...f.data.map((d: any) => d.focus_min), 1)
  const labels = ['一', '二', '三', '四', '五', '六', '日']
  return f.data.map((d: any, i: number) => {
    const h = Math.round(d.focus_min / max * 100)
    const wd = labels[(new Date(d.date).getDay() + 6) % 7]
    const isToday = i === f.data.length - 1
    return {
      date: d.date,
      count: d.count,
      focus_min: d.focus_min,
      h: d.focus_min ? h : 3,
      wd,
      isToday,
      tip: d.date + '：' + d.count + ' 个番茄 / ' + d.focus_min + ' 分钟',
    }
  })
}

/* ---------------- 反馈 ---------------- */
export async function loadFeedback() {
  const f = await apiHub('/feedback?n=5')
  state.feedback = f.items || []
}

/* ---------------- 知识库 ---------------- */
const LIB_ICONS: Record<string, string> = {
  '抖音收藏': '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M14 9V5a8 8 0 0 1 8 8v3h-4v-3a4 4 0 0 0-4-4z"/><rect x="2" y="9" width="12" height="11" rx="2"/></svg>',
  '小红书收藏': '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 2l2.4 2.4L17 3l1 2.6 2.6 1-1 2.4L22 12l-2.4 2.4 1 2.4-2.6 1-1 2.6-2.6-1L12 22l-2.4-2.4-2.6 1-1-2.6-2.4-1 1-2.4L2 12l2.4-2.4-1-2.4 2.6-1L7 3l2.6 1z"/></svg>',
  '知乎收藏': '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="10"/><path d="M9 8h6M9 12h6M9 16h4"/></svg>',
  'B站收藏': '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 8h16v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8z"/><path d="M8 8V5a2 2 0 0 1 4 0v3"/><path d="M12 8V5a2 2 0 0 1 4 0v3"/></svg>',
  'LLM-Wiki': '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 2a7 7 0 0 0-7 7c0 3 2 4 2 6h10c0-2 2-3 2-6a7 7 0 0 0-7-7z"/><path d="M9 19a3 3 0 0 0 6 0"/></svg>',
}
export async function loadLibrary() {
  const lib = await apiHub('/library')
  state.library = {
    roots: (lib.roots || []).map((r: any) => ({
      name: r.name,
      count: r.count,
      recent: r.recent || [],
      icon: LIB_ICONS[r.name] || '',
    })),
  }
}

/* ---------------- AI 课堂（OpenMAIC） ---------------- */
async function apiSend(path: string, method: string, body?: any) {
  const r = await hubFetch(path, {
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!r.ok) {
    let detail = ''
    try { const j = await r.json(); detail = j.detail || JSON.stringify(j) } catch (e) { detail = (await r.text()).slice(0, 200) }
    throw new Error(detail || ('HTTP ' + r.status))
  }
  return r.json()
}
function omSize(b: number) { return b < 1024 ? b + ' B' : b < 1048576 ? (b / 1024).toFixed(1) + ' KB' : (b / 1048576).toFixed(1) + ' MB' }
function omDate(ms: number) {
  const d = new Date(ms)
  return d.getFullYear() + '.' + String(d.getMonth() + 1).padStart(2, '0') + '.' + String(d.getDate()).padStart(2, '0')
}
function omShort(p: string) {
  const parts = String(p).replace(/[\\/]+$/, '').split(/[\\/]/).filter(Boolean)
  return parts.slice(-2).join('\\')
}
export async function omLoadStatus() {
  try {
    const s = await apiHub('/openmaic/status')
    state.om.status = s
    return s
  } catch (err: any) {
    state.om.status = { error: err.message }
    return state.om.status
  }
}
export function omStatusView() {
  const s = state.om.status
  if (!s) return { line: '读取中…', running: false, url: '', version: '', port: '' }
  if (s.error) return { line: '服务状态读取失败：' + s.error, running: false, url: '', version: '', port: '' }
  const app = s.app || {}
  const line = app.running
    ? '<span style="color:var(--green)">●</span> 运行中 · v' + esc(app.version || '?') + ' · 端口 ' + s.port
    : '<span style="color:var(--amber)">●</span> 未启动 · 点右边按钮按需拉起（约 10 秒）'
  return { line, running: !!app.running, url: s.url || '', version: app.version || '', port: s.port || '' }
}
export async function omStartSvc() {
  state.om.starting = true
  try {
    await apiSend('/openmaic/start', 'POST')
    showToast('OpenMAIC 已启动 ✓')
  } catch (err: any) { showErr('启动失败：' + err.message) }
  state.om.starting = false
  await omLoadStatus()
}
export async function omStopSvc() {
  try { await apiSend('/openmaic/stop', 'POST'); showToast('已停止') }
  catch (err: any) { showErr('停止失败：' + err.message) }
  await omLoadStatus()
}
export async function omLoadDocs(refresh = false) {
  try {
    const d = await apiHub('/openmaic/docs' + (refresh ? '?refresh=1' : ''))
    state.om.docs = d.docs || []
    state.om.roots = d.roots || []
  } catch (err: any) {
    state.om.docs = []
    state.om.roots = []
    showErr('文档读取失败：' + err.message)
  }
}
export function omRootChipsView() {
  const chips = [{ label: '全部 ' + state.om.docs.length, root: '', active: !state.om.root, title: '' }]
  ;(state.om.roots || []).forEach((r: any) => {
    chips.push({
      label: esc(omShort(r.path)) + ' · ' + (r.exists ? r.count : '不可用'),
      root: r.path,
      active: state.om.root === r.path,
      title: r.path,
    })
  })
  return chips
}
export function omFiltered() {
  const q = state.om.q.trim().toLowerCase()
  return state.om.docs.filter((d: any) => {
    if (state.om.root && d.root !== state.om.root) return false
    if (!q) return true
    return d.title.toLowerCase().includes(q)
      || d.relPath.toLowerCase().includes(q)
      || (d.excerpt || '').toLowerCase().includes(q)
  })
}
export function omDocsView() {
  const list = omFiltered()
  const shown = list.slice(0, state.om.limit)
  return {
    total: state.om.docs.length,
    count: list.length,
    more: list.length > state.om.limit ? list.length - state.om.limit : 0,
    docs: shown.map((d: any) => ({
      absPath: d.absPath,
      title: d.title,
      relPath: d.relPath,
      excerpt: d.excerpt || '（无预览）',
      meta: omDate(d.mtime) + ' · ' + omSize(d.size) + ' · ≈' + d.approxWords + ' 字',
      on: !!state.om.sel[d.absPath],
    })),
  }
}
export function omSelInfo() {
  const picked = state.om.docs.filter((d: any) => state.om.sel[d.absPath])
  const chars = picked.reduce((s: number, d: any) => s + Math.round(d.approxWords * 1.6), 0)
  return {
    count: picked.length,
    chars,
    text: picked.length ? '已选 ' + picked.length + ' 篇 · 合计 ≈' + chars + ' 字符' : '未选文档',
  }
}
export function omToggleDoc(path: string) {
  if (state.om.sel[path]) delete state.om.sel[path]
  else state.om.sel[path] = 1
}
export function omSelAll(max = 10) {
  const list = omFiltered().slice(0, max)
  list.forEach((d: any) => { state.om.sel[d.absPath] = 1 })
  if (omFiltered().length > list.length) showToast('已选前 ' + max + ' 篇（一次别选太多）')
}
export function omSelNone() { state.om.sel = {} }
export async function omGenerate(name: string) {
  const picked = state.om.docs.filter((d: any) => state.om.sel[d.absPath]).map((d: any) => d.absPath)
  await apiSend('/openmaic/generate', 'POST', { paths: picked, mode: state.om.mode, name })
  showToast('已提交，生成中 ✓')
  await omLoadJobs()
}
export async function omTopicGenerate(topic: string) {
  if (!topic) { showErr('先写一个主题'); return }
  await apiSend('/openmaic/generate', 'POST', { paths: [], mode: 'merge', name: topic, topic: topic })
  showToast('已提交，生成中 ✓')
  await omLoadJobs()
}
export async function omLoadJobs() {
  try {
    const j = await apiHub('/openmaic/jobs?limit=30')
    state.om.jobs = j.jobs || []
  } catch (err: any) {
    state.om.jobs = []
  }
}
export function omJobsView() {
  const js = state.om.jobs
  const running = js.filter((j: any) => !j.done).length
  return {
    running,
    tag: js.length ? (running + ' 进行中 / ' + js.length) : '—',
    jobs: js.map((j: any) => {
      const state_ = j.status === 'interrupted' ? '<span style="color:var(--red)">中断</span>'
        : j.error ? '<span style="color:var(--red)">失败</span>'
          : j.done ? '<span style="color:var(--green)">完成</span>'
            : '<span style="color:var(--primary)">' + esc(j.status || '…') + '</span>'
      const meta = [j.message, (j.sources && j.sources.length) ? (j.sources.length + ' 篇材料') : '', j.created_at ? j.created_at.slice(11, 16) : '']
        .filter(Boolean).join(' · ')
      return { label: j.label, state: state_, meta, url: j.url || '', progress: Math.max(2, Math.min(100, j.progress || 0)), error: j.error || '' }
    }),
  }
}
let omTimer: any = null
export function omStartPoll() {
  if (omTimer) clearInterval(omTimer)
  omTimer = setInterval(() => {
    if (state.view !== 'classroom') return
    if (state.om.jobs.some((j: any) => !j.done && j.status !== 'interrupted')) omLoadJobs()
  }, 6000)
}
export function omStopPoll() { if (omTimer) { clearInterval(omTimer); omTimer = null } }

/* ---------------- 视图切换 / 启动 ---------------- */
const LOADERS: Record<string, () => Promise<any>> = {
  // 概览与今日共用同一份数据（/today），少打一次请求
  overview: loadToday,
  today: loadToday,
  plans: loadPlans,
  review: loadReview,
  focus: loadFocus,
  feedback: loadFeedback,
  library: loadLibrary,
  // 设置页：进来先把 PC 上的设置读一遍（壁纸/强调色/透明度/标语）
  settings: openSettings,
}
export async function showHubView(view: string) {
  state.view = view
  if (view === 'classroom') {
    await Promise.all([omLoadStatus(), omLoadDocs(), omLoadJobs()])
    omStartPoll()
  } else {
    omStopPoll()
    const loader = LOADERS[view]
    if (loader) {
      try { await loader() } catch (err: any) { showErr('加载失败：' + err.message) }
    }
  }
  if (view === 'today') { try { await loadHeat() } catch (e) { /* noop */ } }
}
export const hubViews = ['overview', 'today', 'plans', 'review', 'focus', 'feedback', 'library', 'classroom', 'settings']

export async function initHub() {
  // 桌面小窗要靠浏览器同步计时状态（每 1.5 秒一次）
  startPomoBridge()
  const today = new Date()
  const wd = ['日', '一', '二', '三', '四', '五', '六'][today.getDay()]
  todayLabel.value = today.getFullYear() + '年' + (today.getMonth() + 1) + '月' + today.getDate() + '日 · 星期' + wd
  try {
    const saved = localStorage.getItem('hub-scene')
    if (saved) { setScene(saved, false) }
  } catch (e) { /* noop */ }
  // 深链：#/hub/review 直达对应视图
  const hashView = (location.hash || '').replace(/^#\/hub\/?/, '')
  if (hashView && hubViews.indexOf(hashView) >= 0) state.view = hashView
  // 加载服务端自定义设置
  try {
    state.settings = await apiHub('/settings')
    applyAllCustom()
    const s = state.settings
    if (s.scene && SLOGANS[s.scene]) setScene(s.scene, false)
    sloganText.value = s.slogan || SLOGANS[sceneRef.value]
  } catch (e) { /* noop */ }
  try {
    await showHubView(state.view)
    state.pomo.total = state.pomo.minutes * 60
    state.pomo.remain = state.pomo.total
    pomoRender()
    pomoResumeFromStorage()
    state.loading = false
  } catch (err: any) {
    state.loading = false
    showErr('连接失败：' + err.message + '。请确认 PC 端工作台服务已启动（端口 8637）。')
  }
}

const todayLabel = ref('')
export const hubTodayLabel = readonly(todayLabel)

/* 系统返回键：非今日视图先回今日 */
export function goBackApp(): string {
  if (state.view !== 'today') { showHubView('today'); return 'ok' }
  return 'none'
}

export { state as hubState, sceneRef as hubScene, SLOGANS, WP_GRADIENTS }

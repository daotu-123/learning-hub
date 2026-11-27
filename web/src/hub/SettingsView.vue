<template>
  <div class="settings-view">
    <div class="settings-grid">
      <!-- ── 主题 ── -->
      <div class="card">
        <div class="card-head"><span>主题</span><span class="tag">点了即时预览</span></div>

        <div class="set-group">
          <label>场景（决定底色色温）</label>
          <div class="seg-row">
            <button
              v-for="sc in sceneKeys"
              :key="sc"
              class="seg"
              :class="{ active: hubScene === sc }"
              @click="onScene(sc)"
            >{{ SCENE_LABELS[sc] }}</button>
          </div>
        </div>

        <div class="set-group">
          <label>强调色</label>
          <div class="color-row">
            <span
              v-for="c in ACCENT_PRESETS"
              :key="c"
              class="color-dot"
              :class="{ active: curAccent === c }"
              :style="{ background: c, color: c }"
              :title="c"
              @click="onAccent(c)"
            ></span>
            <span class="color-custom">
              <input type="color" :value="curAccent" @input="onCustomColor">
            </span>
          </div>
        </div>

        <div class="set-group" style="margin-bottom:0">
          <label>玻璃透明度（卡片透出壁纸的程度）</label>
          <div class="range-row">
            <input type="range" min="20" max="90" :value="curGlass" @input="onGlass">
            <span class="range-val">{{ curGlass }}%</span>
          </div>
        </div>
      </div>

      <!-- ── 壁纸 ── -->
      <div class="card">
        <div class="card-head"><span>壁纸</span><span class="tag">{{ wpItems.length }} 张</span></div>
        <div class="wp-grid">
          <div
            v-for="wp in wpItems"
            :key="wp.key"
            class="wp-item"
            :class="{ active: wp.active }"
            @click="onWallpaper(wp.key)"
          >
            <div class="thumb" :style="{ background: wp.bg }"></div>
            <div class="nm">{{ wp.label }}</div>
          </div>
          <label class="wp-upload">
            📷 上传自定义壁纸
            <input type="file" accept="image/*" @change="onWpUpload">
          </label>
        </div>
        <p class="hint">上传的图会存到 PC 上（最长边压到 2400px），换设备打开同步生效。</p>
      </div>

      <!-- ── 标语 ── -->
      <div class="card">
        <div class="card-head"><span>标语</span></div>
        <input
          type="text"
          class="text-input"
          v-model="sloganInput"
          placeholder="例如：让每一次专注，都留下生长的痕迹"
          maxlength="40"
        >
        <p class="hint">留空 = 用场景默认标语（{{ defaultSlogan }}）。</p>
      </div>

      <!-- ── 悬浮专注钟 ── -->
      <div class="card">
        <div class="card-head"><span>专注悬浮时钟</span><span class="tag">{{ floatEnabled ? '已开启' : '已关闭' }}</span></div>
        <div class="switch-row">
          <span class="switch-label">选好时长后把小时钟浮在页面右下角</span>
          <button
            class="switch"
            :class="{ on: floatEnabled }"
            role="switch"
            :aria-checked="floatEnabled ? 'true' : 'false'"
            @click="onToggleFloat"
          ><i></i></button>
        </div>
        <p class="hint">
          「放到桌面上」是**独立的置顶小窗**：学习中枢最小化、切到别的软件，它都在最上层，
          可以拖、可以暂停、点 × 关掉。页面右下角那个只是同一块表在网页里的显示。
        </p>
        <div class="row-actions">
          <button class="btn btn-ghost" :disabled="!floatEnabled" @click="onShowFloat">页面里显示</button>
          <button class="btn btn-primary" @click="onDesktopClock">放到桌面上（置顶）</button>
        </div>
      </div>

      <!-- ── AI 助手 ── -->
      <div class="card" v-if="!IS_APP">
        <div class="card-head"><span>AI 助手</span><span class="tag">DeepSeek</span></div>
        <input
          type="password"
          class="text-input"
          v-model="aiKeyInput"
          placeholder="sk-…（留空保存 = 清除）"
          autocomplete="off"
        >
        <div class="row-actions">
          <button class="btn btn-ghost" @click="onAiKeySave">保存 Key</button>
          <span class="hint" style="margin:0">{{ aiKeyHint }}</span>
        </div>
      </div>

      <!-- ── 服务端地址（只有 APK 需要） ── -->
      <div class="card" v-if="IS_APP">
        <div class="card-head"><span>服务器地址</span></div>
        <input
          type="text"
          class="text-input"
          v-model="serverInput"
          placeholder="例如 http://192.168.1.8:8637"
          inputmode="url"
        >
        <p class="hint">留空 = 用门户统一设置。</p>
      </div>

      <!-- ── 账号 ── -->
      <div class="card span-2">
        <div class="card-head"><span>账号</span><span class="tag">{{ accountTag }}</span></div>
        <div class="pwd-grid">
          <input type="password" class="text-input" v-model="oldPwd" placeholder="原口令" autocomplete="current-password">
          <input type="password" class="text-input" v-model="newPwd" placeholder="新口令（至少 12 位）" autocomplete="new-password">
          <input type="password" class="text-input" v-model="confirmPwd" placeholder="再输一遍新口令" autocomplete="new-password">
        </div>
        <div class="row-actions">
          <button class="btn btn-ghost" :disabled="pwdBusy" @click="onChangePassword">
            {{ pwdBusy ? '提交中…' : '修改口令' }}
          </button>
          <button class="btn btn-ghost danger" @click="onLogout">退出登录</button>
          <span class="hint" style="margin:0">{{ pwdMsg || '改口令会让其他设备全部下线。' }}</span>
        </div>
      </div>
    </div>

    <!-- 保存条：主题/壁纸/强调色是即时预览，点这里才写进 PC 的设置文件 -->
    <div class="save-bar">
      <span class="hint" style="margin:0">主题、壁纸、强调色、透明度都是即时预览；点保存才会写进 PC 并同步到手机。</span>
      <button class="btn btn-primary" @click="onSave">保存设置</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  hubState, hubScene, setScene,
  openSettings, saveSettings, uploadWallpaper,
  setSettingWallpaper, setSettingAccent, setSettingGlass,
  saveAiKey, showErr, showToast,
  ACCENT_PRESETS, WP_GRADIENTS,
  floatTimerEnabled, setFloatTimerEnabled, reopenFloatTimer, showDesktopClock,
} from './hubStore'
import { IS_APP, getServer, setServer as saveServerAddr, api } from '@/api/server'
import { clearSession, saveSession } from '@/auth/session'

defineOptions({ name: 'SettingsView' })

const router = useRouter()

const SCENE_LABELS: Record<string, string> = { rain: '雨林', snow: '雪日', cloud: '暖云' }
const sceneKeys = Object.keys(SCENE_LABELS)

const curAccent = computed(() => (hubState.settings || {}).accent || '#3f9160')
const curGlass = computed(() => (hubState.settings || {}).glass || 55)
const defaultSlogan = computed(() => {
  const m: Record<string, string> = {
    rain: '在雨声里沉浸，让每一段专注都有节奏。',
    snow: '雪落无声，把注意力留给眼前这一页。',
    cloud: '云慢一点，思路也就跟上了。',
  }
  return m[hubScene.value] || '让每一次专注，都留下生长的痕迹'
})

const wpItems = computed(() => {
  const s: any = hubState.settings || {}
  const builtins = s.builtins || {}
  const items = Object.entries(builtins).map(([key, label]) => ({
    key,
    label: label as string,
    bg: WP_GRADIENTS[key] || 'linear-gradient(135deg,#eef4ea,#e2ece0)',
    active: s.wallpaper === key,
  }))
  // 当前自定义壁纸（如有）
  if (s.wallpaper && !builtins[s.wallpaper]) {
    items.push({ key: s.wallpaper, label: '自定义壁纸', bg: "url('" + s.wallpaper + "') center/cover", active: true })
  }
  return items
})

const sloganInput = ref('')
const serverInput = ref('')
const aiKeyInput = ref('')
const aiKeyHint = ref('Key 只保存在本机。')
const accountTag = ref('本机免登录')

/* 每次进设置页都从服务端把当前设置读一遍，避免显示的是别处改之前的旧值 */
async function refresh() {
  const s = await openSettings()
  sloganInput.value = (s && s.slogan) || ''
  serverInput.value = getServer()
  if (!IS_APP) {
    try {
      const r = await fetch(getServer() + '/api/hub/aiconfig')
      const c = await r.json()
      aiKeyHint.value = c.configured ? ('已配置：' + (c.masked || '已配置')) : '尚未配置 Key'
    } catch (e) { /* noop */ }
  }
}
watch(() => hubState.view, (v) => { if (v === 'settings') refresh() }, { immediate: true })

function onScene(sc: string) { setScene(sc) }
function onAccent(c: string) { setSettingAccent(c) }
function onWallpaper(k: string) { setSettingWallpaper(k) }
function onCustomColor(e: Event) { setSettingAccent((e.target as HTMLInputElement).value) }
function onGlass(e: Event) { setSettingGlass(parseInt((e.target as HTMLInputElement).value, 10)) }

/* 悬浮钟开关 */
const floatEnabled = computed(() => floatTimerEnabled.value)
function onToggleFloat() { setFloatTimerEnabled(!floatEnabled.value) }
function onShowFloat() { reopenFloatTimer() }
async function onDesktopClock() {
  const ok = await showDesktopClock()
  if (ok) showToast('小时钟已放到桌面 ✓')
  else showErr('桌面小窗没起来：本地服务没响应')
}
function onWpUpload(e: Event) {
  const file = (e.target as HTMLInputElement).files && (e.target as HTMLInputElement).files![0]
  if (file) uploadWallpaper(file)
}

async function onSave() {
  if (IS_APP) {
    const ns = serverInput.value.trim().replace(/\/+$/, '')
    if (ns !== getServer()) { saveServerAddr(ns); location.reload(); return }
  }
  try {
    await saveSettings(sloganInput.value.trim())
  } catch (err: any) { showErr('保存失败：' + err.message) }
}

async function onAiKeySave() {
  try {
    const c: any = await saveAiKey(aiKeyInput.value)
    aiKeyInput.value = ''
    aiKeyHint.value = c.configured ? '已保存，AI 助手就绪' : '已清除 Key'
  } catch (err: any) { showErr('保存失败：' + err.message) }
}

/* ── 账号 ── */
const oldPwd = ref('')
const newPwd = ref('')
const confirmPwd = ref('')
const pwdBusy = ref(false)
const pwdMsg = ref('')

async function onLogout() {
  try {
    await api('/api/auth/logout', { method: 'POST' })
  } catch (e) {
    // 服务端不可达也要能登出：本地清干净比"留着等下次成功"更重要
  }
  clearSession()
  router.replace('/login')
}

async function onChangePassword() {
  pwdMsg.value = ''
  if (newPwd.value.length < 12) { pwdMsg.value = '新口令至少 12 位'; return }
  if (newPwd.value !== confirmPwd.value) { pwdMsg.value = '两次输入的新口令不一致'; return }
  pwdBusy.value = true
  try {
    const r = await api<{ token: string }>('/api/auth/password', {
      method: 'PUT',
      body: JSON.stringify({ old_password: oldPwd.value, new_password: newPwd.value }),
    })
    // 改口令会撤销全部旧会话，响应里带回来的新会话必须立刻换上，否则自己把自己踢下线
    if (!r || !r.token) throw new Error('响应缺少新令牌')
    saveSession(r.token)
    oldPwd.value = ''; newPwd.value = ''; confirmPwd.value = ''
    pwdMsg.value = '已修改，其他设备已下线'
    showToast('口令已更新 ✓')
  } catch (err: any) {
    if (err && err.status === 401) pwdMsg.value = '原口令不正确'
    else if (err && err.status === 400) pwdMsg.value = err.message
    else pwdMsg.value = '修改失败：' + (err && err.message)
  } finally {
    pwdBusy.value = false
  }
}
</script>

<style scoped>
.settings-view { display: flex; flex-direction: column; gap: 14px; }
.settings-grid { display: grid; grid-template-columns: 1fr; gap: 14px; }
@media (min-width: 900px) {
  .settings-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .span-2 { grid-column: 1 / -1; }
}
.settings-view .card { margin-bottom: 0; }

/* 场景三选（原来在顶部，挪进来当主题选项） */
.seg-row { display: flex; gap: 6px; background: var(--input); border: 1px solid var(--glass-border); border-radius: 999px; padding: 4px; }
.seg {
  flex: 1; border: none; background: transparent; color: var(--muted);
  font-size: 13px; font-family: inherit; padding: 7px 12px; border-radius: 999px;
  cursor: pointer; transition: all .2s;
}
.seg:hover { color: var(--fg); }
.seg.active { background: var(--primary); color: var(--primary-fg); font-weight: 600; }

.row-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 10px; }
.pwd-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 8px; }
.btn.danger { color: var(--red); }

/* 悬浮钟开关 */
.switch-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.switch-label { font-size: 13px; color: var(--muted); }
.switch {
  flex: none; width: 46px; height: 26px; border-radius: 999px; border: 1px solid var(--glass-border);
  background: rgba(37, 74, 52, .12); cursor: pointer; position: relative; transition: background .2s;
}
.switch i {
  position: absolute; top: 2px; left: 2px; width: 20px; height: 20px; border-radius: 50%;
  background: #fff; box-shadow: 0 1px 3px rgba(37, 74, 50, .25); transition: transform .2s;
}
.switch.on { background: var(--primary); border-color: var(--primary); }
.switch.on i { transform: translateX(20px); }

.save-bar {
  display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
  padding: 12px 16px; border: 1px solid var(--glass-border); border-radius: 12px;
  background: var(--glass); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
  /* 常驻在底部导航之上：改了一堆设置不用滚到底才能保存 */
  position: sticky; bottom: calc(var(--nav-h, 56px) + 10px); z-index: 6;
}
/* 窄屏：说明文字占地方，只留一个整宽按钮 */
@media (max-width: 720px) {
  .save-bar { padding: 8px 10px; }
  .save-bar .hint { display: none; }
  .save-bar .btn-primary { width: 100%; }
}
</style>

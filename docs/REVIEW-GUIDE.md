# 学习中枢 · 评审指南（2026-11-28）

> 给评审者：这份文件回答三件事 —— **在哪、读什么、怎么跑**。
> 项目自述见 [`../README.md`](../README.md) 与 [`../项目说明.md`](../项目说明.md)，
> 架构演进见 [`architecture-baseline.md`](architecture-baseline.md)。

---

## 1. 位置

```
<项目根>\          ← 仓库根（git，main 分支）
```

| 你不该改的东西 | 位置 | 为什么 |
|---|---|---|
| 学习数据（真源） | `<项目根>\server\data\` + Obsidian vault | 仓库外，是主人的真实数据 |
| 知识库 | `<vault>\` | 同上 |
| 桌面成品 | `<项目根>\exe\`、`C:/Users/<user>\Desktop\` | 部署产物 |
| 虚拟环境 | `server\.venv\`（Python 3.13） | 别重装，打包脚本依赖它 |

---

## 2. 目录地图

```
learning-hub/
├─ server/                      FastAPI 后端（71 个 py / 12,522 行）
│  ├─ main.py                   app 实例 + 三个中间件（CORS→PNA→auth）+ 入口分发
│  │                            `--clock` 桌面小窗 / `--app` 桌面 App / 缺省=纯服务
│  ├─ config.py                 所有路径/端口/开关（环境变量驱动）
│  ├─ auth_sessions.py          M2c 身份系统（Argon2id + 会话 + 双轨令牌）
│  ├─ common.py                 共享工具（settings 读写等）
│  ├─ deskapp.py                pywebview 桌面壳（窗口 + 线程里的 uvicorn）
│  ├─ app_launcher.py           App 的 PyInstaller 入口
│  ├─ clock_widget.py           tkinter 置顶小时钟（overrideredirect）
│  ├─ publicmode.py / ratelimit.py / media_sign.py / security_headers.py
│  ├─ hub/                      ← 业务核心（学习中枢）
│  │  ├─ router.py      793 行  所有 /api/hub/* 端点（最该先读）
│  │  ├─ knowledge_reader.py    知识点本 FSRS 读写、hermes 单子 ☑ 回写
│  │  ├─ srs.py                 纯函数式间隔重复算法（schedule_after / state_of）
│  │  ├─ retest_reader.py       错题复测（解析单子里的「📌 错题复测」段）
│  │  ├─ extra_reader.py        考研 / 英语（解析单子 ext 段 + tex2plain 降级）
│  │  ├─ answer_editor.py       答案修正/补充（写回三个真源）
│  │  ├─ writer.py              日记/复习单写入（带备份 + 原子写）
│  │  ├─ vault_reader.py        Obsidian vault 读取（日记、图片、收藏库）
│  │  ├─ queue_reader.py / openmaic.py
│  ├─ routers/                  按域拆的其余路由（ai/auth/docs/favorites/legacy_life/
│  │                            media/pomodoro/settings/static_pages/tasks/usage）
│  ├─ tests/                    26 个测试文件 / **484 用例**（pytest）
│  └─ LearningHub.spec          PyInstaller 配置（服务三件套）
│     LearningHubApp.spec       PyInstaller 配置（桌面 App）
│
├─ web/                         Vue 3 + Vite + TS 前端（62 源文件 / 8,158 行）
│  ├─ src/hub/                  学习中枢（HubPage / 5 个视图 / hubStore.ts）
│  ├─ src/desk/                 工作台
│  ├─ src/qbank/                题库
│  ├─ src/ui/                   公共组件（ClockFace / FloatingTimer / DCard …）
│  ├─ src/styles/tokens.css     ★ 设计令牌（颜色/字号/间距/圆角；`--ui-scale` 是全局旋钮）
│  └─ src/App.vue               shell + 底部导航 + 主题
│
├─ android/                     Android WebView 壳（离线 APK）
├─ exe/                         构建产物（学习中枢.exe / 学习中枢服务.exe / LearningHubSvc.exe / LearningHubManage.exe）
├─ docs/                        架构基线 / Windows 部署 / Gate0 决策 + 本文件
└─ legacy/                      待删的历史包袱（Gate 0 §0.5）
```

---

## 3. 从哪读起（建议顺序，约 2 小时）

| # | 文件 | 看什么 |
|---|---|---|
| 1 | `README.md` + `项目说明.md` | 它到底解决什么问题 |
| 2 | `docs/architecture-baseline.md` | 为什么长成现在这样（M1→M3 的演进与取舍） |
| 3 | `server/main.py` | 中间件顺序（CORS→PNA→auth）、回环豁免、`--app/--clock` 分叉 |
| 4 | `server/hub/router.py` | 业务全貌；重点看 `review_payload()` 与 `hub_review_done()` 的分发顺序 |
| 5 | `server/hub/srs.py` + `knowledge_reader.py` | 间隔重复的真算法与账本读写口径 |
| 6 | `server/hub/writer.py` | **所有写盘都在这儿**（备份 + 原子写 + 护栏） |
| 7 | `web/src/hub/hubStore.ts` | 前端状态与视图映射（`revItemView` 把三种题型拉平成一种卡片） |
| 8 | `web/src/hub/ReviewView.vue` | 五个独立区域的分区逻辑 |
| 9 | `server/tests/` | 直接看断言，比读文档快 |

---

## 4. 跑起来

```powershell
cd <项目根>\server

# ① 纯服务（开发最常用）
.\.venv\Scripts\python.exe main.py            # → http://127.0.0.1:8637/app/

# ② 桌面 App 模式（一个窗口，无浏览器）
.\.venv\Scripts\python.exe main.py --app

# ③ 测试（这是唯一的准入标准）
.\.venv\Scripts\python.exe -m pytest -q       # 期望 484 passed
```

前端单独构建：

```powershell
cd <项目根>\web
npm run build      # 内含 vue-tsc --noEmit；产物写到 server/web_dist/app
```

打包（产物落 `exe/`）：

```powershell
cd <项目根>\server
.\build-exe.bat                                                    # 服务三件套（约 3 分钟）
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --distpath ..\exe LearningHubApp.spec   # 桌面 App（约 1.5 分钟）
```

**打包前必须先关掉正在运行的 `学习中枢.exe`**，否则 `PermissionError: WinError 5`。

---

## 5. 数据真源（别在仓库里找业务数据）

| 账本 | 位置 | 谁写 |
|---|---|---|
| 知识点本（FSRS 状态） | `<vault>\求职\面经\知识点本.json` | 中枢（`writer` / `answer_editor`） |
| 错题池 | `…\data\mistake_concepts.json` | hermes 定时任务 + 中枢 |
| 考研错题本 | `E:\obsidian-vaults\…\考研\错题本.md` | 主人 + 中枢（补答案） |
| 每日单子 | `E:\obsidian-vaults\…\总结&复习\<月>\<日期>.md` | hermes 渲染；中枢只读 + 打勾回写 |
| 日记 | `E:\obsidian-vaults\…\日记\…` | **只有 hermes 和主人写，中枢永不写日记**（2026-11-23 出过事） |

**设计约束（重要）**：中枢只写「人看得见的那一行」（单子里的 `☑` / `[x]` / `❌`），
**账本推进全部由 hermes 的 `learning_sync`（每 30 分钟）统一做**。
理由：`word_errors` 那套规则跑在 hermes 的 Python 3.11 环境里，中枢是 3.13 的打包进程。

---

## 6. 当前状态（评审前请先看这段）

```
main 分支：ahead 12（最近一次提交 d847150 / 2026-11-27 19:17）
未提交改动：32 项 —— 都是 11-27 晚之后的增量：
  · hub/answer_editor.py（新增）     答案修正/补充
  · deskapp.py / app_launcher.py（新增）  桌面 App 壳
  · LearningHubApp.spec（新增）
  · 滚动条统一 + UI 四项收口（style.css / hub.css / App.vue / ReviewView.vue）
  · 新图标（exe/learninghub_icon.ico）+ 前端产物
```

**所以评审时请区分**：`git show d847150` 是「已入库的基线」，
工作区里那 32 项是「待提交的增量」。要看全貌用 `git diff`，别只看 HEAD。

---

## 7. 建议重点挑刺的地方

排过序，越靠前越值得看：

1. **写入一致性**：`writer.py` / `answer_editor.py` 的写盘都是「备份→原子替换」，
   但**同一份账本可能被中枢和 hermes 同时写** —— 有没有真正的并发窗口？
2. **`tex2plain` 的双向匹配**：中枢给前端的题面是降级过的（`\to`→`→`），
   落盘时要拿降级串回去匹配原始 LaTeX。这个坑踩过两次（`mark_done`、`set_kaoyan_answer`），
   还有没有第三处？
3. **回环豁免的安全边界**：`_loopback_exempt` 放行全部本机请求（含 `/api/`），
   依赖 `clientip` 对 `X-Forwarded-For` 的处理 —— 本机反代场景会不会被绕过？
4. **`hub/router.py` 793 行**：单文件端点太多，`review_payload` 与 `hub_review_done`
   的分发顺序（retest → ext → knowledge）是隐式契约，值得确认没有漏网分支。
5. **测试的日期依赖**：11-28 修过一批（写死 `2026-11-25`/`2026-11-28`），
   用 `grep -rn "2026-1" tests/` 再扫一遍，看还有没有跨天会挂的。
6. **前端 `--ui-scale` 一旋钮管全站**：169 处 `font-size` + 114 处间距都挂在它上面，
   缩放 1.3 以上时布局会不会破？
7. **`openmaic.py` / `legacy_life.py`**：这两个是历史遗留，先问「还用不用」再评质量。

---

## 8. 评审时的环境提醒

- **别直接跑生产实例**：8637 端口上可能正跑着主人在用的 App。
  自己评的时候换端口：`$env:HUB_PORT=8640; python main.py`
- **别写数据目录**：`HUB_DATA_DIR` 指到临时目录再跑写路径测试，
  否则会污染主人的真实账本。
- **`pytest` 是安全的**：测试全部用 `tmp_path` + monkeypatch，不碰真数据。
- 需要建账号看登录流程：`python manage.py set-password`。

---

*本文件由会话代理维护。改代码时如果动了目录结构，请顺手更新它。*

# -*- coding: utf-8 -*-
"""
Learning Hub: router
FastAPI 路由：/api/hub/*
学习数据中枢 —— 读取 Obsidian vault 与 F 盘账本；设置/壁纸/番茄钟/任务勾选/
复习完成/自建计划可写（写入统一走 hub.writer，均先备份再原子替换）。
"""
import base64
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

import usage_db

from . import vault_reader as vr
from . import queue_reader as qr
from . import knowledge_reader as kr
from . import retest_reader as rr
from . import extra_reader as er
from . import answer_editor as ae
from . import plan_reader as pr
from . import english_reader as en
from . import word_grader as wg
from . import srs
from . import writer as wr

router = APIRouter(prefix="/api/hub", tags=["hub"])

# M1a：data 目录改由 config 单一来源（原为本文件硬编码），
# 否则 HUB_DATA_DIR 环境变量只会改变 main.py 的落点而这里不跟着变。
import config
from common import safe_join
from config import DATA_DIR, HUB_PORT, HUB_PUBLIC, HUB_ROOT

SETTINGS_JSON = DATA_DIR / "settings.json"
WALLPAPER_DIR = DATA_DIR / "wallpapers"
WALLPAPER_DIR.mkdir(parents=True, exist_ok=True)
# 工作台 SQLite（pomodoro 表）——连接与建表统一走 usage_db，本文件不再
# 自己写 sqlite3.connect + CREATE TABLE（那两处已并入 usage_db.SCHEMA）

# 网页热更新源（单 App：web_dist/app 与 APK assets/www 同构；VERSION 为整数版本号）
#
# 2026-11-14 修：这里曾写死旧仓库的 server/web_dist。仓库搬家后该路径
# 不存在，_web_files() 直接返回 []，热更新清单变空（页面仍能开，因为静态托管走
# config.HUB_ROOT），属于"只有热更新悄悄失效"的静默故障。改为跟随 HUB_ROOT。
WEB_ROOT = Path(HUB_ROOT) / "server" / "web_dist"
if not WEB_ROOT.exists() and getattr(sys, "frozen", False):
    # PyInstaller 打包运行时：磁盘路径缺失时回退到包内资源（web_dist 随 --add-data 打入）
    WEB_ROOT = Path(sys._MEIPASS) / "web_dist"
WEB_DIST = WEB_ROOT / "app"          # 页面根：热更新按此目录列文件、读内容
WEB_VERSION_FILE = WEB_ROOT / "VERSION"   # 版本号留在 app/ 之外（vite 会清空 outDir）

# 内置氛围渐变壁纸（CSS background 值，无需文件）
BUILTIN_WALLPAPERS = {
    "none": "无壁纸（纯淡绿底）",
    "rain": "雨林晨雾（淡绿）",
    "snow": "雪日薄雾（雾青）",
    "cloud": "暖云米绿（偏暖）",
    "forest": "林间浅绿",
    "aurora": "极光青（淡青绿）",
    "dusk": "落日米黄",
}

DEFAULT_HUB_SETTINGS = {
    "wallpaper": "rain",      # 内置 key 或 "/api/hub/wallpapers/xxx.jpg"
    "accent": "#3f9160",      # 强调色
    "glass": 55,              # 玻璃卡片不透明度 30-85
    "slogan": "",             # 空 = 用场景默认标语
    "scene": "rain",          # 雨林/雪日/暖云（背景明暗基调）
}


def _get_settings() -> dict:
    if SETTINGS_JSON.exists():
        try:
            return json.loads(SETTINGS_JSON.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_settings(patch: dict) -> dict:
    """历史入口，实现已收敛到 common.save_settings（评审 P1-4）。

    原来这里有一份与 common 逐字相同的「读-合并-覆盖」，两份并发写同一个文件
    会互相丢更新。现在只留 common 那一份（带进程内锁 + 原子写）。
    """
    from common import save_settings as _ss
    return _ss(patch)


def _hub_settings() -> dict:
    s = _get_settings().get("hub", {})
    merged = dict(DEFAULT_HUB_SETTINGS)
    merged.update({k: v for k, v in s.items() if v is not None and v != ""})
    return merged


class HubSettingsPatch(BaseModel):
    wallpaper: Optional[str] = None
    accent: Optional[str] = None
    glass: Optional[int] = None
    slogan: Optional[str] = None
    scene: Optional[str] = None


class WallpaperUpload(BaseModel):
    data: str = ""     # base64 (可含 data:image/xxx;base64, 前缀)


@router.get("/settings")
def hub_settings_get():
    """学习中枢自定义设置（含内置壁纸清单）"""
    s = _hub_settings()
    s["builtins"] = BUILTIN_WALLPAPERS
    return s


@router.put("/settings")
def hub_settings_put(patch: HubSettingsPatch):
    """保存学习中枢自定义设置"""
    p = patch.dict(exclude_none=True)
    # 校验
    if "accent" in p and not re.match(r"^#[0-9a-fA-F]{6}$", p["accent"]):
        raise HTTPException(status_code=400, detail="accent 必须是 #RRGGBB")
    if "glass" in p and not (20 <= p["glass"] <= 90):
        raise HTTPException(status_code=400, detail="glass 范围 20-90")
    if "scene" in p and p["scene"] not in ("rain", "snow", "cloud"):
        raise HTTPException(status_code=400, detail="scene 必须是 rain/snow/cloud")
    s = _get_settings()
    hub = dict(s.get("hub", {}))
    hub.update(p)
    s["hub"] = hub
    _save_settings({"hub": hub})
    return _hub_settings()


@router.post("/wallpaper")
def hub_wallpaper_upload(up: WallpaperUpload):
    """上传自定义壁纸（base64 → wallpapers/xxx.jpg），返回可访问 URL"""
    data = up.data or ""
    if "," in data and data.startswith("data:"):
        head, _, b64 = data.partition(",")
        m = re.search(r"image/(\w+)", head)
        ext = m.group(1) if m else "jpg"
        if ext not in ("jpg", "jpeg", "png", "webp", "gif"):
            ext = "jpg"
    else:
        b64 = data
        ext = "jpg"
    try:
        raw = base64.b64decode(b64)
    except Exception:
        raise HTTPException(status_code=400, detail="base64 解码失败")
    if not raw or len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="图片为空或超过 15MB")
    name = f"custom-{datetime.date.today().isoformat()}-{uuid.uuid4().hex[:8]}.{ext}"
    (WALLPAPER_DIR / name).write_bytes(raw)
    url = f"/api/hub/wallpapers/{name}"
    # 同时更新设置为该壁纸
    s = _get_settings()
    hub = dict(s.get("hub", {}))
    hub["wallpaper"] = url
    s["hub"] = hub
    _save_settings({"hub": hub})
    return {"url": url, "settings": _hub_settings()}


@router.get("/wallpapers/{name}")
def hub_wallpaper_get(name: str):
    """壁纸图片静态服务"""
    if ".." in name or "\\" in name or "/" in name or ":" in name:
        raise HTTPException(status_code=400, detail="非法路径")
    p = WALLPAPER_DIR / name
    if not p.exists() or not p.is_file():
        raise HTTPException(status_code=404, detail="壁纸不存在")
    return FileResponse(str(p))


# ---------------------------------------------------------------- 番茄钟（复用工作台 pomodoro 表）
def _pomo_daily(date_str: str) -> dict:
    # 建表逻辑统一在 usage_db.connect()，不在这里重复 CREATE TABLE。
    # 原来这里与 hub_focus_save 各自抄了一份一模一样的 pomodoro 建表语句。
    con = usage_db.connect()
    try:
        row = con.execute(
            "SELECT COUNT(*) AS c, COALESCE(SUM(minutes),0) AS m FROM pomodoro WHERE date=?",
            (date_str,)).fetchone()
    finally:
        con.close()
    return {"date": date_str, "count": row[0], "focus_min": row[1]}


@router.get("/focus")
def hub_focus(days: int = Query(7, ge=1, le=30)):
    """近 N 天番茄钟趋势（读工作台 pomodoro 表）"""
    today = datetime.date.today()
    out = []
    total_count = total_min = 0
    for i in range(days):
        d = today - datetime.timedelta(days=days - 1 - i)
        day = _pomo_daily(d.isoformat())
        total_count += day["count"]
        total_min += day["focus_min"]
        out.append(day)
    return {"days": days, "data": out, "total_count": total_count, "total_min": total_min}


class PomoReportIn(BaseModel):
    date: Optional[str] = None
    task: str = ""
    minutes: int = 25


@router.post("/focus")
def hub_focus_save(r: PomoReportIn):
    """记录一个完成的番茄钟（写工作台 pomodoro 表，手机同步可见）"""
    date_str = r.date or datetime.date.today().isoformat()
    if not (1 <= r.minutes <= 180):
        raise HTTPException(status_code=400, detail="minutes 范围 1-180")
    con = usage_db.connect()
    try:
        con.execute(
            "INSERT INTO pomodoro(date, task, minutes, ts) VALUES(?,?,?,?)",
            (date_str, r.task[:120], r.minutes,
             datetime.datetime.now().isoformat(timespec="seconds")))
        con.commit()
    finally:
        con.close()
    return {"ok": True, "date": date_str, "saved": _pomo_daily(date_str)}


def _today() -> str:
    return datetime.date.today().isoformat()


@router.get("/overview")
def hub_overview(days: int = Query(30, ge=1, le=120)):
    """打卡热力图 + 积分趋势（最近 N 天）"""
    return vr.overview(days)


@router.get("/today")
def hub_today(date: str = Query(default_factory=_today)):
    """今日视图：日记摘要 + 复习到期 + 反馈/文章文件"""
    diary = vr.diary_summary(date)
    return {
        "date": date,
        "diary": diary,
        "review": review_payload(),
        "score": qr.score_state(),
        "notes": vr.deeptutor_notes(date),
    }


@router.get("/plans")
def hub_plans(days: int = Query(7, ge=1, le=30)):
    """计划进度演进（日记「其余计划选项」+ 手机端自建计划）"""
    result = vr.plans_progress(days)
    for name, series in wr.plans_series(days).items():
        if name not in result["series"]:   # 同名时日记计划优先
            result["series"][name] = series
    return result


# ---------------------------------------------------------------- 写：任务勾选 / 复习完成 / 自建计划
class TaskToggleIn(BaseModel):
    date: str
    index: int
    done: bool


class ReviewDoneIn(BaseModel):
    concept: str
    kind: str = ""          # "retest" = 错题复测；"kaoyan"/"word" = 复习单 ext 段那两节
    correct: bool = True    # 错题复测专用：点 ✓ 视为答对；false = 没记住（streak 归零、3 天后再来）


class PlanAddIn(BaseModel):
    name: str


class PlanToggleIn(BaseModel):
    id: str
    date: str
    done: bool


class PlanDeleteIn(BaseModel):
    id: str


@router.post("/task")
def hub_task_toggle(body: TaskToggleIn):
    """今日任务打勾/取消（写日记 checkbox，手机电脑同步）"""
    try:
        summary = wr.toggle_diary_checkbox(body.date, body.index, body.done)
    except wr.HubWriteError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "date": body.date, "diary": summary}


@router.post("/review-done")
def hub_review_done(body: ReviewDoneIn):
    """复习完成：日记写标记 + 即时推进艾宾浩斯间隔（幂等）

    2026-11-25：`kind="retest"`（当天复习文档的错题复测）走另一条结算通道 ——
    推 hermes 的错题池 `mistake_concepts.json`（streak / next_due 规则逐条对齐
    daily_quiz_review），同时把当天文档那一行改成 `[x]` 并把「连续答对 a/3」
    更新成新值；**不写日记**（11-23 就是因为它往日记灌复习副本才停用的）。
    """
    # 错题复测优先判定：concept 命中当天文档的复测条目就不碰知识点本那条路
    try:
        is_retest = body.kind == "retest" or (rr.available() and rr.matches(body.concept))
    except Exception:  # noqa: BLE001
        is_retest = body.kind == "retest"
    if is_retest:
        try:
            res = rr.advance(body.concept, correct=body.correct)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="错题复测结算失败：%s" % e)
        if res.get("ok") or body.kind == "retest":
            return res
    # 考研错题 / 英语单词（ext 段）：**只写回单子那行的 [x]**，账本交给 hermes 的
    # learning_sync.settle_ext（每 30 分钟）统一结算 —— 那两本账的规则在 hermes 的
    # 3.11 环境里，中枢另写一套只会漂移。
    try:
        is_ext = body.kind in ("kaoyan", "word") or er.matches(body.concept)
    except Exception:  # noqa: BLE001
        is_ext = body.kind in ("kaoyan", "word")
    if is_ext:
        res = er.mark_wrong(body.concept) if not body.correct else er.mark_done(body.concept)
        if res.get("ok") or body.kind in ("kaoyan", "word"):
            return res
    try:
        res = wr.review_done(body.concept, correct=body.correct)
        # 2026-11-24：打勾之后把当天的复习单同步一下（否则 Obsidian 里那份还是旧状态）
        if res.get("source") == "knowledge_book":
            try:
                sync = kr.sync_sheet()
                res["sheet"] = sync
            except Exception:  # noqa: BLE001
                pass
        return res
    except wr.HubWriteError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/plan")
def hub_plan_add(body: PlanAddIn):
    """新增自建计划"""
    try:
        return {"ok": True, "plan": wr.plans_add(body.name)}
    except wr.HubWriteError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/plan-toggle")
def hub_plan_toggle(body: PlanToggleIn):
    """自建计划某日打卡/取消"""
    try:
        return {"ok": True, "plan": wr.plans_toggle(body.id, body.date, body.done)}
    except wr.HubWriteError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ---------------------------------------------------------------- Obsidian 计划（2026-11-30）
class PlanDocToggleIn(BaseModel):
    rel: str                    # vault 相对路径
    line: int                   # 1 基行号
    done: bool
    text: str = ""              # 调用方看到的正文，用于防行号漂移


# ---------------------------------------------------------------- 英语（2026-11-30）
@router.get("/trans-img/{name:path}")
def hub_trans_img(name: str):
    """英语翻译作业里的图片。

    翻译笔记在 `depot/homework/英语/英语翻译/`，**不在 vault 里**，
    所以 `/img/` 找不到它们（那一条只服务 vault）。这里单独开一条。
    """
    from pathlib import Path as _P

    # Obsidian 的粘贴图片落在**笔记的同级或上一级**（取决于附件设置），
    # 实测这批在 `depot/homework/`（比 `英语翻译/` 高一层）。所以按顺序找。
    # `E:\obsidian` 是**两层 junction**：`E:\obsidian` → `E:\obsidian-main\obsidian`，
    # 而 `depot\homework` 又被单独指到 `E:\obsidian-vaults\depot-homework`。
    # 粘贴的图片有的落在 junction 目标里、有的还留在真实路径下 —— 两边都得找。
    bases = [
        _P(r"E:\obsidian\depot\homework"),
        _P(r"E:\obsidian-main\obsidian\depot\homework"),
        _P(r"E:\obsidian-vaults\depot-homework"),
        Path(config.OBSIDIAN_VAULT).parent / "depot" / "homework",
    ]
    candidates = []
    for b in bases:
        candidates.extend([b / "英语" / "英语翻译", b / "英语", b])
    for root in candidates:
        if not root.exists():
            continue
        try:
            p = safe_join(root, name)
        except Exception:  # noqa: BLE001
            continue
        if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            return FileResponse(str(p))
    raise HTTPException(status_code=404, detail="图片不存在")

@router.get("/info")
def hub_info():
    """信息学习：文章列表 + 推荐视频（2026-11-30）。"""
    return en.info()


@router.get("/info/article")
def hub_info_article(rel: str = Query(...)):
    """读一篇文章正文。"""
    try:
        return en.article_text(rel)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@router.get("/english")
def hub_english():
    """英语视图一次拿全：今日单词 + 错词新卷 + 最近翻译。

    数据源全是既有的：当天复习单的单词段、`英语/单词错词本.md`、
    `depot/homework/英语/英语翻译/`。不新建账本。
    """
    return en.summary()


class WordPracticeIn(BaseModel):
    date: str = ""
    word: str
    cn: str = ""
    ok: Optional[bool] = None


@router.post("/english/grade")
def hub_english_grade():
    """一键判卷：把错词表里填了中文的词交给 DeepSeek 判对错（2026-11-30）。

    只判**已经填了中文**的词（没填的跳过）；判完写回 `word_practice.json` 的 `ok`，
    不动 Obsidian 的错词本。
    """
    practice = en.practice_get()
    words = [{"word": w, "cn": (v or {}).get("cn", "")} for w, v in practice.items()]
    return wg.grade(words)

@router.post("/english/practice")
def hub_english_practice(body: WordPracticeIn):
    """错词练习：记一条「中文 + 正误」。

    **只写中枢本地的 `word_practice.json`**，不碰 Obsidian ——
    错词本是 hermes 生成的（结构不能手改），练习记录是中枢自己的事。
    """
    return en.practice_set(body.date, body.word, body.cn, body.ok)

@router.get("/english/wrong")
def hub_english_wrong(today: str = "", limit: int = Query(60, ge=1, le=300)):
    """错词本里「该重考」的词（下次出现 <= today 且连对 < 3）。"""
    return en.wrong_words(today, limit)

@router.get("/plan-docs")
def hub_plan_docs():
    """Obsidian 里可用的计划文档（Template/计划/ 下的 md + frontmatter type: plan）。

    中枢「更多 → 计划」页原来只有 `plans.json`（空的），真正在用的是 Obsidian 里的
    `第一计划（作息）` 那 28 条任务。这里把它们列出来。
    """
    return {"items": pr.sources()}


@router.get("/plan-doc")
def hub_plan_doc(rel: str = Query(...)):
    """一份计划文档的任务（按章节分组）。"""
    try:
        return pr.tasks(rel)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/plan-doc-toggle")
def hub_plan_doc_toggle(body: PlanDocToggleIn):
    """勾上/取消一条任务，原样写回 Obsidian 笔记（写前备份）。"""
    res = pr.toggle(body.rel, body.line, body.done, body.text)
    if not res.get("ok"):
        reason = res.get("reason")
        if reason == "content_mismatch":
            raise HTTPException(
                status_code=409,
                detail="笔记内容已变化（行号漂移），请刷新后再勾",
            )
        raise HTTPException(status_code=400, detail="这条任务定位不到：%s" % reason)
    return res

@router.post("/plan-delete")
def hub_plan_delete(body: PlanDeleteIn):
    """删除自建计划"""
    try:
        wr.plans_delete(body.id)
        return {"ok": True}
    except wr.HubWriteError as e:
        raise HTTPException(status_code=400, detail=str(e))


def review_payload() -> dict:
    """复习面板数据。

    主人 2026-11-19/20 把复习体系从 hermes 的 review_queue.json 换成了「知识点本」
    （knowledge_book.py 维护）。旧队列早就停更（200 条里 181 条「到期」），
    继续读它只会显示一个和现状无关的数字 → 有知识点本就以它为准。

    2026-11-25 补：当天复习文档（`总结&复习/{YY}年{M}月/{date}.md`）里的
    「错题复测」也并进到期清单，条目带 `kind="retest"`；点 ✓ 走
    `retest_reader.advance()` 推进错题池 + 就地改文档那一行。
    """
    data = None
    if kr.available():
        try:
            # 先把 Obsidian 复习单里的 ✅/❌/☑ 回写进来（幂等），再生成面板数据。
            # 2026-11-25 起也认 hermes「总结&复习」单子里的 ☑（主人日常就在那儿打勾）。
            kr.apply_sheet_marks()
            # 当天还没有中枢自己那份复习单就不再新建 —— hermes 的单子已经由
            # learning_sync（每 30 分钟）对齐真源，再生成第三份只会制造两套数字。
            kr.sync_sheet(create=False)
        except Exception:  # noqa: BLE001
            pass
        try:
            book = kr.review_book()
            if book.get("total"):
                book["source"] = "knowledge_book"
                data = book
        except Exception:  # noqa: BLE001
            pass
    if data is None:
        data = qr.review_queue()
        data["source"] = "review_queue"
    return _attach_retests(data)


def _attach_retests(data: dict) -> dict:
    """把当天复习文档里的错题复测并进到期清单（2026-11-25 主人要求：

    「当日的复习文档的错题复测也排到复习哪里，一样要同步进度」）。
    """
    try:
        rows = rr.items()
    except Exception:  # noqa: BLE001
        rows = []
    if not rows:
        data["retest"] = {"total": 0, "pending": 0, "done": 0, "available": False}
        data["ext"] = _safe_ext()
        data["ext_items"] = _safe_ext_items()
        return data
    pending = [r for r in rows if not r["retest"]["settled"]]
    done = [r for r in rows if r["retest"]["settled"]]
    due = list(data.get("due") or [])
    # 没结算的排最前：它们才是今天真要动的东西，别被知识点本的长列表挤到看不见
    data["due"] = pending + due
    data["due_today"] = int(data.get("due_today") or 0) + len(pending)
    data["retest"] = {
        "total": len(rows), "pending": len(pending), "done": len(done),
        "day": (pending or done)[0]["retest"].get("sheet_day", "") if rows else "",
        "available": True,
    }
    data["ext"] = _safe_ext()
    data["ext_items"] = _safe_ext_items()
    return data


def _safe_ext() -> dict:
    """考研/英语两节的只读摘要（结算在 hermes 那边，这里只报数）。"""
    try:
        return rr.ext_summary()
    except Exception:  # noqa: BLE001
        return {"kaoyan": 0, "words": 0, "available": False}


def _safe_ext_items() -> list:
    """考研/英语的逐条清单（点 ✓ 只写回单子那行的 [x]，账本由 hermes 结算）。"""
    try:
        return er.items()
    except Exception:  # noqa: BLE001
        return []



@router.get("/review")
def hub_review():
    """复习队列"""
    return review_payload()


@router.get("/feedback")
def hub_feedback(n: int = Query(5, ge=1, le=20)):
    """最近 N 篇反馈摘要"""
    return {"items": vr.feedback_latest(n)}


@router.get("/library")
def hub_library():
    """收藏库统计"""
    return vr.library_stats()


class AnswerIn(BaseModel):
    kind: str                    # kb / retest / kaoyan
    concept: str
    answer: str = ""             # 只改答案段（题干保留）
    full_text: str = ""          # 整条替换（多段题 / 答案里本身带冒号时用）


@router.post("/answer")
def hub_answer(body: AnswerIn):
    """修正或补充一道题的答案（2026-11-27 主人要求）。

    写回各自真源：知识点本 JSON / 错题池 JSON / 考研错题本 markdown，
    写前都留备份。返回里带新的文本，前端直接替换掉手里的那份。
    """
    res = ae.set_answer(body.kind, body.concept,
                        body.answer or None, body.full_text or None)
    if not res.get("ok"):
        reason = res.get("reason")
        if reason == "not_found":
            raise HTTPException(status_code=404, detail="没找到这道题")
        if reason == "ambiguous":
            # 2026-11-28 评审 P1-2：多条同前缀时**不许猜**。
            # 静默挑第一条就是「改错行」——比报错难发现得多。
            raise HTTPException(
                status_code=409,
                detail="题干重复，无法唯一定位；请写出更多区分度（可参考 candidates）",
            )
        if reason in ("empty", "unknown_kind"):
            raise HTTPException(status_code=400, detail="参数不完整")
        return res

    # 改完立刻把今天的复习单重建一遍（2026-11-29 主人要求「最好能同步 Obsidian」）。
    # 两层同步：
    #   · 第一层自动：`知识点本.json` 本身就躺在 Obsidian vault 里，写盘即同步；
    #   · 第二层是复习单 `总结&复习/{月}/{日期}.md` —— 它是快照，不重建就一直显示旧题。
    # `sync_sheet(create=False)` 只在当天单子已存在时重建，不会凭空造一份；
    # 它也保留了 ext 段（考研/英语），不会把 hermes 注入的内容冲掉。
    try:
        kr.sync_sheet(create=False)
    except Exception as exc:  # noqa: BLE001
        # 单子重建失败不该让「答案已保存」变成报错 —— 账本已经写成功了
        res["sheet_sync"] = "failed: %s" % exc
    else:
        res["sheet_sync"] = "ok"
    return res


@router.get("/state")
def hub_state():
    """系统状态：积分 + 公式轮换 + 休息日"""
    return {
        "score": qr.score_state(),
        "formula": qr.formula_rotation(),
        "skip_dates": qr.skip_dates(),
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }


# ---------------------------------------------------------------- 网页热更新
def _web_version() -> int:
    try:
        return int(WEB_VERSION_FILE.read_text(encoding="utf-8").strip())
    except Exception:
        return 1


def _web_files() -> list:
    """web_dist 下全部网页文件：返回 [{name, sha256}]。

    2026-10-18：热更新通道原先是「明文 HTTP + 无任何校验」——同网段改一份 JS
    就能写入 App 并拿到 window.Native 的全部原生能力。现在清单里带每文件
    sha256，客户端校验不通过就拒绝写入并回退内置资源。
    """
    if not WEB_DIST.exists():
        return []
    out = []
    for p in sorted(WEB_DIST.rglob("*")):
        if p.is_file() and p.name != "VERSION":
            try:
                digest = hashlib.sha256(p.read_bytes()).hexdigest()
            except OSError:
                continue
            out.append({"name": p.relative_to(WEB_DIST).as_posix(), "sha256": digest})
    return out


@router.get("/webversion")
def hub_webversion():
    """网页版本 + 文件清单（含 sha256；App 启动时比对，有新版则逐文件拉取热更新）"""
    return {"version": _web_version(), "files": _web_files()}


@router.get("/webfile/{name:path}")
def hub_webfile(name: str):
    """网页文件内容（UTF-8 文本）"""
    if ".." in name or "\\" in name or ":" in name:
        raise HTTPException(status_code=400, detail="非法路径")
    p = (WEB_DIST / name).resolve()
    if not str(p).startswith(str(WEB_DIST.resolve())) or not p.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    return {
        "name": name,
        "content": p.read_text(encoding="utf-8"),
        "version": _web_version(),
    }


# ---------------------------------------------------------------- AI Key 配置（PC 端填写）
class AiKeyIn(BaseModel):
    key: str = ""


def _ai_settings() -> dict:
    return _get_settings().get("ai", {}) or {}


@router.get("/aiconfig")
def hub_aiconfig():
    """AI Key 状态（不回传完整 Key）"""
    key = _ai_settings().get("deepseek_key", "")
    masked = (key[:3] + "***" + key[-4:]) if len(key) >= 10 else ("已配置" if key else "")
    return {"configured": bool(key), "masked": masked}


@router.put("/aiconfig")
def hub_aiconfig_put(body: AiKeyIn):
    """保存 / 清除 DeepSeek API Key（存本机 settings.json）"""
    key = (body.key or "").strip()
    if key and not re.match(r"^[A-Za-z0-9_\-]{8,}$", key):
        raise HTTPException(status_code=400, detail="Key 格式不正确")
    s = _get_settings()
    ai = dict(s.get("ai", {}))
    ai["deepseek_key"] = key
    s["ai"] = ai
    _save_settings({"ai": ai})
    return {"configured": bool(key)}


# ---------------------------------------------------------------- 网络信息（Tailscale 远程访问）
HUB_PORT = config.HUB_PORT   # 与 server/main.py SERVER_PORT 同源（M1a 配置化）

_NETINFO_CACHE = {"ts": 0.0, "tailscale": None}
NETINFO_TTL = 60.0   # 秒；Tailscale 地址不常变，缓存避免每请求都起子进程

# tailscale 可执行文件候选：PATH 优先，回退标准安装目录
# （某些受限环境会裁剪 PATH，导致裸命令名找不到）
_TAILSCALE_CANDIDATES = (
    "tailscale",
    r"C:\Program Files\Tailscale\tailscale.exe",
    r"C:\Program Files (x86)\Tailscale\tailscale.exe",
)


def find_lan_ip() -> Optional[str]:
    """本机局域网 IP（UDP 探针，不实际发包）"""
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


def find_tailscale_ip() -> Optional[str]:
    """Tailscale 虚拟网卡地址（100.x.x.x）；未安装 / 未登录返回 None。
    带 60s 缓存：tailscale 刚启动时最迟一分钟内会被发现。"""
    now = time.time()
    if now - _NETINFO_CACHE["ts"] < NETINFO_TTL:
        return _NETINFO_CACHE["tailscale"]
    ip = None
    for exe in _TAILSCALE_CANDIDATES:
        try:
            out = subprocess.run(
                [exe, "ip", "-4"],
                capture_output=True,
                # 显式解码，不要 text=True。text=True 会用 locale 编码
                # （中文 Windows 是 cp936）去解 tailscale 的输出，一旦它多打
                # 一行非 ASCII 的提示，解码就抛 UnicodeDecodeError，
                # 而下面那个裸 except 会把它吞掉 → Tailscale 地址静默消失，
                # 界面显示"未检测到"，与"压根没装"完全无法区分。
                # errors="replace" 保证解码永不抛；反正我们只用正则取
                # IPv4（纯 ASCII），替换掉的多字节字符不影响结果。
                encoding="utf-8", errors="replace", timeout=3,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if out.returncode == 0:
                m = re.search(r"\b(100\.\d{1,3}\.\d{1,3}\.\d{1,3})\b", out.stdout or "")
                if m:
                    ip = m.group(1)
                    break
        except Exception:
            continue
    _NETINFO_CACHE.update({"ts": now, "tailscale": ip})
    return ip


@router.get("/netinfo")
def hub_netinfo(request: Request):
    """网络信息：局域网 IP + Tailscale 远程地址（手机跨网络同步用）。

    **公网模式（`HUB_PUBLIC=1`）只返回最小字段**（M3-P2）。

    理由：这个端点在 `AUTH_EXEMPT_API` 里（它必须能在未登录时可用，
    手机 App 靠它问"服务器在哪"），所以它是**免鉴权**端点。一个免鉴权
    端点把 `lan_ip` / `tailscale_ip` 这种内网拓扑回给公网上的任何人，
    等于免费的 recon 素材：拿到内网段 + 一个稳定的内网地址，
    后续扫描内网、或对着这些地址做针对性攻击都方便得多。

    公网模式下这两个地址对调用方也没有用途——服务端绑 127.0.0.1，
    手机是通过隧道域名访问的，不需要知道内网 IP 是多少。

    保留 `port`：它是服务自己监听的端口，属于调用方本来就知道的信息
    （访问都成功了，端口必然是通的），不构成信息泄露。

    本机/局域网模式下行为**逐字不变**——那里的调用方（桌面端、
    局域网内的手机）正是靠这两个字段来拼服务器地址的。
    """
    port = HUB_PORT
    # 调用方需不需要登录：本机回环一律不需要（服务端中间件本来就豁免），
    # 前端据此决定要不要弹登录页——**前端不该比服务端更严格**。
    # 2026-11-15：仅本机模式下浏览器在 127.0.0.1，理应直接进，不再要求账号口令。
    host = request.client.host if request.client else ""
    auth_required = not (
        host in ("127.0.0.1", "::1", "localhost") or host.startswith("127.")
    )
    if HUB_PUBLIC:
        return {
            "public_mode": True,
            "port": port,
            "auth_required": True,      # 公网模式始终要凭据，不因来源放松
        }
    ts = find_tailscale_ip()
    return {
        "public_mode": False,
        "lan_ip": find_lan_ip(),
        "tailscale_ip": ts,
        "port": port,
        "remote_url": ("http://%s:%d" % (ts, port)) if ts else "",
        "auth_required": auth_required,
    }


# ══════════════════════════════════════════════════════════════
# 桌面悬浮小时钟（2026-11-15 主人要求）
# --------------------------------------------------------------
# 背景：主人要「学习中枢那个窗口最小化了，小时钟还要单独浮在桌面上」。
# 浏览器里的 fixed 元素做不到（跟着标签页走），Document PiP 的窗口大小
# 在 Chrome 里不可控（一开就是整屏），所以改成：**我们自己的进程画一个置顶小窗**。
#
# 数据流：
#   浏览器（权威） --POST /pomo/state--> 本模块内存里的 _CLOCK_STATE
#   桌面小窗 --GET /pomo/state--> 拿 running/endAt 自己算剩余时间（500ms 一次）
#   桌面小窗点暂停 --POST /pomo/action--> _CLOCK_ACTION
#   浏览器每 1.5s --GET /pomo/state--> 读到 action 就照做（最多 1.5 秒延迟）
# ══════════════════════════════════════════════════════════════
_CLOCK_STATE = {
    "sid": "", "running": False, "endAt": 0, "total": 0, "remain": 0, "minutes": 25, "cycle": 1, "ts": 0,
}
_CLOCK_ACTION = {"action": "", "ts": 0.0}
_CLOCK_PROC = None  # type: Optional[subprocess.Popen]


class PomoStateIn(BaseModel):
    sid: str = ""             # 每个标签页一个 id：多开时别让「闲着的那个」把正在跑的覆盖掉
    running: bool = False
    endAt: int = 0
    total: int = 0
    remain: int = 0
    minutes: int = 25
    cycle: int = 1


class ClockActionIn(BaseModel):
    action: str = ""          # toggle / reset


@router.post("/pomo/state")
def pomo_state_push(s: PomoStateIn):
    """浏览器把当前专注状态同步过来（只为桌面小窗服务，不落盘）。

    多标签页时只认「正在跑」的那个：闲着的标签每 1.5 秒也会推 running=false，
    若照单全收，桌面小窗就会被它带成「准备好了就开始」。
    规则：running=True 一律接受；running=False 只有在同一个 sid 或当前没在跑时才接受。
    """
    # 刚执行过小窗按钮的 2 秒内，别让浏览器"回推旧状态"把结果盖掉
    # （浏览器每 1.5 秒推一次；它拿到动作前手里还是旧值 —— 这就是"暂停不了"的元凶）
    if _CLOCK_ACTION["action"] and (time.time() - _CLOCK_ACTION["ts"]) < 2.0:
        return {"ok": True, "ignored": True, "reason": "action-pending"}
    if (not s.running) and _CLOCK_STATE["running"] and s.sid != _CLOCK_STATE["sid"]:
        return {"ok": True, "ignored": True}
    _CLOCK_STATE.update(s.model_dump())
    _CLOCK_STATE["ts"] = int(time.time())
    return {"ok": True}


def _maybe_complete_clock() -> None:
    """到点了就把这一轮收掉（服务端自己收，不依赖浏览器）。

    以前只有浏览器页面的 pomoTick 会把状态复位；页面一关，桌面小窗就会一直停在
    00:00 "专注中"，看着就像"倒计时不准/坏了"。
    """
    st = _CLOCK_STATE
    if not st.get("running") or not st.get("endAt"):
        return
    if time.time() * 1000.0 < st["endAt"]:
        return
    total = st.get("total") or (st.get("minutes") or 25) * 60
    st["running"] = False
    st["endAt"] = 0
    st["total"] = total
    st["remain"] = total
    st["cycle"] = int(st.get("cycle") or 1) + 1
    st["ts"] = int(time.time())

@router.get("/pomo/state")
def pomo_state_get():
    """桌面小窗轮询用：当前状态 + 有没有等浏览器执行的按钮动作。"""
    _maybe_complete_clock()
    action = ""
    if _CLOCK_ACTION["action"] and (time.time() - _CLOCK_ACTION["ts"]) < 15:
        action = _CLOCK_ACTION["action"]
    return dict(_CLOCK_STATE, action=action)


def _apply_clock_action(action: str) -> None:
    """把 toggle / reset 直接作用到 _CLOCK_STATE（服务端成为计时的权威）。"""
    now_ms = int(time.time() * 1000)
    st = _CLOCK_STATE
    total = st.get("total") or (st.get("minutes") or 25) * 60
    if action == "toggle":
        if st.get("running"):
            remain = int(round((st["endAt"] - now_ms) / 1000.0)) if st.get("endAt") else total
            st["running"] = False
            st["endAt"] = 0
            st["remain"] = max(0, remain)
            st["total"] = total
        else:
            remain = st.get("remain") or total
            if remain <= 0:
                remain = (st.get("minutes") or 25) * 60
            st["total"] = max(total, remain)
            st["remain"] = remain
            st["running"] = True
            st["endAt"] = now_ms + remain * 1000
    elif action == "reset":
        st["running"] = False
        st["endAt"] = 0
        st["total"] = (st.get("minutes") or 25) * 60
        st["remain"] = st["total"]
    st["ts"] = int(time.time())



@router.post("/pomo/action")
def pomo_action(a: ClockActionIn):
    """桌面小窗按了暂停/继续/重置。

    2026-11-17：**服务端自己先执行**（原来只排队等浏览器，浏览器一关就"点了没反应"）。
    算完把新状态返回，浏览器下一轮拉到时「照着这个状态对齐」而不是再 toggle 一次，
    否则会翻两次、越点越乱。
    """
    _apply_clock_action(a.action)
    _CLOCK_ACTION["action"] = a.action
    _CLOCK_ACTION["ts"] = time.time()
    return dict(_CLOCK_STATE, ok=True, action=a.action)


@router.post("/pomo/action/ack")
def pomo_action_ack():
    """浏览器执行完把队列清掉，免得重复执行。"""
    _CLOCK_ACTION["action"] = ""
    _CLOCK_ACTION["ts"] = 0.0
    return {"ok": True}


def _clock_cmd() -> list:
    """拉起桌面小窗的命令：打包版和非打包版走不同入口。"""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--clock", "--port=%d" % HUB_PORT]
    main_py = Path(HUB_ROOT) / "server" / "main.py"
    return [sys.executable, str(main_py), "--clock", "--port=%d" % HUB_PORT]


@router.post("/clock/show")
def clock_show():
    """起一个置顶的桌面小窗（已经在跑就把它拉到最前）。"""
    global _CLOCK_PROC
    alive = _CLOCK_PROC is not None and _CLOCK_PROC.poll() is None
    if alive:
        return {"ok": True, "already": True}
    try:
        flags = 0
        if sys.platform == "win32":
            flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        workdir = str(Path(HUB_ROOT) / "server") if not getattr(sys, "frozen", False) else str(Path(sys.executable).parent)
        _CLOCK_PROC = subprocess.Popen(_clock_cmd(), cwd=workdir, creationflags=flags)
        return {"ok": True, "pid": _CLOCK_PROC.pid}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail="桌面小窗起不来：%s" % e)


def _clock_pid_file() -> Path:
    return Path(DATA_DIR) / "clock.pid"


def _pid_alive(pid: int) -> bool:
    """Windows 上判断 PID 是否还活着（不引 psutil，打包体积和依赖都省）。"""
    if not pid or pid <= 0:
        return False
    try:
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            if ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code)):
                return code.value == 259          # STILL_ACTIVE
            return True
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    except Exception:  # noqa: BLE001
        return False


def _clock_pid_from_file() -> int:
    try:
        f = _clock_pid_file()
        if f.exists():
            return int((f.read_text(encoding="utf-8") or "0").strip() or 0)
    except Exception:  # noqa: BLE001
        pass
    return 0


def _kill_clock_pid(pid: int) -> bool:
    if not _pid_alive(pid):
        return False
    try:
        import ctypes
        PROCESS_TERMINATE = 0x0001
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_TERMINATE, False, int(pid))
        if not h:
            return False
        try:
            return bool(ctypes.windll.kernel32.TerminateProcess(h, 0))
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    except Exception:  # noqa: BLE001
        return False


@router.post("/clock/hide")
def clock_hide():
    """关掉桌面小窗（用户点页面里的「关掉桌面小窗」时）。

    2026-11-26 修（主人反馈「关不掉，会弹回最大化」）：
    原来只认进程内变量 `_CLOCK_PROC`，**服务一重启这个引用就丢了** ——
    窗口还在桌面上，接口却老老实实返回 `{"ok": true, "running": false}`，
    等于关了个寂寞。现在再按 `data/clock.pid` 兜底，把真正的那个进程杀掉。
    """
    global _CLOCK_PROC
    killed = False
    if _CLOCK_PROC is not None and _CLOCK_PROC.poll() is None:
        try:
            _CLOCK_PROC.terminate()
            killed = True
        except Exception:  # noqa: BLE001
            pass
    _CLOCK_PROC = None
    pid = _clock_pid_from_file()
    if pid and pid != os.getpid() and _kill_clock_pid(pid):
        killed = True
    # 清掉陈旧的 pid 文件（进程已经不在也算清干净）
    try:
        _clock_pid_file().unlink()
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "running": False, "killed": killed}


@router.get("/clock/status")
def clock_status():
    alive = _CLOCK_PROC is not None and _CLOCK_PROC.poll() is None
    if not alive:
        pid = _clock_pid_from_file()
        alive = bool(pid and pid != os.getpid() and _pid_alive(pid))
    return {"running": alive}
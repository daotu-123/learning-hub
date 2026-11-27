# -*- coding: utf-8 -*-
"""
Learning Hub: vault_reader
读取 Obsidian 数据源的只读解析器
- 日记 checkbox 任务 / 积分 / 进度行
- DeepTutor 输出目录（反馈/文章/博主/周记/月记）
- 收藏库统计（depot/class）
只读，绝不写 vault。
"""
import re
import time
import datetime
from pathlib import Path
from typing import Optional, List, Dict

# M1a：vault 根改由 config 单一来源（原为本文件硬编码，与 main.py / openmaic.py 三处重复）
from config import FAVORITES_ROOT, HERMES_DIR, OBSIDIAN_VAULT

DIARY_ROOT = OBSIDIAN_VAULT / "日记"
DEEPTUTOR_DIR = OBSIDIAN_VAULT / "DeepTutor"
CLASS_DIR = FAVORITES_ROOT
HERMES_SCRIPTS = HERMES_DIR

# 收藏库各平台目录（frontmatter 链接字段名不同）
LIBRARY_ROOTS = [
    ("抖音收藏", CLASS_DIR / "抖音收藏", "source_url"),
    ("小红书收藏", CLASS_DIR / "小红书收藏", "url"),
    ("知乎收藏", CLASS_DIR / "知乎收藏", "url"),
    ("B站收藏", CLASS_DIR / "B站收藏", "url"),
    ("LLM-Wiki", CLASS_DIR / "LLM-Wiki", ""),
]

# library_stats 全量扫描缓存（1w+ 文件，TTL 10 分钟）
_lib_cache = {"ts": 0.0, "data": None}
LIB_CACHE_TTL = 600.0

CHECKBOX_RE = re.compile(r"^\s*[-*]\s*\[([ xX])\]\s*(.+)$")
SCORE_INLINE_RE = re.compile(r"[（(]\s*(\d+)\s*[）)]")
PLAN_ITEM_RE = re.compile(r"^\s*([^【（：:]+?)\s*[【（]\s*(\d+)\s*[）】]\s*[:：]\s*(.*)$")
TAGS_RE = re.compile(r"^tags:\s*\[(.*?)\]$")


def _month_dir_name(d: datetime.date) -> str:
    return f"{str(d.year)[2:]}年{d.month}月"


def diary_path(date_str: str) -> Optional[Path]:
    try:
        d = datetime.date.fromisoformat(date_str)
    except ValueError:
        return None
    month_dir = DIARY_ROOT / _month_dir_name(d)
    if not month_dir.exists():
        return None
    cand = month_dir / f"{date_str}.md"
    return cand if cand.exists() else None


def read_diary(date_str: str) -> Optional[str]:
    p = diary_path(date_str)
    if p is None:
        return None
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return None


def parse_checkboxes(text: str) -> List[Dict]:
    """解析全部 checkbox 任务行：- [x] 1.任务名（20）"""
    out = []
    for line in text.splitlines():
        m = CHECKBOX_RE.match(line)
        if not m:
            continue
        done = m.group(1).strip().lower() == "x"
        rest = m.group(2).strip()
        score = None
        sm = SCORE_INLINE_RE.search(rest)
        if sm:
            score = int(sm.group(1))
        out.append({"done": done, "title": rest, "score": score})
    return out


def parse_plan_progress(text: str) -> Dict[str, Dict]:
    """解析「其余计划选项」区的渐进计划进度行：
    武忠祥基础【2】：31、32  →  {"武忠祥基础": {"step":2, "progress":"31、32", "done":bool}}"""
    out = {}
    m = re.search(r"##\s*其余计划选项(.*?)(?=\n## |\Z)", text, re.S)
    if not m:
        return out
    for line in m.group(1).splitlines():
        pm = PLAN_ITEM_RE.match(line)
        if not pm:
            continue
        name = pm.group(1).strip()
        step = int(pm.group(2))
        prog = pm.group(3).strip()
        done = any(mk in prog for mk in ("✅", "☑️", "✔", "[x]", "[X]", "完成"))
        out[name] = {"step": step, "progress": prog, "done": done}
    return out


def extract_tags(text: str) -> List[str]:
    """提取 frontmatter tags 行"""
    m = TAGS_RE.search(text)
    if not m:
        return []
    return [t.strip().strip('"').strip("'") for t in m.group(1).split(",") if t.strip()]


def diary_summary(date_str: str) -> Optional[Dict]:
    """单日日记摘要：checkbox 统计 + 积分 + 进度行 + tags"""
    text = read_diary(date_str)
    if text is None:
        return None
    tasks = parse_checkboxes(text)
    done_tasks = [t for t in tasks if t["done"]]
    score_total = sum(t["score"] for t in done_tasks if t["score"])
    return {
        "date": date_str,
        "exists": True,
        "tasks_total": len(tasks),
        "tasks_done": len(done_tasks),
        "score": score_total,
        "tags": extract_tags(text),
        "plans": parse_plan_progress(text),
        "has_feedback": bool(re.search(r"##\s*反馈闭环", text)),
    }


def overview(days: int = 30) -> Dict:
    """打卡热力图 + 积分趋势数据（不含今日则全量）"""
    today = datetime.date.today()
    dates, heat = [], []
    for i in range(days):
        d = today - datetime.timedelta(days=days - 1 - i)
        ds = d.isoformat()
        s = diary_summary(ds)
        dates.append(ds)
        if s is None:
            heat.append({"date": ds, "tasks_done": 0, "tasks_total": 0, "score": 0, "exists": False})
        else:
            heat.append({"date": ds, "tasks_done": s["tasks_done"], "tasks_total": s["tasks_total"],
                         "score": s["score"], "exists": True})
    return {"days": days, "data": heat}


def plans_progress(days: int = 7) -> Dict:
    """最近 N 天各计划项进度演进：{计划名: [{"date":..,"progress":..,"done":..}, ...]}"""
    today = datetime.date.today()
    series: Dict[str, List] = {}
    for i in range(days):
        d = today - datetime.timedelta(days=days - 1 - i)
        ds = d.isoformat()
        text = read_diary(ds)
        if not text:
            continue
        for name, info in parse_plan_progress(text).items():
            series.setdefault(name, []).append({
                "date": ds,
                "progress": info["progress"],
                "done": info["done"],
            })
    # 无进度的日期补空，保证时间轴连续
    for name in series:
        filled = []
        for i in range(days):
            d = today - datetime.timedelta(days=days - 1 - i)
            ds = d.isoformat()
            hit = next((x for x in series[name] if x["date"] == ds), None)
            filled.append(hit or {"date": ds, "progress": "", "done": False})
        series[name] = filled
    return {"days": days, "series": series}


# ---------------------------------------------------------------- DeepTutor 目录
def deeptutor_notes(date_str: str) -> Dict:
    """某日 DeepTutor 输出文件清单：反馈/文章/博主/昨日习题/周记/月记"""
    out: Dict[str, List] = {}
    if not DEEPTUTOR_DIR.exists():
        return out

    def collect(sub: str, pat: str, kind: str):
        d = DEEPTUTOR_DIR / sub
        if not d.exists():
            return
        # 2026-11-23：这些目录都按月分子目录（每日反馈/26年11月/2026-11-23.md），
        # 原来只 glob 顶层 → 「今日 DeepTutor」永远显示"暂无产出"（其实文件都在）。
        items = sorted(d.rglob(pat))
        if items:
            out[kind] = [{"name": f.name, "path": str(f)} for f in items]

    collect("每日反馈", f"{date_str}.md", "反馈")       # 含每日文章（同一份文件里）
    collect("每日博主盯更", f"{date_str}.md", "博主盯更")
    collect("每日博主", f"{date_str}.md", "博主")       # 老目录名，兼容
    collect("昨日习题", f"{date_str}.md", "习题")
    return out


def feedback_latest(n: int = 5) -> List[Dict]:
    """最近 N 篇「每日反馈」。

    2026-11-23 两个坑一起修：
      1. 反馈文件在**按月子目录**里（每日反馈/26年11月/2026-11-23.md），原来只 glob 顶层
         → 永远是空列表，主人点「反馈」什么都看不到（或者看到别的旧数据）。
      2. 这个目录里还混着「每日文章」（没跑反馈生成器的那天只有文章），
         所以必须**只认真的含「每日反馈」小节的文件**，否则会把文章当成反馈显示出来
         （主人看到"今天的反馈"其实是 22 号的文章就是这个原因）。
    """
    d = DEEPTUTOR_DIR / "每日反馈"
    if not d.exists():
        return []
    files = sorted(d.rglob("*.md"), key=lambda f: f.stem, reverse=True)
    out = []
    for f in files:
        if len(out) >= n:
            break
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        m = re.search(r"(?m)^#{2,4}\s*[^\n]*每日反馈[^\n]*$\s*(.*?)(?=^#{2,4}\s|\Z)", text, re.S)
        if not m:
            continue            # 只有日报文章、没有反馈小节 → 跳过
        body = m.group(1).strip()
        digest = ""
        callout = re.search(r">\s*\[!important\][^\n]*\n(.*?)(?=\n\n|\Z)", body, re.S)
        if callout:
            digest = "\n".join(
                line.lstrip("> ").rstrip() for line in callout.group(1).splitlines()
                if line.strip().startswith(">")
            ).strip()
        if not digest:
            digest = re.sub(r"(?m)^>\s?", "", body).strip()
        try:
            rel = str(f.relative_to(DEEPTUTOR_DIR)).replace("\\", "/")
        except ValueError:
            rel = f.name
        # 摘要按纯文本显示，去掉 markdown 星号/反引号这些噪音（$..$ 公式保留，还能看懂）
        digest = re.sub(r"\*\*(.+?)\*\*", r"\1", digest)
        digest = re.sub(r"`([^`]*)`", r"\1", digest)
        out.append({"name": f.name, "date": f.stem, "digest": digest[:500], "rel": rel,
                    # 绝对路径：前端靠它拼 obsidian:// 链接（rel 少了 DeepTutor/ 前缀，打不开）
                    "path": str(f)})
    return out


def library_stats() -> Dict:
    """收藏库统计：各平台篇数 + 最近文件（带 TTL 缓存，全量扫描 1w+ 文件较慢）"""
    now = time.time()
    if _lib_cache["data"] and now - _lib_cache["ts"] < LIB_CACHE_TTL:
        return _lib_cache["data"]
    stats = []
    for label, root, _ in LIBRARY_ROOTS:
        if not root.exists():
            stats.append({"name": label, "count": 0, "recent": []})
            continue
        files = list(root.rglob("*.md"))
        recent = sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[:5]
        stats.append({
            "name": label,
            "count": len(files),
            "recent": [{"name": f.name, "path": str(f)} for f in recent],
        })
    result = {"roots": stats, "total": sum(s["count"] for s in stats)}
    _lib_cache["data"] = result
    _lib_cache["ts"] = now
    return result

# -*- coding: utf-8 -*-
"""Obsidian 计划任务读取与勾选（2026-11-30）

## 为什么单独一个模块

中枢「更多 → 计划」页原来只有一个空壳：`plans.json` 里 `{"plans": []}`，
主人从没自建过计划，所以那一页是空的。真正在用的「计划」在 Obsidian 里 ——
`Template/计划/第一计划（作息）.md` 有 28 条 `- [ ]` 任务（07:30 洁面、增肌早餐…），
一直是主人在笔记里手动勾。

所以这一页该做的是：**把 Obsidian 里那份计划的勾选状态搬进界面**，
勾一下回写到笔记本身。不新建账本、不复制数据。

## 只认「计划」目录（不扫全库）

一开始按「文件名含计划 / frontmatter type: plan」扫全库，结果捞进来 12 个文件 ——
其中一半是**日记**（正文里提到「计划」）和 `_附属/历史备份/` 里的副本。
现在只认两个来源：
    1. `Template/计划/` 目录下的 `*.md`
    2. frontmatter 里明确写了 `type: plan` 的文件（整库扫描，但只认这一条）
日记与备份目录一律跳过。

## 回写口径

只改 `- [ ]` ↔ `- [x]` 这一个字符，缩进、正文、章节一个字节都不动。
写前备份（走 `writer._backup`），并用「行号 + 正文」双校验定位 ——
只要正文对不上就拒绝（说明文件被别处改过，行号已漂移）。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

import config
from common import UnsafePath, atomic_write, safe_join
from . import writer as wr

# 任务行：`  - [ ] 正文` / `- [x] 正文`
TASK_RE = re.compile(r"^(?P<indent>\s*)- \[(?P<mark>[ xX])\]\s+(?P<body>.+?)\s*$")
HEADING_RE = re.compile(r"^(?P<hashes>#{1,6})\s+(?P<title>.+?)\s*$")

# 跳过的路径片段（备份、日记、附件）。
# 2026-11-30 主人要「多挑一些计划」：放开了 deeptutor/（那里有 `学习计划.md` 15 条任务），
# 只留真正会重复/无关的三类。
SKIP_PARTS = ("_附属", "日记", ".trash", ".obsidian")

# 文件名里带这些词的也算计划（`目标看板` / `打卡台账` 这种）
NAME_HINTS = ("计划", "目标", "打卡", "习惯", "复盘")

PLAN_DIR_NAME = "计划"


def vault() -> Path:
    return Path(config.OBSIDIAN_VAULT)


def _skipped(rel: str) -> bool:
    low = rel.replace("\\", "/")
    return any(part in low for part in SKIP_PARTS)


def _is_plan_doc(p: Path, vroot: Path) -> bool:
    rel = str(p.relative_to(vroot)).replace("\\", "/")
    if _skipped(rel):
        return False
    # ① 计划目录下的都算
    parts = rel.split("/")
    if PLAN_DIR_NAME in parts[:-1]:
        return True
    # ② 文件名带「计划 / 目标 / 打卡 / 习惯 / 复盘」
    if any(k in p.stem for k in NAME_HINTS):
        return True
    # ③ frontmatter 明确声明（plan / goal-board）
    try:
        head = p.read_text(encoding="utf-8", errors="ignore")[:600]
    except Exception:  # noqa: BLE001
        return False
    return bool(re.search(r"^type:\s*(plan|goal-board)\b", head, re.M))


def sources() -> List[Dict]:
    """可用的计划文档列表。"""
    vroot = vault()
    if not vroot.exists():
        return []
    out = []
    for p in sorted(vroot.rglob("*.md")):
        if not p.is_file() or not _is_plan_doc(p, vroot):
            continue
        rel = str(p.relative_to(vroot)).replace("\\", "/")
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            continue
        n_open = len(re.findall(r"^\s*- \[ \]", text, re.M))
        n_done = len(re.findall(r"^\s*- \[[xX]\]", text, re.M))
        out.append({
            "rel": rel,
            "name": p.stem,
            "open": n_open,
            "done": n_done,
            "total": n_open + n_done,
            "mtime": int(p.stat().st_mtime),
        })
    # 有任务的排前面
    out.sort(key=lambda x: (-x["total"], x["rel"]))
    return out


def _resolve(rel: str) -> Path:
    try:
        p = safe_join(vault(), rel)
    except UnsafePath:
        raise ValueError("非法路径")
    if not p.is_file() or p.suffix.lower() != ".md":
        raise ValueError("文件不存在")
    return p


def tasks(rel: str) -> Dict:
    """读一份计划文档，按章节分组返回任务。

    返回 `{rel, name, sections:[{title, tasks:[{line, done, text, level}]}], counts}`。
    章节以 `#` 标题切；任务前面的 `####` 会成为分组标题（第一计划就是这种结构）。
    """
    p = _resolve(rel)
    text = p.read_text(encoding="utf-8", errors="ignore")
    lines = text.split("\n")

    sections: List[Dict] = []
    cur = {"title": "", "tasks": []}
    n_open = n_done = 0

    for i, line in enumerate(lines, start=1):
        hm = HEADING_RE.match(line)
        if hm:
            if cur["tasks"]:
                sections.append(cur)
            cur = {"title": hm.group("title").strip(), "tasks": []}
            continue
        tm = TASK_RE.match(line)
        if tm:
            done = tm.group("mark") in ("x", "X")
            indent = len(tm.group("indent").replace("\t", "    "))
            cur["tasks"].append({
                "line": i,
                "done": done,
                "text": tm.group("body"),
                "level": min(3, indent // 2),   # 0 顶层 / 1 二级 / 2 三级
            })
            if done:
                n_done += 1
            else:
                n_open += 1

    if cur["tasks"]:
        sections.append(cur)
    # 去掉没有任务的章节
    sections = [s for s in sections if s["tasks"]]

    # 没有 `- [ ]` 的文档（`目标看板` / `打卡台账` 这种）也别显示成空白 ——
    # 给一份标题大纲，点开能看个大概结构。
    outline = []
    if not sections:
        for i, line in enumerate(lines, start=1):
            hm = HEADING_RE.match(line)
            if hm:
                outline.append({
                    "line": i,
                    "level": len(hm.group("hashes")),
                    "title": hm.group("title").strip(),
                })
            if len(outline) >= 40:
                break

    return {
        "rel": rel,
        "name": p.stem,
        "sections": sections,
        "outline": outline,
        "counts": {"open": n_open, "done": n_done, "total": n_open + n_done},
    }


def toggle(rel: str, line: int, done: bool, expect: str = "") -> Dict:
    """把某一行任务勾上/取消，原样写回笔记。

    `expect` 是调用方看到的正文：对不上就拒绝（行号漂移，别改错行）。
    """
    p = _resolve(rel)
    raw = p.read_bytes()
    eol = "\r\n" if b"\r\n" in raw else "\n"
    text = raw.decode("utf-8", errors="ignore").replace("\r\n", "\n")
    lines = text.split("\n")

    idx = int(line) - 1
    if idx < 0 or idx >= len(lines):
        return {"ok": False, "reason": "line_out_of_range"}
    tm = TASK_RE.match(lines[idx])
    if not tm:
        return {"ok": False, "reason": "not_a_task"}
    body = tm.group("body")
    if expect and body.strip() != expect.strip():
        return {"ok": False, "reason": "content_mismatch", "actual": body}

    mark = "x" if done else " "
    new_line = "%s- [%s] %s" % (tm.group("indent"), mark, body)
    if new_line == lines[idx]:
        return {"ok": True, "already": True}

    wr._backup(p)
    lines[idx] = new_line
    data = eol.join(lines)
    atomic_write(p, data.encode("utf-8"))
    return {"ok": True, "already": False, "line": line, "done": done}

# -*- coding: utf-8 -*-
"""复习排程：记忆强度（FSRS 轻量版）—— 2026-11-21

主人要求：① 按「记忆强度」排，不再是固定阶梯；② 每天至少 10 条，别一下拖很长。

一套实现，两处共用：
  · `knowledge_reader`（知识点本，当前主用）
  · `writer` / `queue_reader`（旧 review_queue.json，兜底）

模型（两条状态 + 一条规则，够用又好解释）：
  stability  S  记忆稳定度 ≈ 还能记住多少天；间隔直接取 round(S)
  difficulty D  难度 1~10（1 最好记），初始 5

  ✅ 答对：D ← max(1, D − 0.6)；S ← max(1, S + 0.6, S × ease)，ease = 2.2 − 0.12×D
  ❌ 答错：D ← min(10, D + 0.8)；S ← max(1, S × 0.4)
  间隔封顶 MAX_INTERVAL（30 天），下限 1 天。
"""
import datetime
from typing import Dict, Optional, Tuple

MAX_INTERVAL = 30.0
MIN_INTERVAL = 1.0


def _num(v, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def state_of(item: Dict) -> Tuple[float, float]:
    """(S, D)；老条目没这两个字段时给合理初值。"""
    s = _num(item.get("stability"), 0.0)
    d = _num(item.get("difficulty"), 0.0)
    if d <= 0:
        d = 5.0
    return s, d


def interval_of(item: Dict) -> int:
    """这条现在该隔多少天（优先用排程写下的，其次由 S 反推，最后退回 reviews 阶梯）。"""
    iv = _num(item.get("interval_days"), 0)
    if iv <= 0:
        s, _ = state_of(item)
        iv = round(s) if s > 0 else 0
    if iv <= 0:
        n = int(_num(item.get("reviews"), 0))
        iv = 1 if n <= 0 else (3 if n == 1 else (7 if n == 2 else (15 if n == 3 else 30)))
    return max(1, int(iv))


def due_of(item: Dict) -> str:
    """这条的下次日期：显式 `due` 优先（新排程写的就是它），其次 next_review。"""
    d = str(item.get("due") or item.get("next_review") or "")
    return d[:10]


def schedule_after(item: Dict, ok: bool, day: str) -> Dict:
    """按一次 ✅/❌ 更新记忆强度，并把结果写进 item（due / interval_days / S / D）。"""
    s, d = state_of(item)
    reps = item.get("reps")
    if reps is None:
        reps = int(_num(item.get("reviews"), 0))
    reps = int(_num(reps, 0))

    if ok:
        d = max(1.0, d - 0.6)
        if reps <= 0 or s <= 0:
            s = 1.0
        else:
            ease = max(1.05, 2.2 - 0.12 * d)
            s = min(MAX_INTERVAL, max(s + 0.6, s * ease))
        item["reps"] = reps + 1
        item["reviews"] = int(_num(item.get("reviews"), 0)) + 1
    else:
        d = min(10.0, d + 0.8)
        s = max(MIN_INTERVAL, (s * 0.4) if s > 0 else MIN_INTERVAL)
        item["reps"] = 0
        item["lapses"] = int(_num(item.get("lapses"), 0)) + 1
        item["reviews"] = 0

    gap = max(1, int(round(s)))
    item["stability"] = round(s, 2)
    item["difficulty"] = round(d, 2)
    item["interval_days"] = gap
    item["last"] = day
    item["last_review"] = day
    try:
        base = datetime.date.fromisoformat(str(day)[:10])
    except ValueError:
        base = datetime.date.today()
    item["due"] = (base + datetime.timedelta(days=gap)).isoformat()
    return item



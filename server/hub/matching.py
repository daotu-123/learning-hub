# -*- coding: utf-8 -*-
"""题干匹配的唯一口径（2026-11-28 评审 P1-2）。

## 为什么要有这个模块

修之前有三套「取前 16 字」的匹配器，**读和写的算法还不一样**：

| 位置 | 规则 |
|---|---|
| `extra_reader._ky_sig()` | 剥 LaTeX / markdown / 标点 / 科目前缀，取前 16 个中英数字 |
| `retest_reader` | `MATCH_LEN=16`，`q[:16] in target or target[:16] in q`，**保留标点空格** |
| `answer_editor` | `tex2plain(_ky_plain(concept))[:16]`，**保留标点与空格** |

后果有两个：
1. **读得到、改不到** —— 中枢显示的是 `_ky_sig` 清洗过的串，落盘时拿另一种签名
   回去匹配，永远 `not_found`（这个坑在 2026-11-27 已经踩过一次）；
2. **改错行** —— 16 字相同即命中，多条同前缀题目时静默选中第一条。

## 这里的约定

- `match_key(text)`：**唯一**的签名算法，沿用 `_ky_sig` 的清洗规则（读侧行为不变）。
- `find_one(text, candidates, key_fn)`：返回 `(命中项, 候选键列表)`。
  命中 0 条 → `(None, [])`；命中 1 条 → `(item, [key])`；
  **命中 ≥2 条 → `(None, keys)`** —— 调用方必须报 409，不许猜。
"""
from __future__ import annotations

import re
from typing import Callable, Iterable, List, Optional, Tuple

SIG_LEN = 16

# 与 extra_reader 保持一致的清洗：去掉 markdown 强调、标签、标点，只留中英数字
_STRIP_MD = re.compile(r"\*\*|__|`|【|】|\[|\]")
_NON_WORD = re.compile(r"[^\u4e00-\u9fa5A-Za-z0-9]")


def match_key(text: str, *, plain=None) -> str:
    """题干签名：可读、定长、与读写两侧同一口径。

    `plain` 是「降级函数」（如 `extra_reader.tex2plain`）。传进来是为了**避免
    循环 import**：`extra_reader` 已经 import 了本模块，反过来不行。
    """
    s = str(text or "")
    if plain is not None:
        try:
            s = plain(s)
        except Exception:  # noqa: BLE001
            pass
    s = _STRIP_MD.sub("", s)
    s = _NON_WORD.sub("", s)
    return s[:SIG_LEN]


def find_one(
    text: str,
    candidates: Iterable,
    key_fn: Optional[Callable] = None,
    *,
    plain=None,
) -> Tuple[Optional[object], List[str]]:
    """在 candidates 里找唯一匹配。

    返回 `(item, keys)`：
      · 唯一命中 → `(item, [key])`
      · 没命中   → `(None, [])`
      · 多条命中 → `(None, [key1, key2, ...])`  ← 调用方要报 409，别挑第一条
    """
    kf = key_fn or (lambda c: c)
    sig = match_key(text, plain=plain)
    if not sig:
        return None, []
    hits = []
    keys = []
    for c in candidates:
        k = match_key(kf(c), plain=plain)
        if not k:
            continue
        # 互相包含：单子里是整句、账本里是短题时也能对上
        if k == sig or k in sig or sig in k:
            hits.append(c)
            keys.append(k)
    if len(hits) == 1:
        return hits[0], keys
    if len(hits) > 1:
        return None, keys
    return None, []

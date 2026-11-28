# -*- coding: utf-8 -*-
"""答案的修正与补充（2026-11-27）

主人原话：「对每道题的答案要能进行修正或补充」。

三条数据源，三种写法，别混：

| 来源 | 真源 | 这条记录的「答案」长在哪 |
|---|---|---|
| 知识点挖空 | `求职/面经/知识点本.json` 的 `items[].text` | `题干：答案`（多空位用 `\\|` 分段） |
| 错题复测 | `mistake_concepts.json` 的 `concept` | 整条就是「答案要点」 |
| 考研错题 | `考研/错题本.md` 每行 | 第 5 段 `｜ 答案：…`（没有就追加） |

统一入口 `set_answer(kind, concept, ...)`：
- `answer` 只改答案那一段（题干保留）
- `full_text` 整条替换（多段题、或者答案里本身带冒号时用）

每次写盘前都 `writer._backup()` 留一份，改坏了能在 `data/backups/<时间戳>/` 找回。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Optional

import config
from . import writer as wr
from common import atomic_write


def KAOYAN_BOOK() -> Path:
    """考研错题本（每次现算，测试里好 monkeypatch）。"""
    return Path(config.OBSIDIAN_VAULT) / "考研" / "错题本.md"


# ---------------------------------------------------------------- 知识点本
def _kb_load():
    from . import knowledge_reader as kr
    return kr, kr._load()


def _find_kb_item(book: Dict, concept: str):
    """按「剥掉挖空符/序号后的问题」在知识点本里找条目。"""
    from . import knowledge_reader as kr
    target = kr._key(concept)
    if not target:
        return None
    for it in book.get("items") or []:
        if kr._key(it.get("text", "")) == target:
            return it
    # 退一步：前缀包含（前端标题偶尔被截断）
    for it in book.get("items") or []:
        k = kr._key(it.get("text", ""))
        if k and target and (k in target or target in k):
            return it
    return None


def _rebuild_text(old_text: str, answer: str) -> str:
    """把 `题干：旧答案` 换成 `题干：新答案`。

    只动**第一个冒号之后**的部分 —— 题干里的 `|` 分段标记原样保留在答案里，
    主人怎么写的就怎么存（挖空渲染那边认 `|`）。
    """
    s = str(old_text or "")
    m = re.search(r"[：:]", s)
    if not m:
        # 原本没有冒号（纯题干）→ 直接以新答案结尾，补一个全角冒号
        return "%s：%s" % (s.strip(), answer.strip())
    head = s[: m.start()]
    return "%s：%s" % (head.rstrip(), answer.strip())


def set_kb_answer(concept: str, answer: Optional[str] = None,
                  full_text: Optional[str] = None) -> Dict:
    kr, book = _kb_load()
    if not book:
        return {"ok": False, "reason": "no_book"}
    it = _find_kb_item(book, concept)
    if it is None:
        return {"ok": False, "reason": "not_found"}
    old = str(it.get("text", ""))
    if full_text is not None and full_text.strip():
        new = full_text.strip()
    elif answer is not None:
        new = _rebuild_text(old, answer)
    else:
        return {"ok": False, "reason": "empty"}
    if new == old:
        return {"ok": True, "already": True, "text": old}

    wr._backup(kr.BOOK_JSON)
    it["text"] = new
    import datetime as _dt
    book["updated_at"] = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    kr._save(book)
    return {"ok": True, "already": False, "text": new, "old": old}


# ---------------------------------------------------------------- 错题复测
def set_retest_answer(concept: str, answer: Optional[str] = None,
                      full_text: Optional[str] = None) -> Dict:
    """错题池里那条的 `concept` 就是答案要点，整条替换。"""
    from . import retest_reader as rr
    pool = rr.load_pool()
    target = (concept or "").strip()
    if not target:
        return {"ok": False, "reason": "empty"}
    hit = None
    for it in pool.get("items", []):
        q = str(it.get("question") or "")
        if target == q or (len(target) >= 8 and (target[:16] in q or q[:16] in target)):
            hit = it
            break
    if hit is None:
        return {"ok": False, "reason": "not_found"}
    new = (full_text or answer or "").strip()
    if not new:
        return {"ok": False, "reason": "empty"}
    if new == str(hit.get("concept", "")):
        return {"ok": True, "already": True}
    rr._backup_pool()
    hit["concept"] = new
    rr._save_pool(pool)
    return {"ok": True, "already": False, "text": new}


# ---------------------------------------------------------------- 考研错题
_KY_ROW = re.compile(
    r"^(?P<indent>\s*-\s*)(?P<body>.+)$")


def _ky_plain(s: str) -> str:
    return re.sub(r"\*\*|__|`", "", str(s or "")).strip()


def set_kaoyan_answer(concept: str, answer: Optional[str] = None,
                      full_text: Optional[str] = None) -> Dict:
    """给 `考研/错题本.md` 里对应那行补/改第 5 段 `｜ 答案：…`。

    三态返回（评审 P1-2：多条命中不许猜）：
        {"ok": True,  "text": ...}                        写入成功
        {"ok": True,  "already": True}                    内容没变
        {"ok": False, "reason": "not_found"}              一条都没命中
        {"ok": False, "reason": "ambiguous", "candidates": [...]}
                                                          命中多条，调用方报 409
    """
    p = KAOYAN_BOOK()
    if not p.exists():
        return {"ok": False, "reason": "no_book"}
    # 两边都过同一套 match_key（内部再 tex2plain）：
    # 中枢拿到的题面已降级（\to → →、\frac{1}{2} → (1)/(2)），错题本里是原始 LaTeX，
    # 直接比永远 not_found；而读写用不同算法则会出现「读得到、改不到」（11-27 踩过）。
    from . import extra_reader as er
    from . import matching

    sig = matching.match_key(_ky_plain(concept), plain=er.tex2plain)
    if not sig:
        return {"ok": False, "reason": "empty"}

    raw = p.read_bytes()
    eol = "\r\n" if b"\r\n" in raw else "\n"
    lines = raw.decode("utf-8").replace("\r\n", "\n").split("\n")
    new_ans = (full_text or answer or "").strip()
    if not new_ans:
        return {"ok": False, "reason": "empty"}

    # ---- 第一遍：只收集命中，绝不先动文件 ----
    hits = []
    for i, line in enumerate(lines):
        s = line.strip()
        if not s.startswith("- ") or "~~" in s:
            continue
        # 只拿「考点」那一段算签名：整行开头是日期 + 科目，前 16 字全被它们占掉，
        # 拿整行去匹配永远对不上（2026-11-28 第一版就是这么全报 not_found 的）。
        segs = re.split(r"\s*[｜|]\s*", s[2:])
        topic = segs[2] if len(segs) >= 3 else s
        row_sig = matching.match_key(_ky_plain(topic), plain=er.tex2plain)
        if not row_sig:
            continue
        if row_sig == sig or row_sig in sig or sig in row_sig:
            hits.append((i, s))

    if not hits:
        return {"ok": False, "reason": "not_found"}
    if len(hits) > 1:
        # 多条同前缀：静默挑第一条就是「改错行」。把候选原样回给调用方，让它报 409。
        return {"ok": False, "reason": "ambiguous",
                "candidates": [(re.split(r"\s*[｜|]\s*", s[2:]) + ["", "", ""])[2][:72] for _i, s in hits]}

    # ---- 第二遍：唯一命中才写 ----
    i, s = hits[0]
    parts = re.split(r"\s*[｜|]\s*", s[2:])
    while len(parts) < 4:
        parts.append("")
    parts = parts[:4] + ["答案：%s" % new_ans]
    new_line = "- " + " ｜ ".join(x for x in parts if x != "")
    if new_line.strip() == s:
        return {"ok": True, "already": True}
    wr._backup(p)
    lines[i] = new_line
    data = "\n".join(lines)
    if eol == "\r\n":
        data = data.replace("\n", "\r\n")
    atomic_write(p, data.encode("utf-8"))
    return {"ok": True, "already": False, "text": new_line}


# ---------------------------------------------------------------- 统一入口
def set_answer(kind: str, concept: str, answer: Optional[str] = None,
               full_text: Optional[str] = None) -> Dict:
    k = (kind or "").strip().lower()
    if k == "kb":
        return set_kb_answer(concept, answer, full_text)
    if k == "retest":
        return set_retest_answer(concept, answer, full_text)
    if k == "kaoyan":
        return set_kaoyan_answer(concept, answer, full_text)
    return {"ok": False, "reason": "unknown_kind", "kind": k}

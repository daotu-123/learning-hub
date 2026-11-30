# -*- coding: utf-8 -*-
"""错题复测（retest）读取与结算 —— 2026-11-25

背景
----
主人在 2026-11-25 提的要求：「当日的复习文档的错题复测也排到复习哪里，一样要同步进度」。

- 「当日复习文档」= `{vault}/总结&复习/{YY}年{M}月/{date}.md` 里
  `### 📌 错题复测（答案写在 `：` 后面）` 这一节；
- 这一节由 hermes 的 `homework_sync.py` 每天 12:15 写次日、`daily_quiz_review.py`
  维护错题池；条目形如：

      - [ ] **【错题复测】题干**（连续答对 0/3 · 完成得 5 分）：答案

 - 状态机在 config.RETEST_POOL_JSON（hermes 的 mistake_concepts.json）
  （`daily_quiz_review.py` 的 POOL_JSON），规则逐条对齐：
    skipped → next_due += 1 天（不惩罚）
    correct → streak += 1；streak >= 3 → status=mastered + graduated；否则 next_due += 7 天
    wrong   → streak = 0；times_wrong += 1；next_due += 3 天
  幂等键：`last_retest_day == 当天` 就跳过，不重复计。

这里只做两件事：
1. 把当天文档里的复测条目映射成与 `knowledge_reader._item()` 同构的字典，
   让 `/api/hub/review` 能直接把它们拼进到期清单（`kind="retest"` 作区分）；
2. 在中枢点 ✓ 之后推进错题池，并把文档那一行就地改掉
   （`[ ]`→`[x]`、`连续答对 a/3`→`a+1/3`），做到「点一下，两边都变」。

不写日记。2026-11-23 停用就是因为往日记里灌复习副本，
这里一律不碰 `日记/`。
"""
from __future__ import annotations
from common import atomic_write

import datetime
import json
import os
import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional

import config

# ---------------------------------------------------------------- 可注入路径
# 测试里 monkeypatch 这三个，别让它碰到真数据。
POOL_JSON = Path(os.environ.get("LH_RETEST_POOL") or str(config.RETEST_POOL_JSON))
POOL_DOC = Path(os.environ.get("LH_RETEST_POOL_DOC") or str(config.RETEST_POOL_DOC))
SHEET_ROOT = Path(os.environ.get(
    "LH_RETEST_SHEET_ROOT", str(config.OBSIDIAN_VAULT / "总结&复习")))

DAILY_LIMIT = 5          # 一天最多 5 条复测（与 daily_quiz_review 一致）
GRADUATE_STREAK = 3      # 连对 3 次毕业
WEEKLY, DENSE, SKIP = 7, 3, 1

HEAD_KW = "错题复测"
RETEST_TAG = "【错题复测】"

# - [ ] **【错题复测】题干**（连续答对 0/3 · 完成得 5 分）：答案
LINE_RE = re.compile(
    r"^(?P<indent>\s*)-[ \t]\[(?P<mark>[ xX])\][ \t]+"
    r"\*\*(?P<body>.*?)\*\*(?P<tail>.*)$")
STREAK_RE = re.compile(r"连续答对\s*(\d+)\s*/\s*(\d+)")
HEAD_RE = re.compile(r"(?m)^###\s+.*" + HEAD_KW + r".*$")
NEXT_HEAD_RE = re.compile(r"(?m)^(##|###)\s+")
MATCH_LEN = 16           # 题干前缀匹配长度（沿用 exam_selfgrade 的口径）


def _today() -> str:
    return datetime.date.today().isoformat()


def _d(day: str) -> datetime.date:
    return datetime.date.fromisoformat(day)


def _after(day: str, n: int) -> str:
    return (_d(day) + datetime.timedelta(days=n)).isoformat()


LOOKBACK_DAYS = 7        # 当天没有复测段时，往前找几天（隔夜没做完的别丢）


# ---------------------------------------------------------------- 文档定位
def sheet_path(day: str) -> Path:
    """`{vault}/总结&复习/26年11月/2026-11-24.md`"""
    d = _d(day)
    return SHEET_ROOT / ("%s年%d月" % (str(d.year)[2:], d.month)) / ("%s.md" % day)


def _rows_with_day(day: Optional[str] = None):
    """(文档日期, 条目)。day 显式给了就只读那天；否则今天起往前找最近一份有复测段的。

    为什么能往前找：错题复测是「今天该复的」，隔夜没做完不能凭空消失；
    而且 homework_sync 只在 12:15 写次日单，凌晨这会儿当天的单子往往还没生成。
    """
    if day:
        return day, read_sheet(day)
    for i in range(LOOKBACK_DAYS):
        d = (_d(_today()) - datetime.timedelta(days=i)).isoformat()
        rows = read_sheet(d)
        if rows:
            return d, rows
    return _today(), []


def _locate(concept: str, day: Optional[str] = None):
    """在（day 或最近 LOOKBACK_DAYS 天）里找这条复测 → (文档日期, 条目)。"""
    target = (concept or "").strip()
    if not target:
        return None, None
    if day:
        days = [day]
    else:
        days = [(_d(_today()) - datetime.timedelta(days=i)).isoformat()
                for i in range(LOOKBACK_DAYS)]
    for d in days:
        for r in read_sheet(d):
            q = r["question"]
            if q == target or (q[:MATCH_LEN] in target or target[:MATCH_LEN] in q):
                return d, r
    return None, None


def available(day: Optional[str] = None) -> bool:
    """有没有可用的复测条目（当天没有就往前看几天）。"""
    try:
        return bool(_rows_with_day(day)[1])
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- 解析
def _section_text(text: str) -> str:
    """取「错题复测」这一节正文（到下一个 ## / ### 为止）。"""
    m = HEAD_RE.search(text)
    if not m:
        return ""
    start = m.end()
    nxt = NEXT_HEAD_RE.search(text, start)
    return text[start: nxt.start() if nxt else len(text)]


def parse_retests(text: str) -> List[Dict]:
    """解析文档正文 → 复测条目列表（保序，最多 DAILY_LIMIT 条）。"""
    out: List[Dict] = []
    for raw in _section_text(text).splitlines():
        m = LINE_RE.match(raw)
        if not m:
            continue
        body = m.group("body").strip()
        if RETEST_TAG not in body:
            continue
        question = body.replace(RETEST_TAG, "").strip().strip("*").strip()
        tail = m.group("tail") or ""
        sm = STREAK_RE.search(tail)
        streak = int(sm.group(1)) if sm else 0
        target = int(sm.group(2)) if sm else GRADUATE_STREAK
        # 冒号后是否有实质作答（排除「连续答对 x/3 · 完成得 N 分」这类说明）
        answer = ""
        am = re.search(r"[：:]\s*(.+)$", tail)
        if am:
            cand = am.group(1).strip()
            if cand and "完成得" not in cand and "连续答对" not in cand:
                answer = cand
        out.append({
            "question": question,
            "streak": streak,
            "target": target,
            "checked": m.group("mark").lower() == "x",
            "answer": answer,
            "line": raw,
        })
        if len(out) >= DAILY_LIMIT:
            break
    return out


def read_sheet(day: Optional[str] = None) -> List[Dict]:
    day = day or _today()
    p = sheet_path(day)
    if not p.exists():
        return []
    try:
        return parse_retests(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []


# ---------------------------------------------------------------- 错题池
def load_pool() -> Dict:
    if not POOL_JSON.exists():
        return {"items": []}
    try:
        return json.loads(POOL_JSON.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"items": []}


def _backup_pool() -> None:
    """写前留一份（沿用 hub 的 backups 目录口径）。"""
    if not POOL_JSON.exists():
        return
    try:
        bdir = Path(config.DATA_DIR) / "backups" / (
            "retest-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
        bdir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(POOL_JSON, bdir / POOL_JSON.name)
    except Exception:  # noqa: BLE001
        pass


def _save_pool(pool: Dict) -> None:
    tmp = POOL_JSON.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(pool, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(POOL_JSON)


def _match(question: str, pool: Dict) -> Optional[Dict]:
    """按题干前缀在在册条目里找对应项（与 exam_selfgrade 同一口径）。"""
    q = (question or "").strip()
    if not q:
        return None
    for it in pool.get("items", []):
        if it.get("status") != "active":
            continue
        pq = (it.get("question") or "").strip()
        if pq and (pq[:MATCH_LEN] in q or q[:MATCH_LEN] in pq):
            return it
    return None


# ---------------------------------------------------------------- 对外：清单
def items(day: Optional[str] = None) -> List[Dict]:
    """复测条目 → 与 knowledge_reader._item() 同构的字典（kind=retest）。

    `retest.settled` 才是「进度已经结算过」的判据（看错题池的 last_retest_day）；
    文档里那个 `[x]` 只说明主人手上勾过，不代表账本动过 —— 11-24 那 5 条就是
    全勾了但 streak 还全是 0，正是「勾了没同步」的样子。
    """
    sheet_day, rows = _rows_with_day(day)
    pool = load_pool()
    out: List[Dict] = []
    for r in rows:
        it = _match(r["question"], pool)
        last = str((it or {}).get("last_retest_day") or "")[:10]
        settled = bool(last) and last >= sheet_day
        next_due = (it or {}).get("next_due") or sheet_day
        try:
            gap = max(1, (_d(next_due) - _d(_today())).days)
        except Exception:  # noqa: BLE001
            gap = 1
        streak = int((it or {}).get("streak", r["streak"]) or 0)
        out.append({
            "concept": r["question"],
            "answer": r["answer"],
            "raw": r["question"],
            "source_ref": "错题复测·" + sheet_day[5:],
            "interval_days": gap,
            "next_review": next_due,
            "reviews": streak,
            "status": "open",
            "added": (it or {}).get("added", ""),
            "stability": None,
            "difficulty": None,
            "early": False,
            "kind": "retest",
            "retest": {
                "streak": streak,
                "target": r["target"] or GRADUATE_STREAK,
                "checked": r["checked"],
                "settled": settled,
                "in_pool": it is not None,
                "sheet_day": sheet_day,
            },
        })
    return out


def summary(day: Optional[str] = None) -> Dict:
    rows = items(day)
    pending = [r for r in rows if not r["retest"]["settled"]]
    return {"day": rows[0]["retest"]["sheet_day"] if rows else (day or _today()),
            "total": len(rows), "done": len(rows) - len(pending),
            "pending": len(pending), "available": bool(rows)}


def matches(concept: str, day: Optional[str] = None) -> bool:
    """这个 concept 是不是某份复习文档里的错题复测条目。"""
    d, _r = _locate(concept, day)
    return d is not None


# ---------------------------------------------------------------- 其它复习节（只读摘要）
# 复习单里还有两节不是中枢管的：`## 📘 考研 · 错题复测` 与 `## 🔤 英语 · 今日单词`
# （由 hermes 的 review_sheet_extend 08:50 写进 `<!-- ext:start -->`）。
# 它们的结算链路在考研错题本 / 单词 FSRS 那边，中枢硬接管只会造出第三套真相；
# 所以这里只报数字 + 位置，让人知道「今天还有这些事」，别以为看完了中枢就等于复习完。
EXT_START, EXT_END = "<!-- ext:start -->", "<!-- ext:end -->"


def ext_summary(day: Optional[str] = None) -> Dict:
    """当天复习单 ext 段里的考研/英语条数与完成数（只读）。"""
    sheet_day, _rows = _rows_with_day(day)
    p = sheet_path(sheet_day)
    empty = {"day": sheet_day, "kaoyan": 0, "kaoyan_done": 0,
             "words": 0, "words_done": 0, "available": False}
    if not p.exists():
        return empty
    try:
        text = p.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        return empty
    i, j = text.find(EXT_START), text.find(EXT_END)
    if i < 0 or j < i:
        return empty
    ext = text[i:j]
    out = dict(empty)
    out["available"] = True
    section = None
    for line in ext.splitlines():
        s = line.strip()
        if s.startswith("##"):
            section = "kaoyan" if "考研" in s else ("words" if "英语" in s else None)
            continue
        if section and s.startswith("- ["):
            out[section] += 1
            if s[3:4].lower() == "x":
                out[section + "_done"] += 1
    return out


# ---------------------------------------------------------------- 对外：结算
def advance(concept: str, day: Optional[str] = None, correct: bool = True) -> Dict:
    """中枢点 ✓ 之后结算一条复测。

    - 结算日 = `day`（缺省今天）：错题池的 streak / next_due / last_retest_day 都按它算；
    - 回写目标 = 这条条目实际所在的那份文档（隔夜补做也能改对那一行）；
 - 状态机在 config.RETEST_POOL_JSON（hermes 的 mistake_concepts.json）

    返回 {"ok", "already", "source", "concept", "item", "sheet", "graduated"}
    """
    settle_day = day or _today()
    sheet_day, row = _locate(concept, day)
    if sheet_day is None or row is None:
        return {"ok": False, "reason": "not_in_sheet", "source": "retest"}

    pool = load_pool()
    it = _match(row["question"], pool)
    if it is None:
        return {"ok": False, "reason": "not_in_pool", "source": "retest",
                "concept": row["question"]}

    if str(it.get("last_retest_day") or "")[:10] >= sheet_day:
        return {"ok": True, "already": True, "source": "retest",
                "concept": row["question"], "item": _item_of(it, settle_day, sheet_day)}

    _backup_pool()
    it["last_retest_day"] = settle_day
    hist = it.setdefault("history", [])
    if correct:
        it["streak"] = int(it.get("streak", 0) or 0) + 1
        hist.append("%s 中枢复测答对（%d/%d）" % (settle_day, it["streak"], GRADUATE_STREAK))
        if it["streak"] >= GRADUATE_STREAK:
            it["status"] = "mastered"
            it["graduated"] = settle_day
        it["next_due"] = _after(settle_day, WEEKLY)
    else:
        it["streak"] = 0
        it["times_wrong"] = int(it.get("times_wrong", 0) or 0) + 1
        hist.append("%s 中枢复测失败：标记为没记住" % settle_day)
        it["next_due"] = _after(settle_day, DENSE)

    _save_pool(pool)
    try:
        _render_pool_doc(pool)
    except Exception:  # noqa: BLE001
        pass
    sheet = _write_sheet(sheet_day, row["question"], streak=int(it["streak"]),
                         graduated=it.get("status") == "mastered")
    return {"ok": True, "already": False, "source": "retest",
            "concept": row["question"], "item": _item_of(it, settle_day, sheet_day),
            "sheet": sheet, "graduated": it.get("status") == "mastered"}


def _item_of(it: Dict, day: str, sheet_day: Optional[str] = None) -> Dict:
    """统一 item。`day` 用于算间隔（结算日），`sheet_day` 用于标来源（条目实际所在那份单子）。"""
    next_due = str(it.get("next_due") or day)[:10]
    try:
        gap = max(1, (_d(next_due) - _d(day)).days)
    except Exception:  # noqa: BLE001
        gap = 1
    return {
        "concept": it.get("question", ""),
        "source_ref": "错题复测·" + (sheet_day or day)[5:],
        "interval_days": gap,
        "next_review": next_due,
        "reviews": int(it.get("streak", 0) or 0),
        "status": it.get("status", "active"),
        "added": it.get("added", ""),
        "stability": None,
        "difficulty": None,
        "kind": "retest",
        "retest": {"streak": int(it.get("streak", 0) or 0),
                   "target": GRADUATE_STREAK, "checked": True, "settled": True,
                   "in_pool": True, "sheet_day": day},
    }


def _write_sheet(day: str, question: str, streak: int, graduated: bool) -> Dict:
    """把那一条就地改掉：`[ ]`→`[x]`，`连续答对 a/3`→`a+1/3`。"""
    p = sheet_path(day)
    if not p.exists():
        return {"updated": 0, "path": str(p)}
    raw = p.read_bytes()
    eol = "\r\n" if b"\r\n" in raw else "\n"
    text = raw.decode("utf-8").replace("\r\n", "\n")
    lines = text.split("\n")
    updated = 0
    for i, line in enumerate(lines):
        m = LINE_RE.match(line)
        if not m:
            continue
        body = m.group("body").strip()
        if RETEST_TAG not in body:
            continue
        q = body.replace(RETEST_TAG, "").strip().strip("*").strip()
        if not (q == question or q[:MATCH_LEN] in question or question[:MATCH_LEN] in q):
            continue
        tail = m.group("tail") or ""
        if STREAK_RE.search(tail):
            tail2 = STREAK_RE.sub("连续答对 %d/%d" % (streak, GRADUATE_STREAK), tail, count=1)
        else:
            tail2 = tail
        new = "%s- [x] **%s**%s" % (m.group("indent"), m.group("body"), tail2)
        if graduated and "已毕业" not in new:
            new = new.rstrip() + " · 已毕业"
        if new != line:
            lines[i] = new
            updated += 1
        break
    if updated:
        data = "\n".join(lines)
        if eol == "\r\n":
            data = data.replace("\n", "\r\n")
        atomic_write(p, data.encode("utf-8"))
    return {"updated": updated, "path": str(p)}


def _render_pool_doc(pool: Dict) -> None:
    """人读表（求职/错题知识点.md）跟着重渲染，和 hermes 的 apply 行为一致。"""
    if not POOL_DOC.parent.exists():
        return
    act = [it for it in pool.get("items", []) if it.get("status") == "active"]
    done = [it for it in pool.get("items", []) if it.get("status") != "active"]
    L = ["# 错题知识点（每日题组·自动批改）", "",
         "> 由 `每日题组·答案批改` cron 维护（引擎：hermes 的 daily_quiz_review.py）。",
         "> 规则：**未作答 / 答得不标准**的题 → 知识点入池 → 次日出现在**次日日记的「疑问及待办」**（当天要做的那张单子）→ 之后**每 7 天**复测一次；",
         "> **连续答对 %d 次**毕业；复测失败 → 3 天后加密再来。复测题写成 `- [ ] **【错题复测】…**`，答在该行后面（或标 ✅/❌）即可。" % GRADUATE_STREAK,
         "", "## 在册（未毕业 %d）" % len(act), ""]
    if act:
        L += ["| # | 知识点（答案要点） | 复测问题 | 来源 | 错次 | 连续答对 | 下次出现 |",
              "|---|---|---|---|---|---|---|"]
        for k, it in enumerate(sorted(act, key=lambda x: str(x.get("next_due", ""))), 1):
            L.append("| %d | %s | %s | %s | %d | %d/%d | %s |" % (
                k, it.get("concept", ""), it.get("question", ""), it.get("source", ""),
                int(it.get("times_wrong", 0) or 0), int(it.get("streak", 0) or 0),
                GRADUATE_STREAK, it.get("next_due", "")))
    else:
        L.append("（暂无在册错题）")
    if done:
        L += ["", "## 已毕业（连续答对 %d 次）" % GRADUATE_STREAK, ""]
        for it in sorted(done, key=lambda x: str(x.get("graduated", ""))):
            L.append("- ~~%s~~（%s 毕业 · 共错 %d 次）" % (
                it.get("concept", ""), it.get("graduated", ""),
                int(it.get("times_wrong", 0) or 0)))
    L.append("")
    atomic_write(POOL_DOC, "\n".join(L))

# -*- coding: utf-8 -*-
"""ext 段（考研错题 / 英语单词）读取与打勾 —— 2026-11-25

复习单里除「错题复测」「知识点挖空」外还有两节，由 hermes 的
`review_sheet_extend.py`（每天 08:50）写进 `<!-- ext:start -->`：

    ## 📘 考研 · 错题复测
    - [ ] **【考研·机械】初估轴径按扭转强度…** ｜ 选错（完成得 5 分）：
    ## 🔤 英语 · 今日单词（15）
    - [ ] **wimp**（完成得 5 分）：

**分工**（别搞混，这是这一块唯一的确定性来源）：

| 谁 | 干什么 |
|---|---|
| 中枢（本模块） | 把这些条目读出来给人看；点 ✓ 只做一件事 —— 把单子里那行 `[ ]` 改成 `[x]` |
| hermes（`learning_sync.settle_ext`，每 30 分钟） | 读单子里的 `[x]`，推进真账本：考研连对 3 次 → 错题本划删除线；单词 → `word_errors.apply_review(kind="ok")` |

为什么不让中枢直接写账本：那两本账（`考研/错题本.md`、`logs/word_errors.json`）
的规则全在 hermes 的 3.11 环境里，中枢是 3.13 打包进程，硬接就是第二套实现。
中枢只写「人看得见的那一行」，账本留给唯一的实现。

幂等：写 `[x]` 天然幂等（已经是 `[x]` 就不动）；账本侧的幂等由 `settle_ext` 自己保证。
"""
from __future__ import annotations

import datetime
import re
from pathlib import Path
from typing import Dict, List, Optional

import config

from . import matching
from . import retest_reader as rr

EXT_START, EXT_END = "<!-- ext:start -->", "<!-- ext:end -->"
# 题面里可能还有内部加粗（`**【考研·机械】**初估轴径…**`），所以 body 用贪婪匹配到
# 行内**最后**一个 `**`，tail 里不允许再出现 `*` —— 非贪婪会在第一个 `**` 就断开，
# 把后半截公式全丢掉。
EXT_LINE = re.compile(
    r"^(?P<pre>\s*-\s*\[)(?P<mark>[ xX])(?P<post>\]\s*\*\*(?P<body>.+)\*\*(?P<tail>[^*]*))$")
KY_TAG = re.compile(r"^【考研[^】]*】\s*")


def _today() -> str:
    return datetime.date.today().isoformat()


def _clean(s: str) -> str:
    return re.sub(r"\*\*|__|`", "", str(s or "")).strip()


# ---------------------------------------------------------------- LaTeX → 可读文本
# 考研题面里全是 `$d\ge A_0\sqrt[3]{P/n}$` 这种行内 LaTeX。中枢没有 KaTeX，
# 原样显示就是一屏反斜杠。这里只做「看得懂」级别的降级，不动文件内容
# （`raw` 里保留原文，要精确复制的人从那里取）。
_GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε",
    "varepsilon": "ε", "theta": "θ", "lambda": "λ", "mu": "μ", "pi": "π",
    "rho": "ρ", "sigma": "σ", "tau": "τ", "omega": "ω", "phi": "φ", "eta": "η",
}
_SYMBOLS = [
    # 先剥 \left / \right —— 否则 `\left` 会被下面的 `\le` 吃成 `≤ft`（初版就翻过这个车）
    ("\\left", ""), ("\\right", ""),
    ("\\geq", "≥"), ("\\ge", "≥"), ("\\leq", "≤"), ("\\le", "≤"), ("\\neq", "≠"),
    ("\\ne", "≠"), ("\\times", "×"), ("\\cdot", "·"), ("\\to", "→"), ("\\infty", "∞"),
    ("\\pm", "±"), ("\\approx", "≈"), ("\\dfrac", ""), ("\\frac", ""),
    ("\\,", " "), ("\\;", " "), ("\\!", ""),
]


def tex2plain(s: str) -> str:
    """把行内 LaTeX 降级成看得懂的样子（纯显示用）。"""
    t = str(s or "")
    if "\\" not in t and "$" not in t:
        return t
    # \sqrt[n]{x} → ∛(x) / ∜(x) / √(x)
    t = re.sub(r"\\sqrt\[3\]\{([^{}]*)\}", r"∛(\1)", t)
    t = re.sub(r"\\sqrt\[4\]\{([^{}]*)\}", r"∜(\1)", t)
    t = re.sub(r"\\sqrt\[n\]\{([^{}]*)\}", r"ⁿ√(\1)", t)
    # \frac{a}{b} → (a)/(b)（跑三轮，够处理一层嵌套）
    for _ in range(3):
        t = re.sub(r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)", t)
    for k, v in _GREEK.items():
        t = t.replace("\\" + k, v)
    for a, b in _SYMBOLS:            # 顺序要紧：\geq 必须在 \ge 之前
        t = t.replace(a, b)
    t = re.sub(r"\\operatorname\{([^{}]*)\}", r"\1", t)
    t = t.replace("\\sqrt", "√")
    # 剩下的 `√{…}`（嵌套花括号导致上面匹配不到的）也换成人读的括号
    for _ in range(3):
        t = re.sub(r"√\{([^{}]*)\}", r"√(\1)", t)
    # 上标：`^{ε}` → `^ε`
    t = re.sub(r"\^\{([^{}]*)\}", r"^\1", t)
    t = t.replace("$", "")
    return re.sub(r"\s+", " ", t).strip()


def parse_ext(text: str) -> List[Dict]:
    """解析 ext 段 → [{section, body, done, key}]（保序）。"""
    i, j = text.find(EXT_START), text.find(EXT_END)
    if i < 0 or j < i:
        return []
    out: List[Dict] = []
    section = None
    for line in text[i:j].splitlines():
        s = line.strip()
        if s.startswith("##"):
            section = "kaoyan" if "考研" in s else ("words" if "英语" in s else None)
            continue
        if not section:
            continue
        m = EXT_LINE.match(line)
        if not m:
            continue
        body = _clean(m.group("body"))
        key = KY_TAG.sub("", body).strip() if section == "kaoyan" else body.strip("*").strip()
        out.append({
            "section": section,
            "body": body,
            "key": key,
            "done": m.group("mark").lower() == "x",
            "line": line,
        })
    return out


def _read(day: Optional[str]) -> tuple:
    sheet_day, _rows = rr._rows_with_day(day)
    p = rr.sheet_path(sheet_day)
    if not p.exists():
        return sheet_day, ""
    try:
        return sheet_day, p.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        return sheet_day, ""


# ---------------------------------------------------------------- 考研标准答案
# 主人 2026-11-25 口径：「标准答案由我来自己加上去」——
# 于是在 `考研/错题本.md` 每行末尾留了第 5 段：
#     - 2026-11-23 ｜ 机械 ｜ 考点 ｜ 错误原因 ｜ 答案：……
# 有就显示在「看答案」里（单子里的缩进参考行是同一份内容的副本），没有就空着。
KAOYAN_BOOK = Path(getattr(config, "OBSIDIAN_VAULT", "")) / "考研" / "错题本.md"
KY_ROW = re.compile(
    r"^-\s*(\d{4}-\d{2}-\d{2})\s*[｜|]\s*([^｜|]+)[｜|]\s*([^｜|]+)"
    r"(?:[｜|]\s*([^｜|]*))?(?:[｜|]\s*(.*))?$")
KY_SIG_LEN = 16


def _ky_sig(s: str) -> str:
    """考点签名：剥掉科目前缀、LaTeX、markdown 符号与标点，只留可读字符。

    错题本里写的是「初估轴径按扭转强度」，单子里是带公式的整句 —— 两者签名长度不同，
    所以查答案时用「互相包含」匹配（见 `_answer_of`），不要求完全相等。

    2026-11-28 评审 P1-2：算法本体搬进 `hub/matching.py`，这里是薄封装 ——
    读、写两侧从此**同一口径**（之前 answer_editor 用了另一套，导致「读得到改不到」）。
    """
    return matching.match_key(KY_TAG.sub("", _clean(s)), plain=tex2plain)


def _answer_of(sig: str, answers: Dict[str, str]) -> str:
    for k, v in answers.items():
        if k and (k in sig or sig in k):
            return v
    return ""


def _kaoyan_answers() -> Dict[str, str]:
    """{考点签名: 答案}。错题本读不到就返回空 dict（不影响列表）。"""
    if not KAOYAN_BOOK.exists():
        return {}
    out: Dict[str, str] = {}
    try:
        text = KAOYAN_BOOK.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        return {}
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("- ") or "~~" in s:
            continue
        m = KY_ROW.match(s)
        if not m:
            continue
        ans = _clean(m.group(5))
        ans = re.sub(r"^(参考答案|答案)\s*[：:]\s*", "", ans)
        if ans:
            out[_ky_sig(m.group(3))] = ans
    return out


def items(day: Optional[str] = None) -> List[Dict]:
    """ext 段条目 → 与复习列表同构的字典（kind = kaoyan / word）。

    考研条目的 `answer` 从 `考研/错题本.md` 第 5 段读（主人自己补的「答案：…」），
    单子里的缩进参考行只是给人看的副本，权威在错题本。
    """
    sheet_day, text = _read(day)
    answers = _kaoyan_answers()
    out: List[Dict] = []
    for r in parse_ext(text):
        kind = "kaoyan" if r["section"] == "kaoyan" else "word"
        plain = tex2plain(r["key"]) if kind == "kaoyan" else r["key"]
        ans = ""
        if kind == "kaoyan":
            ans = _answer_of(_ky_sig(r["key"]), answers)
        out.append({
            "concept": plain,
            "answer": ans,
            "raw": r["body"],
            "source_ref": ("考研错题·" if kind == "kaoyan" else "英语单词·") + sheet_day[5:],
            "interval_days": 1,
            "next_review": sheet_day,
            "reviews": 0,
            "status": "open",
            "added": sheet_day,
            "stability": None,
            "difficulty": None,
            "early": False,
            "kind": kind,
            "ext": {"section": r["section"], "done": r["done"], "sheet_day": sheet_day},
        })
    return out


def summary(day: Optional[str] = None) -> Dict:
    rows = items(day)
    out = {"day": rows[0]["source_ref"].split("·")[-1] if rows else (day or _today()),
           "kaoyan": 0, "kaoyan_done": 0, "words": 0, "words_done": 0,
           "available": bool(rows)}
    for r in rows:
        k = "kaoyan" if r["kind"] == "kaoyan" else "words"
        out[k] += 1
        if r["ext"]["done"]:
            out[k + "_done"] += 1
    return out


def matches(concept: str, day: Optional[str] = None) -> bool:
    target = tex2plain((concept or "").strip())
    if not target:
        return False
    for r in items(day):
        c = tex2plain(r["concept"])
        if c == target or (len(c) >= 8 and (c[:16] in target or target[:16] in c)):
            return True
    return False


def mark_done(concept: str, day: Optional[str] = None) -> Dict:
    """把单子里对应的那行 `[ ]` 改成 `[x]`。返回 {ok, already, path}。

    前端拿到的是**降级后的题面**（`tex2plain`），文件里是原始 LaTeX ——
    所以两边都先过一次 `tex2plain` 再比，否则带公式的考研题永远匹配不上。
    """
    sheet_day, text = _read(day)
    if not text:
        return {"ok": False, "reason": "no_sheet", "source": "ext"}
    target = tex2plain((concept or "").strip())
    if not target:
        return {"ok": False, "reason": "empty", "source": "ext"}

    raw = rr.sheet_path(sheet_day).read_bytes()
    eol = "\r\n" if b"\r\n" in raw else "\n"
    body = raw.decode("utf-8").replace("\r\n", "\n")
    lines = body.split("\n")
    hit = None
    for n, line in enumerate(lines):
        m = EXT_LINE.match(line)
        if not m:
            continue
        b = _clean(m.group("body"))
        cand = KY_TAG.sub("", b).strip() if KY_TAG.match(b) else b.strip("*").strip()
        c = tex2plain(cand)
        if c == target or (len(c) >= 8 and (c[:16] in target or target[:16] in c)):
            hit = (n, m, line)
            break
    if not hit:
        return {"ok": False, "reason": "not_in_sheet", "source": "ext"}
    n, m, line = hit
    if m.group("mark").lower() == "x":
        return {"ok": True, "already": True, "source": "ext", "concept": target}
    # 只把行首那个复选框换成 [x]，行内其它字符（含主人写的作答）一个都不动
    lines[n] = line.replace("- [ ]", "- [x]", 1)
    data = "\n".join(lines)
    if eol == "\r\n":
        data = data.replace("\n", "\r\n")
    rr.sheet_path(sheet_day).write_bytes(data.encode("utf-8"))
    return {"ok": True, "already": False, "source": "ext", "concept": target,
            "path": str(rr.sheet_path(sheet_day)), "day": sheet_day}


def mark_wrong(concept: str, day: Optional[str] = None) -> Dict:
    """「没记住」：行尾标 `❌`（不打勾）。hermes 的 settle_ext 认这个标记做负结算。

    如果这行之前被误打了 `[x]`，这里会把它退回 `[ ]` 再标 ❌ ——
    账本那边的同日幂等会挡住重复扣分，所以不会因此多扣一次。
    """
    sheet_day, text = _read(day)
    if not text:
        return {"ok": False, "reason": "no_sheet", "source": "ext"}
    target = tex2plain((concept or "").strip())
    if not target:
        return {"ok": False, "reason": "empty", "source": "ext"}

    p = rr.sheet_path(sheet_day)
    raw = p.read_bytes()
    eol = "\r\n" if b"\r\n" in raw else "\n"
    lines = raw.decode("utf-8").replace("\r\n", "\n").split("\n")
    hit = None
    for n, line in enumerate(lines):
        m = EXT_LINE.match(line)
        if not m:
            continue
        b = _clean(m.group("body"))
        cand = KY_TAG.sub("", b).strip() if KY_TAG.match(b) else b.strip("*").strip()
        c = tex2plain(cand)
        if c == target or (len(c) >= 8 and (c[:16] in target or target[:16] in c)):
            hit = (n, line)
            break
    if not hit:
        return {"ok": False, "reason": "not_in_sheet", "source": "ext"}
    n, line = hit
    if "❌" in line or "✗" in line:
        return {"ok": True, "already": True, "source": "ext", "concept": target}
    lines[n] = line.replace("- [x]", "- [ ]", 1).rstrip() + " ❌"
    data = "\n".join(lines)
    if eol == "\r\n":
        data = data.replace("\n", "\r\n")
    p.write_bytes(data.encode("utf-8"))
    return {"ok": True, "already": False, "source": "ext", "concept": target,
            "path": str(p), "day": sheet_day, "wrong": True}

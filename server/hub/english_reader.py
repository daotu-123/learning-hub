# -*- coding: utf-8 -*-
"""英语：今日单词 / 错词新卷 / 今日翻译（2026-11-30）

主人：「把英语复习部分单独拎出来成一个『英语』，包括当天翻译的安排、
当天的单词复习（可以直接加一个按钮来判断正误），同时把当天错的单词再组新卷，向下排列」。

## 三个数据源，都不新建账本

| 区块 | 真源 | 谁在维护 |
|---|---|---|
| 今日单词 | 当天复习单的 `## 🔤 英语 · 今日单词` 段 | hermes `word_review.py` 每天写 |
| 错词新卷 | `英语/单词错词本.md` 的表格（`⏳ 追击中` 那张） | hermes `word_errors.py` 每天 08:30 跑 |
| 今日翻译 | `depot/homework/英语/英语翻译/{YY}.{M}.{D}.md` | 主人手写拍照，`translation_sync.py` 同步 |

错词本那张表的结构（脚本生成，**别手改结构**）：

    | 单词 | 首次标记 | 标记 | 总复习 | 错次 | 连对 | 进度 | 上次复习 | 下次出现 |
    | wimp | 2026-10-22 | *×1 skip×4 ？×5 | 14 | 8 | 0 | ░░░ | 2026-11-29 | 2026-11-30 |

「错词新卷」= 下次出现 <= 今天 且 连对 < 3 的那些 —— 也就是脚本明天会重新考你的词。
"""
from __future__ import annotations

import datetime
import re
from pathlib import Path
from typing import Dict, List

import config
from common import UnsafePath, safe_join

# 错词本里那两张表的标题
TABLE_TITLE = re.compile(r"^##\s*⏳?\s*追击中", re.M)
ROW = re.compile(r"^\|(.+)\|\s*$")


def vault() -> Path:
    return Path(config.OBSIDIAN_VAULT)


def _cell(s: str) -> str:
    return s.strip().strip("*").strip()


def wrong_words(today: str = "", limit: int = 60) -> Dict:
    """错词本 → 追击中的词，按「下次出现」排序。

    返回 `{items:[{word, marks, reviews, wrong, streak, progress, last, next, due}], counts}`
    `due=True` 表示下次出现 <= 今天（该重考了）。
    """
    p = vault() / "英语" / "单词错词本.md"
    if not p.exists():
        return {"items": [], "counts": {"total": 0, "due": 0}, "reason": "no_book"}
    day = today or datetime.date.today().isoformat()
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except Exception as exc:  # noqa: BLE001
        return {"items": [], "counts": {"total": 0, "due": 0}, "reason": str(exc)}

    # 只取「追击中」那张表：从标题往下，遇到下一个 ## 就停
    m = TABLE_TITLE.search(text)
    if not m:
        return {"items": [], "counts": {"total": 0, "due": 0}, "reason": "no_table"}
    body = text[m.end():]
    nxt = re.search(r"^##\s", body, re.M)
    if nxt:
        body = body[: nxt.start()]

    items: List[Dict] = []
    for line in body.split("\n"):
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [_cell(c) for c in ROW.match(s).group(1).split("|")] if ROW.match(s) else []
        if len(cells) < 9:
            continue
        word = cells[0]
        if not word or word in ("单词",) or set(word) <= set(":- "):
            continue
        try:
            streak = int(cells[5])
        except ValueError:
            streak = 0
        nxt_day = cells[8]
        items.append({
            "word": word,
            "first": cells[1],
            "marks": cells[2],
            "reviews": cells[3],
            "wrong": cells[4],
            "streak": streak,
            "progress": cells[6],
            "last": cells[7],
            "next": nxt_day,
            "due": bool(nxt_day) and nxt_day <= day,
        })

    due = [x for x in items if x["due"]]
    # 该重考的排前面；同一天里错得多的排前面
    items.sort(key=lambda x: (not x["due"], -int(x["wrong"] or 0)))
    return {
        "items": items[:limit],
        "counts": {"total": len(items), "due": len(due)},
        "today": day,
    }


def _vault_of(path: Path) -> tuple:
    """这个文件属于 Obsidian 的哪个 vault，以及它在 vault 内的相对路径。

    为什么不用「往上找 `.obsidian`」：`E:/obsidian` 是 junction，
    `depot/homework` 字面路径下也有 `.obsidian`，往上找会先撞到它，
    算出来 vault 名是 `homework` —— 但 Obsidian 里登记的 vault 叫 **`depot-homework`**。
    `obsidian://` 只认登记名，所以直接读 Obsidian 自己的 vault 清单。
    """
    import json as _json
    import os as _os

    try:
        resolved = path.resolve()
    except Exception:  # noqa: BLE001
        resolved = path
    best = ("", path.name)
    oj = Path(_os.environ.get("APPDATA", "")) / "obsidian" / "obsidian.json"
    if not oj.exists():
        return best
    try:
        data = _json.loads(oj.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return best
    for v in (data.get("vaults") or {}).values():
        root = Path(str(v.get("path") or ""))
        try:
            rroot = root.resolve()
        except Exception:  # noqa: BLE001
            continue
        try:
            rel = resolved.relative_to(rroot)
        except ValueError:
            continue
        # 多个 vault 嵌套时取最深的那个
        if len(str(rroot)) > len(str(best[0])) and best[0]:
            continue
        best = (root.name, str(rel).replace("\\", "/"))
    return best


def translation_latest(days: int = 7) -> Dict:
    """最近几篇翻译（`英语翻译/` 下按文件名 `YY.M.D.md` 排序）。

    内容是主人手写的图片引用（`![[Pasted image ....png]]`），
    这里只回文件名 + 日期 + 原始文本，前端把 `![[...]]` 换成 `/img/` 链接显示。
    """
    root = Path(r"E:\obsidian\depot\homework\英语\英语翻译")
    if not root.exists():
        # 兼容 vault 内路径
        root = vault() / "英语" / "英语翻译"
    if not root.exists():
        return {"items": [], "reason": "no_dir"}

    out = []
    for p in sorted(root.glob("*.md"), key=lambda x: x.name, reverse=True):
        stem = p.stem
        if not re.match(r"^\d{1,4}\.\d{1,2}\.\d{1,2}$", stem):
            continue
        try:
            y, mo, d = [int(x) for x in stem.split(".")]
            if y < 100:
                y += 2000
            iso = datetime.date(y, mo, d).isoformat()
        except Exception:  # noqa: BLE001
            iso = ""
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            continue
        # obsidian:// 跳转需要「vault 名 + vault 内相对路径」。
        # 翻译在独立 vault `depot-homework` 里（`E:\obsidian-vaults\depot-homework`），
        # 不是主 vault —— 所以这里现算，不写死。
        vault_name, rel = _vault_of(p)
        out.append({
            "name": p.name,
            "date": iso,
            "text": text[:4000],
            "images": re.findall(r"!\[\[([^\]]+)\]\]", text)[:12],
            "vault": vault_name,
            "rel": rel,
        })
        if len(out) >= days:
            break
    return {"items": out}


def summary() -> Dict:
    """给「英语」视图一次拿全。"""
    from . import extra_reader as er
    words = [r for r in er.items() if r.get("kind") == "word"]
    return {
        "words_today": words,          # 复习单 ext 段那 15 个（可打勾回写）
        "diary": diary_words(),        # 日记里的单词复习表（带中文 + 批改，只读）
        "wrong": wrong_words(),
        "practice": practice_get(),      # 错词练习：{word: {cn, ok}}
        "translation": translation_latest(5),
    }


# ---------------------------------------------------------------- 信息学习（2026-11-30）
_ART_DIRS = ("英语/单词文章",)
_VIDEO_NOTE = "英语/推荐视频.md"


def articles(limit: int = 12) -> List[Dict]:
    """`英语/单词文章/{月}/{日期}.md` 里最近的几篇（只回标题 + 路径，正文按需拉）。"""
    out: List[Dict] = []
    root = vault()
    for sub in _ART_DIRS:
        base = root / sub
        if not base.exists():
            continue
        for p in sorted(base.rglob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True):
            if not p.is_file():
                continue
            rel = str(p.relative_to(root)).replace("\\", "/")
            m = re.search(r"(\d{4}-\d{2}-\d{2})", p.stem)
            out.append({
                "name": p.stem,
                "path": rel,
                "date": m.group(1) if m else "",
                "mtime": int(p.stat().st_mtime),
            })
            if len(out) >= limit:
                return out
    return out


def article_text(rel: str) -> Dict:
    """读一篇文章正文（`![[图片]]` 换成可读提示，正文原样）。"""
    try:
        p = safe_join(vault(), rel)
    except UnsafePath:
        raise ValueError("非法路径")
    if not p.is_file() or p.suffix.lower() != ".md":
        raise ValueError("文件不存在")
    text = p.read_text(encoding="utf-8", errors="ignore")
    # 剥掉 YAML frontmatter：`tags / day / words / model` 那些元数据在阅读视图里是噪音
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            text = text[end + 4:].lstrip("\n")
    return {"path": rel, "text": text[:20000]}


def videos() -> List[Dict]:
    """`英语/推荐视频.md` 里的链接。

    支持三种写法（主人在 Obsidian 里怎么写都能认）：
        - [标题](https://...)
        - 裸链接 https://...
        - `![[视频名]]`（Obsidian 内嵌，跳过）
    """
    p = vault() / _VIDEO_NOTE
    if not p.exists():
        return []
    out: List[Dict] = []
    md = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
    bare = re.compile(r"(?<!\()(https?://[^\s)>\]]+)")
    in_code = False
    for line in p.read_text(encoding="utf-8", errors="ignore").split("\n"):
        s = line.strip()
        # 跳过 ``` 代码块：模板里的「示例写法」不能被当成真视频
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        # 跳过标题、Obsidian 内嵌、以及 `>` 引用块（说明文字里也会贴示例链接）
        if not s or s.startswith("#") or s.startswith("![") or s.startswith(">"):
            continue
        m = md.search(s)
        if m:
            url = m.group(2)
            title = m.group(1).strip()
        else:
            m2 = bare.search(s)
            if not m2:
                continue
            url = m2.group(1)
            title = s.replace(url, "").strip(" -—·:：") or url
        src = ""
        low = url.lower()
        if "bilibili.com" in low or "b23.tv" in low:
            src = "B站"
        elif "youtube.com" in low or "youtu.be" in low:
            src = "YouTube"
        out.append({"title": title[:120], "url": url, "source": src})
        if len(out) >= 30:
            break
    return out


def info() -> Dict:
    return {"articles": articles(), "videos": videos()}

# ---------------------------------------------------------------- 日记里的单词复习表（2026-11-30）
# 主人：「英语单词复习的格式参考日记里的」。
# 日记里是 `<!-- word-review:start -->` 段内的一张表，**两组并排**（单词|中文|批改 ×2）：
#     | (given that) | 鉴于 |  | (make it) | 做 |  |
#     | (clinical)   | ？（正：临床的） | ❌ | (consumption) | 消耗量 | ✅ |
# 中文列写 `？（正：xxx）` 是主人自己的错题正解写法，原样保留给前端显示。
WORD_SEG = re.compile(r"<!--\s*word-review:start\s*-->(.*?)<!--\s*word-review:end\s*-->", re.S)
HEAD_TITLE = re.compile(r"^###\s*📖\s*单词复习\s*[（(]([^）)]*)[）)]", re.M)


def diary_words(date: str = "") -> Dict:
    """读某天日记里的单词复习表。

    返回 `{date, title, items:[{word, cn, mark}], counts:{all, ok, bad, blank}}`。
    **只读** —— 中枢从不写日记（2026-11-23 那次事故的教训）。
    """
    day = date or datetime.date.today().isoformat()
    try:
        d = datetime.date.fromisoformat(day)
    except ValueError:
        d = datetime.date.today()
        day = d.isoformat()
    root = vault() / "日记"
    cand = list(root.rglob(f"{day}.md")) if root.exists() else []
    if not cand:
        return {"date": day, "title": "", "items": [], "counts": {"all": 0, "ok": 0, "bad": 0, "blank": 0},
                "reason": "no_diary"}
    text = cand[0].read_text(encoding="utf-8", errors="ignore")

    m = WORD_SEG.search(text)
    if not m:
        return {"date": day, "title": "", "items": [], "counts": {"all": 0, "ok": 0, "bad": 0, "blank": 0},
                "reason": "no_segment"}
    seg = m.group(1)
    tm = HEAD_TITLE.search(seg)
    title = tm.group(1).strip() if tm else ""

    items: List[Dict] = []
    for line in seg.split("\n"):
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        # 两组并排：每 3 个一单元
        for base in range(0, len(cells) - 2, 3):
            word = cells[base].strip("*").strip()
            cn = cells[base + 1].strip()
            mark = cells[base + 2].strip()
            if not word or word in ("单词",) or set(word) <= set(":- "):
                continue
            # `(given that)` → `given that`（括号只是日记里的排版）
            plain_word = word[1:-1].strip() if word.startswith("(") and word.endswith(")") else word
            items.append({"word": plain_word, "cn": cn, "mark": mark})

    ok = sum(1 for x in items if "✅" in x["mark"])
    bad = sum(1 for x in items if "❌" in x["mark"])
    blank = len(items) - ok - bad
    return {
        "date": day,
        "title": title,
        "items": items,
        "counts": {"all": len(items), "ok": ok, "bad": bad, "blank": blank},
    }

# ---------------------------------------------------------------- 错词练习（2026-11-30）
# 主人：「这个错题组卷只在学习中枢这里，样式和原先的单词复习一样，单词-翻译空-正误空」
#
# 所以错词本那张表**不动**（它是 hermes 生成的，结构不能手改），
# 中枢自己存一份「今天练到哪儿了」：
#     { "2026-11-30": { "wimp": {"cn": "懦弱的人", "ok": true}, ... } }
# 落在 DATA_DIR（中枢自己的数据目录），和 Obsidian 完全隔离。
PRACTICE_JSON = lambda: Path(config.DATA_DIR) / "word_practice.json"  # noqa: E731


def _practice_load() -> Dict:
    import json
    p = PRACTICE_JSON()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def practice_get(date: str = "") -> Dict:
    """某天的练习记录 `{word: {cn, ok}}`。"""
    day = date or datetime.date.today().isoformat()
    return (_practice_load().get(day) or {})


def practice_set(date: str, word: str, cn: str = "", ok=None, right=None) -> Dict:
    """写一条练习记录（只写中枢本地，不碰 Obsidian）。

    `right` 是判错时 AI 给出的**正确释义**，前端拿它显示「正确：xxx」。
    """
    import json
    from common import atomic_write

    day = date or datetime.date.today().isoformat()
    word = (word or "").strip()
    if not word:
        return {"ok": False, "reason": "empty"}
    data = _practice_load()
    bucket = data.setdefault(day, {})
    rec = bucket.setdefault(word, {})
    if cn is not None:
        rec["cn"] = str(cn)[:200]
    if ok is not None:
        rec["ok"] = bool(ok)
    if right is not None:
        rec["right"] = str(right)[:60]
    # 只留最近 30 天，别让文件无限长
    if len(data) > 30:
        for k in sorted(data.keys())[:-30]:
            data.pop(k, None)
    atomic_write(PRACTICE_JSON(), json.dumps(data, ensure_ascii=False, indent=1))
    return {"ok": True, "date": day, "word": word, "record": rec}
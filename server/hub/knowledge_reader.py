# -*- coding: utf-8 -*-
"""知识点本（knowledge_book）读取适配层 —— 2026-11-21

背景
----
复习体系在 2026-11-19/20 换过一次：
  · 旧：`hermes-scripts/review_queue.json`（艾宾浩斯队列，200 条）
  · 新：`{vault}/求职/面经/知识点本.json`（knowledge_book.py 维护，20 条）

学习中枢原来只读旧队列，所以换体系之后面板上一直是旧的 200 条 / 181 条到期，
和主人现在实际在复习的那本「知识点本」对不上（owner：「复习到期和卡片重置了，
和目前的复习进度保持对齐」）。

这里把知识点本映射成和 `queue_reader.review_queue()` **完全一样的结构**，
路由层只要换个数据源就行，前端不用动。

间隔阶梯（与 knowledge_book.due_date 保持一致）：
    reviews == 0 → 首次，隔 1 天
    reviews == 1 → +3 天
    reviews == 2 → +7 天
    reviews == 3 → +15 天
    reviews >= 4 → +30 天
"""
from common import atomic_write
import datetime
import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import config
from . import srs

BOOK_JSON = Path(config.OBSIDIAN_VAULT) / "求职" / "面经" / "知识点本.json"

LADDER = {1: 3, 2: 7, 3: 15}
LADDER_MAX = 30


_SEG_SPLIT = re.compile(r"[|｜]")
_Q_SPLIT = re.compile(r"[：:]")


def _segments(text: str):
    """按 `|` 拆段，丢掉空段。全半角竖线都认。"""
    return [x for x in _SEG_SPLIT.split(str(text or "")) if x.strip()]


def _split_one(seg: str):
    """单段 `题干：答案` → (题干, 答案)。没有冒号则整段都是题干。"""
    s = str(seg or "").strip()
    m = _Q_SPLIT.search(s)
    if not m:
        return s, ""
    return s[: m.start()].strip(), s[m.end():].strip()


def _split_qa(text: str):
    """知识点本的 text 是「问题：答案」，支持 `A：答1|B：答2` 多段。

    返回 `(题干, 答案)`：
        题干 = 各段题干用**空格**连接 —— 主人定的口径：
               `aaa：bbb|ccc：ddd` 挖空后是 `aaa：＿＿ ccc：＿＿`
        答案 = 各段答案用 ` | ` 连接 —— 展示时能看出是两问两答

    （2026-11-28 修：原来只按第一个冒号拆，多段题的第二段会被整段塞进答案，
      题目却只挖一个空。）
    """
    segs = _segments(text)
    if not segs:
        return str(text or "").strip(), ""
    qs, ans = [], []
    for seg in segs:
        q, a = _split_one(seg)
        if q:
            qs.append(q)
        if a:
            ans.append(a)
    return " ".join(qs), " | ".join(ans)


def _cloze(text: str) -> str:
    """把 `题干：答案` 变成 `题干：＿＿＿＿`；**多段各自挖空**。"""
    out = []
    for seg in _segments(text):
        q, a = _split_one(seg)
        if not q:
            continue
        out.append(q + "：＿＿＿＿" if a else q)
    if not out:
        return str(text or "").strip()
    return " ".join(out)



def _key(text: str) -> str:
    """匹配用的键：**第一段**的题干，去掉挖空符与序号前缀。

    只取第一段是刻意的（2026-11-28 修「点 ✅ 不消除」）：
    `_cloze` 把多段题拼成 `A：＿＿ B：＿＿`（空格分隔、没有 `|`），
    而账本原文是 `A：答案|B：答案`（有 `|`）。若拿「全部题干拼接」当键，
    原文能拆两段、挖空拆不出第二段 —— 两边键必然不同，`advance()` 就找不到条目，
    表现为点了 ✓ 毫无反应。

    第一段的题干在两种形态下都一样，所以键稳定。匹配本来也只是「定位这一条」。
    """
    segs = _segments(text)
    first = segs[0] if segs else str(text or "")
    q, _a = _split_one(first)
    q = q.replace("＿", "").strip()
    q = re.sub(r"^\s*[（(]?\d+[）)]?\s*[.、:：)）]?\s*", "", q)
    return q.strip()



def gap_days(reviews: int) -> int:
    n = int(reviews or 0)
    if n <= 0:
        return 1
    return LADDER.get(n, LADDER_MAX)


def due_date(it: Dict) -> str:
    """与 knowledge_book.due_date 同一套算法。"""
    if it.get("due"):
        return str(it["due"])
    try:
        first = datetime.date.fromisoformat(it.get("first") or "2026-01-01")
    except ValueError:
        first = datetime.date(2026, 1, 1)
    n = int(it.get("reviews", 0) or 0)
    if n <= 0:
        return (first + datetime.timedelta(days=1)).isoformat()
    base_s = it.get("last") or it.get("first") or "2026-01-01"
    try:
        base = datetime.date.fromisoformat(str(base_s)[:10])
    except ValueError:
        base = first
    return (base + datetime.timedelta(days=gap_days(n))).isoformat()


# ---------------------------------------------------------------- 复习单打勾回写
# 复习单（知识点复习-YYYY-MM-DD.md）里写着「补得出打 ✅，我把它已复习+1」，
# 但 hermes 那边的 knowledge_book.py **没有**解析 ✅/❌ 的函数（全目录扫过，
# ✅ 只出现在说明文字和别的脚本的输出符号里）。所以 Obsidian 里打勾一直是"白打"。
# 这里补上这一环：读复习单里的 ✅/❌，按 sheet 日期推进知识点本（幂等）。

SHEET_GLOB = "知识点复习-*.md"


def _sheet_files():
    d = BOOK_JSON.parent
    if not d.exists():
        return []
    return sorted(d.glob(SHEET_GLOB))


def _sheet_date(path) -> str:
    import re as _re
    m = _re.search(r"(\d{4}-\d{2}-\d{2})", path.name)
    return m.group(1) if m else ""


# ---------------------------------------------------------------- hermes 单子的 ☑
# 2026-11-25：主人日常在 Obsidian 里打的勾，打在 hermes 那份
# `总结&复习/{YY}年{M}月/{date}.md` 上（`- ☐ N. 题干：＿＿＿＿` → 改成 `☑`），
# 而不是中枢自己渲染的 `知识点复习-*.md`。所以那条回写通道以前等于白打。
# 这里补一条：读 hermes 单子的 ☑，同样算「答对」，推进知识点本。
HERMES_SIG_LEN = 8
# 行首的复选框 + 序号（`- ☑ 1. `）要先剥掉，否则签名里会混进 ☑ 和数字，谁都对不上
_LINE_PREFIX = re.compile(r"^\s*[-*]\s*[☐☑✅✔√]?\s*\d{1,2}\s*[.、)）]\s*")
_SIG_DROP = re.compile(r"[①-⑩＿_\s：:，,。．.、（）()【】\[\]|｜→·\-—]+")


def _sig(s: str) -> str:
    """比对用签名：剥掉复选框/序号，再去掉段号、挖空符、标点空白，取前 N 个字。"""
    s = _LINE_PREFIX.sub("", str(s or ""))
    return _SIG_DROP.sub("", s)[:HERMES_SIG_LEN]


def hermes_sheet_root():
    try:
        return Path(config.OBSIDIAN_VAULT) / "总结&复习"
    except Exception:  # noqa: BLE001
        return BOOK_JSON.parent.parent.parent / "总结&复习"


def hermes_sheet_files(days: int = 21):
    """最近的 hermes 复习单（新→旧，**不含未来的预建单**）。

    未来那份也写着挖空行，但拿它去结算等于「提前给分」——一律不认。
    """
    root = hermes_sheet_root()
    if not root.exists():
        return []
    today = datetime.date.today().isoformat()
    out = []
    for p in root.glob("*年*月/2026-*.md"):
        d = _sheet_date(p)
        if d and d <= today:
            out.append((d, p))
    out.sort(key=lambda x: x[0], reverse=True)
    return out[:max(1, days)]


def parse_hermes_marks(path, book=None):
    """读 hermes 复习单里打了 ☑ 的挖空行 → {题目键: 'ok'}。

    做法是「按知识点本的条目反查单子」：用条目的签名去单子里找那行，
    找到且行首是 ☑/✅ 就算答对。这样不怕序号变化、也不怕多段条目被拆行。
    """
    book = book or _load()
    if not book:
        return {}
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        return {}
    done_lines = []
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("-"):
            continue
        if s[2:3] in ("☑", "✅", "✔", "√") or s[1:2] in ("☑", "✅", "✔", "√"):
            done_lines.append(_sig(s))
    if not done_lines:
        return {}
    marks = {}
    for it in book.get("items") or []:
        sig = _sig(it.get("text", ""))
        if len(sig) < 4:
            continue
        hit = False
        for dl in done_lines:
            if len(dl) < 4:
                continue
            # 单子里那行是挖空态（短），条目里是完整句（长）：两个方向都比
            if dl in sig or sig in dl:
                hit = True
                break
        if hit:
            marks[_key(it.get("text", ""))] = "ok"
    return marks


def parse_sheet_marks(path):
    """返回 {题目键: 'ok'|'bad'}"""
    import re as _re
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        return {}
    marks = {}
    parts = _re.split(r"(?m)^##\s+", text)
    for chunk in parts[1:]:
        lines = chunk.splitlines()
        if not lines:
            continue
        title = lines[0]
        # 只认「1. xxx」这种编号小节；「复习完怎么办」这类说明直接跳过。
        # 注意：挖空后题干里的「：」已经被替换成 ＿＿＿＿，所以不能靠冒号判断。
        if not _re.match(r"^\s*\d+\s*[.、]", title):
            continue
        body = "\n".join(lines[1:])
        if "✅" in body:
            marks[_key(title)] = "ok"
        elif "❌" in body:
            marks[_key(title)] = "bad"
    return marks


def apply_sheet_marks() -> dict:
    """把复习单里的 ✅/❌/☑ 应用到知识点本。返回 {applied, skipped, sheets}"""
    book = _load()
    if not book:
        return {"applied": 0, "skipped": 0, "sheets": 0}
    idx = {}
    for it in book.get("items", []):
        idx.setdefault(_key(it.get("text", "")), it)
    applied = skipped = 0
    changed = False
    sheets = 0
    # ① 中枢自己渲染的那份（旧口径：段里写 ✅/❌）
    for path in _sheet_files():
        day = _sheet_date(path)
        if not day:
            continue
        sheets += 1
        a, s = _apply_marks(idx, day, parse_sheet_marks(path))
        applied += a
        skipped += s
        changed = changed or bool(a)
    # ② hermes 的「总结&复习」单子（主人日常口径：`☐` 改 `☑`）
    try:
        for day, path in hermes_sheet_files():
            sheets += 1
            a, s = _apply_marks(idx, day, parse_hermes_marks(path, book))
            applied += a
            skipped += s
            changed = changed or bool(a)
    except Exception:  # noqa: BLE001
        pass
    if changed:
        import datetime as _dt
        book["updated_at"] = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _save(book)
    return {"applied": applied, "skipped": skipped, "sheets": sheets}


def _apply_marks(idx, day: str, marks) -> tuple:
    """把一份单子的打勾应用到知识点本（幂等：同一天只推一次）。"""
    applied = skipped = 0
    for k, mark in (marks or {}).items():
        it = idx.get(k)
        if it is None:
            continue
        if str(it.get("last_review") or "")[:10] >= day:
            skipped += 1
            continue
        srs.schedule_after(it, mark == "ok", day)
        applied += 1
    return applied, skipped

# ---------------------------------------------------------------- 复习单同步
# 2026-11-24 主人反馈：在中枢点完 ✓，回到当天的复习文档，《- 已复习 N 次 ｜ 下次 D》那行没变。
# 原因：复习单只是生成时的**快照**，知识点本变了它不会跟着变。
# 这里补上：打勾后就地更新当天那份 `知识点复习-YYYY-MM-DD.md`（保留手写内容），
# 当天还没有这份文件就按同一模板生成一份。
SHEET_TPL = "知识点复习-%s.md"
META_LINE = re.compile(r"(?m)^- 已复习 .*$")


def sheet_path(day: str):
    return BOOK_JSON.parent / (SHEET_TPL % day)


def _meta_line(it: Dict) -> str:
    return "- 已复习 %d 次 ｜ 下次 %s ｜ 出自：%s" % (
        int(it.get("reviews", 0) or 0), due_date(it), str(it.get("first") or "")[:10])


def _render_section(it: Dict, n: int) -> str:
    q, a = _split_qa(it.get("text", ""))
    out = ["## %d. %s" % (n, _cloze(it.get("text", ""))), "", _meta_line(it), ""]
    if a:
        out += ["> [!success]- 答案（自己补完再点开）", "> %s" % a, ""]
    if it.get("note"):
        out += ["- 钩子：%s" % it["note"], ""]
    out += ["- 我的作答：", ""]
    return "\n".join(out)


def render_sheet(day: str) -> int:
    """按知识点本重渲染当天复习单（会覆盖同名文件）。返回条目数。"""
    day = day or datetime.date.today().isoformat()
    book = _load()
    if not book:
        return 0
    items = [i for i in (book.get("items") or [])
             if i.get("status", "open") == "open" and due_date(i) <= day]
    items.sort(key=lambda i: (due_date(i), -int(i.get("reviews", 0) or 0)))
    head = [
        "# 知识点复习清单 · %s" % day, "",
        "> 由学习中枢从知识点本抽取：**下次复习日 ≤ %s** 的条目，共 **%d** 条。" % (day, len(items)), "",
        "> 挖空规则：「：」后面的答案已遮成 `＿＿＿＿`。先自己补全 → 点开答案对照 → 补得出打 `✅`，补不出打 `❌`。", "",
        "",
    ]
    body = []
    for n, it in enumerate(items, 1):
        body.append(_render_section(it, n))
    text = "\n".join(head) + ("\n".join(body) + "\n" if body else "")
    p = sheet_path(day)
    atomic_write(p, text)
    return len(items)


def _section_key(heading: str) -> str:
    m = re.match(r"^\s*\d+\s*[.、]\s*(.*)$", heading)
    return _key(m.group(1) if m else heading)


def sync_sheet(day: Optional[str] = None, create: bool = True) -> Dict:
    """把当天复习单里的「已复习 N 次 ｜ 下次 D」同步成知识点本的当前值。

    只改这一行（和空着的「我的作答」补个 ✅），手写内容一律保留。
    返回 {"updated": n, "created": bool, "path": ...}
    """
    day = day or datetime.date.today().isoformat()
    p = sheet_path(day)
    book = _load() or {}
    by_key = {}
    for it in (book.get("items") or []):
        by_key.setdefault(_key(it.get("text", "")), it)
    if not p.exists():
        if not create:
            return {"updated": 0, "created": False, "path": str(p)}
        # 今天没有到期条目就别生成一张空单子
        if not [i for i in (book.get("items") or [])
                if i.get("status", "open") == "open" and due_date(i) <= day]:
            return {"updated": 0, "created": False, "items": 0, "path": str(p)}
        n = render_sheet(day)
        return {"updated": 0, "created": True, "items": n, "path": str(p)}
    text = p.read_text(encoding="utf-8")
    parts = re.split(r"(?m)^(##\s+.*)$", text)
    updated = 0
    out = [parts[0]]
    for i in range(1, len(parts), 2):
        heading = parts[i]
        chunk = parts[i + 1] if i + 1 < len(parts) else ""
        it = by_key.get(_section_key(heading.replace("##", "", 1)))
        if it is not None:
            new_meta = _meta_line(it)
            if META_LINE.search(chunk):
                chunk2 = META_LINE.sub(new_meta, chunk, count=1)
            else:
                chunk2 = "\n" + new_meta + chunk
            if str(it.get("last_review") or "")[:10] == day:
                chunk2 = re.sub(r"(?m)^- 我的作答：[ \t]*$", "- 我的作答：✅", chunk2, count=1)
            if chunk2 != chunk:
                updated += 1
            chunk = chunk2
        out.append(heading)
        out.append(chunk)
    if updated:
        atomic_write(p, "".join(out))
    return {"updated": updated, "created": False, "path": str(p)}

def available() -> bool:
    return BOOK_JSON.exists()


def _load() -> Optional[Dict]:
    if not BOOK_JSON.exists():
        return None
    try:
        return json.loads(BOOK_JSON.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _item(it: Dict) -> Dict:
    dd = due_date(it)
    q, a = _split_qa(it.get("text", ""))
    return {
        "concept": _cloze(it.get("text", "")),
        "answer": a,
        "raw": it.get("text", ""),
        "source_ref": "知识点本" + ("·" + it["cat"] if it.get("cat") else ""),
        # 间隔以排程写下的为准（记忆强度算出来的），没有再退回阶梯
        "interval_days": srs.interval_of(it),
        "next_review": dd,
        "reviews": int(it.get("reviews", 0) or 0),
        "status": it.get("status", "open"),
        "added": it.get("first", ""),
        "stability": it.get("stability"),
        "difficulty": it.get("difficulty"),
        "early": False,
    }


def review_book() -> Dict:
    """与 queue_reader.review_queue() 同结构：total / active / done / due_today / due"""
    book = _load()
    if not book:
        return {"total": 0, "active": 0, "done": 0, "due_today": 0, "due": []}
    items: List[Dict] = book.get("items") or []
    today = datetime.date.today().isoformat()
    active, done, due = [], [], []
    for raw in items:
        it = _item(raw)
        if it["status"] == "done":
            done.append(it)
        else:
            active.append(it)
            if it["next_review"] and it["next_review"] <= today:
                due.append(it)
    active.sort(key=lambda x: (x["next_review"], -x["reviews"]))
    due.sort(key=lambda x: (x["next_review"], -x["reviews"]))
    # 「学习中」= 还没到期的（按下次日期排），让人知道接下来要复习什么
    due_ids = {id(x) for x in due}
    upcoming = [x for x in active if id(x) not in due_ids][:40]
    # 2026-11-23 主人改口径：**只排今天的**，不再拿「最早要到期的」凑数。
    # 谁该今天复习就显示谁；今天没人到期，列表就是空的（不塞"提前"的进来）。
    return {
        "total": len(items),
        "active": len(active),
        "done": len(done),
        "due_today": len(due),
        "due_real": len(due),
        "early": 0,
        "due": due,
        "active_items": upcoming,
    }


def _save(book: Dict) -> None:
    """写主账本。

    2026-11-28 评审 P1-3：原来这里是 `BOOK_JSON.write_text(...)` **直接覆盖**。
    知识点本是全系统的主账本，写到一半崩溃会留下截断的 JSON，`_load()` 解析失败
    返回 None，而 `available()` 仍为 True —— 页面表现为「知识点全没了」且毫无报错。
    改走 common.atomic_write（临时文件 + fsync + os.replace）。
    """
    atomic_write(BOOK_JSON, json.dumps(book, ensure_ascii=False, indent=1) + "\n")


def advance(text: str, today: Optional[str] = None, correct: bool = True) -> Tuple[Optional[Dict], bool]:
    """复习完成（或没记住）：correct=True → reviews+1、间隔按记忆强度往后推；
    correct=False → 连对清零、明天再来。

    返回 (命中的条目 或 None, 今天是否已经推进过)。
    """
    book = _load()
    if not book:
        return None, False
    day = today or datetime.date.today().isoformat()
    target = (text or "").strip()
    if not target:
        return None, False
    hit = None
    already = False
    k_target = _key(target)

    # 2026-11-30 工程档案 CR-006：原来三个条件取「或」，`target in name` 那一条
    # 会让子串匹配**命中第一条就 break** —— 题干互相包含时改错条目。
    # 现在两轮选，且每轮都要求**唯一**：
    #   ① 键相等（首段题干）；
    #   ② 唯一子串（如「公差配合」对「错题-公差配合」）。
    # 0 条或 >1 条都不动 —— 宁可不改，也不改错。
    items = book.get("items", [])
    chosen = []
    exact = [it for it in items if k_target and _key(str(it.get("text", ""))) == k_target]
    if len(exact) == 1:
        chosen = exact
    else:
        loose = [it for it in items
                 if target == str(it.get("text", ""))
                 or (target and target in str(it.get("text", "")))]
        if len(loose) == 1:
            chosen = loose

    for it in chosen:
        if str(it.get("last_review") or "")[:10] == day:
            already = True
            hit = it
            break
        srs.schedule_after(it, bool(correct), day)
        hit = it
        break
    if hit is not None and not already:
        book["updated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _save(book)
        return _item(hit), False
    return (_item(hit) if hit else None), already

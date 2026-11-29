# -*- coding: utf-8 -*-
"""hermes「总结&复习」单子的 ☑ 回写（2026-11-25）。

主人在 Obsidian 里打勾打在 hermes 那份单子上（`- ☐ N. 题干：＿＿＿＿` → `☑`），
以前中枢只认自己渲染的 `知识点复习-*.md`，等于白打。这里锁住新通道的行为。
"""
import datetime
import json
from pathlib import Path

import pytest

from hub import knowledge_reader as kr

# 2026-11-28：原来这里写死 "2026-11-25"，一到 28 号就全红 ——
# 因为测试拿 FUTURE 当「未来单子」，而 28 号成了今天，它不再是未来。
# 日期一律按「相对今天」算，任何一天跑都成立。
_TODAY = datetime.date.today()
DAY = (_TODAY - datetime.timedelta(days=2)).isoformat()     # 有内容的旧单子
FUTURE = (_TODAY + datetime.timedelta(days=3)).isoformat()  # 还没到的单子

SHEET = """---
date: {DAY}
type: summary-review
---

## 📝 今日总结（主人手填）

<!-- summary:start -->
- 1、机械性能包括：硬度，强度
<!-- summary:end -->

## 🔁 今日复习

<!-- review:start -->
> **今天**：知识点挖空 3 条。

### 📌 错题复测（答案写在 `：` 后面）

- [ ] **【错题复测】轴承代号 00、01、02、03 各代表多大内径？**（连续答对 0/3 · 完成得 5 分）：

### ✍️ 知识点挖空（就业）

> 每条「：」后面的答案挖成 `＿＿＿＿`。补得出把 `☐` 改成 `☑`，写完再点开对答案。

- ☑ 1. 螺栓长度确定：＿＿＿＿
- ☐ 2. 气动系统压力一般为：＿＿＿＿
- ☑ 3. ① 深沟球接触角为＿＿＿＿
    ② 角接触球轴承的常用接触角为＿＿＿＿
- ☐ 4. 焊接性能：碳含量越低越好

<details><summary>👀 对答案（写完再点开）</summary>

1. 被联件总厚度+平垫厚度
2. 0.5~0.7 MPA
3. ①0° | ②15°、25°、40°
4. 碳含量越低越好

</details>
<!-- review:end -->
""".replace("{DAY}", DAY)

BOOK = {
    "version": 1,
    "items": [
        {"text": "螺栓长度确定：被联件总厚度+平垫厚度 2 倍+螺母厚+外露 2~3 螺距", "status": "open",
         "reviews": 1, "first": "2026-11-23", "last": "2026-11-24", "due": "2026-11-25"},
        {"text": "气动系统压力一般为：0.5~0.7 MPA", "status": "open",
         "reviews": 1, "first": "2026-11-23", "last": "2026-11-24", "due": "2026-11-25"},
        {"text": "深沟球接触角为：0° | 角接触球轴承的常用接触角为：15°、25°、40°", "status": "open",
         "reviews": 1, "first": "2026-11-23", "last": "2026-11-24", "due": "2026-11-25"},
        {"text": "焊接性能：碳含量越低越好", "status": "open",
         "reviews": 1, "first": "2026-11-23", "last": "2026-11-24", "due": "2026-11-25"},
    ],
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    root = tmp_path / "vault" / "总结&复习" / "26年11月"
    root.mkdir(parents=True)
    sheet = root / (DAY + ".md")
    sheet.write_text(SHEET, encoding="utf-8")
    # 未来日期那份：拿去结算等于提前给分，必须被排除
    (root / (FUTURE + ".md")).write_text(SHEET, encoding="utf-8")

    book_path = tmp_path / "vault" / "求职" / "面经" / "知识点本.json"
    book_path.parent.mkdir(parents=True)
    book_path.write_text(json.dumps(BOOK, ensure_ascii=False, indent=1), encoding="utf-8")

    monkeypatch.setattr(kr, "BOOK_JSON", book_path)
    monkeypatch.setattr(kr, "hermes_sheet_root", lambda: tmp_path / "vault" / "总结&复习")
    return {"sheet": sheet, "book": book_path, "root": root}


def test_sig_strips_checkbox_and_number():
    assert kr._sig("- ☑ 1. 螺栓长度确定：＿＿＿＿") == "螺栓长度确定"
    assert kr._sig("螺栓长度确定：被联件总厚度") == "螺栓长度确定被联"


def test_parse_marks_reads_only_checked_rows(env):
    marks = kr.parse_hermes_marks(env["sheet"], BOOK)
    # 第 1 条 ☑、第 2 条 ☐、第 3 条（多段）☑、第 4 条 ☐
    # 2026-11-28：`|` 现在是「一问一答结束」的分隔，`_key` 会把多段题的题干
    # 用空格拼起来（`深沟球接触角为 角接触球轴承的常用接触角为`）。
    # 所以这里不再写死整串，改成「命中哪两条」+「多段那条被拼起来了」。
    assert len(marks) == 2
    assert "螺栓长度确定" in marks
    multi = [k for k in marks if k.startswith("深沟球接触角为")]
    assert multi, "多段题那条没被识别：%s" % list(marks)
    # `_key` 只取**第一段**题干（见 knowledge_reader._key 的注释），
    # 这样账本原文（有 `|`）与挖空文本（没有 `|`）算出来才是同一个键。
    assert multi[0] == "深沟球接触角为", "多段题的键应当是首段题干：%r" % multi[0]
    assert all(v == "ok" for v in marks.values())


def test_explanatory_line_does_not_count(env):
    """说明文字里也有 `☐`/`☑`，它不以 - 开头，不能算打卡。"""
    text = env["sheet"].read_text(encoding="utf-8")
    assert "补得出把 `☐` 改成 `☑`" in text
    marks = kr.parse_hermes_marks(env["sheet"], BOOK)
    assert len(marks) == 2


def test_future_sheets_excluded(env):
    days = [d for d, _p in kr.hermes_sheet_files(10)]
    assert DAY in days
    assert FUTURE not in days


def test_apply_advances_only_checked(env):
    res = kr.apply_sheet_marks()
    assert res["applied"] == 2, res
    book = json.loads(env["book"].read_text(encoding="utf-8"))
    by = {it["text"]: it for it in book["items"]}
    hit = by["螺栓长度确定：被联件总厚度+平垫厚度 2 倍+螺母厚+外露 2~3 螺距"]
    miss = by["气动系统压力一般为：0.5~0.7 MPA"]
    assert hit["reviews"] == 2 and hit["last_review"] == DAY
    assert miss["reviews"] == 1, "没打勾的不该被推进"


def test_apply_is_idempotent_same_day(env):
    kr.apply_sheet_marks()
    again = kr.apply_sheet_marks()
    assert again["applied"] == 0
    assert again["skipped"] >= 2
    book = json.loads(env["book"].read_text(encoding="utf-8"))
    hit = next(it for it in book["items"] if it["text"].startswith("螺栓长度确定"))
    assert hit["reviews"] == 2, "同一天重跑不该再 +1"


# ---------------------------------------------------------------- 「没记住」✗
def test_advance_wrong_resets(env):
    """correct=False（≡ 界面上的 ✗）→ 连对清零、下次提前，不该继续 +1。"""
    text = "螺栓长度确定：被联件总厚度+平垫厚度 2 倍+螺母厚+外露 2~3 螺距"
    item, already = kr.advance(text, today=DAY, correct=False)
    assert item is not None and already is False
    book = json.loads(env["book"].read_text(encoding="utf-8"))
    hit = next(it for it in book["items"] if it["text"].startswith("螺栓长度确定"))
    assert hit["last_review"] == DAY
    assert int(hit.get("reviews", 0)) == 0, "没记住要清零"
    # 2026-11-29 修：原来写死 `<= "2026-11-27"`，跨天必挂。
    # 「没记住」的语义是**明天再来**（间隔下限 1 天），所以 due 应当正好是 DAY+1。
    expect_due = (_TODAY - datetime.timedelta(days=1)).isoformat()   # DAY 是 _TODAY-2
    assert hit["due"] == expect_due, "没记住应当是明天再来：%s != %s" % (hit["due"], expect_due)

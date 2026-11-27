# -*- coding: utf-8 -*-
"""复习单 ext 段（考研错题 / 英语单词）的读取与打勾（2026-11-25）。

中枢只做两件事：读出来给人看、点 ✓ 把单子里那行 `[ ]` 改成 `[x]`。
结算（连对计数 / 错题本划掉 / 单词 FSRS）由 hermes 的 learning_sync.settle_ext 统一做，
所以这里只锁「读得对、写回不串行」。
"""
from pathlib import Path

import pytest

from hub import extra_reader as er
from hub import retest_reader as rr

DAY = "2026-11-24"
TODAY = "2026-11-25"

SHEET = """---
date: 2026-11-24
type: summary-review
---

# 🧾 2026-11-24 总结 & 复习

## 🔁 今日复习

<!-- review:start -->
> **今天**：复测 1 条 ＋ 知识点挖空 1 条。

### 📌 错题复测（答案写在 `：` 后面）

- [ ] **【错题复测】轴承代号 00、01、02、03 各代表多大内径？**（连续答对 0/3 · 完成得 5 分）：

### ✍️ 知识点挖空（就业）

- ☐ 1. 螺栓长度确定：＿＿＿＿

<!-- ext:start -->

## 📘 考研 · 错题复测

- [ ] **【考研·机械】初估轴径按扭转强度**（$d\\ge A_0$）；结构定型后按弯扭合成校核** ｜ 选错（完成得 5 分）：
- [ ] **【考研·数学】无穷小是「极限为 0 的变量」不是数** ｜ 概念混淆（完成得 5 分）：

## 🔤 英语 · 今日单词（3）

- [ ] **wimp**（完成得 5 分）：
- [ ] **comic**（完成得 5 分）：
- [ ] **crumble**（完成得 5 分）：

<!-- ext:end -->
<!-- review:end -->
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    root = tmp_path / "vault" / "总结&复习"
    month = root / "26年11月"
    month.mkdir(parents=True)
    sheet = month / (DAY + ".md")
    sheet.write_text(SHEET, encoding="utf-8")
    monkeypatch.setattr(rr, "SHEET_ROOT", root)
    monkeypatch.setattr(rr, "_today", lambda: TODAY)
    return {"sheet": sheet, "root": root}


def test_parse_two_sections(env):
    text = env["sheet"].read_text(encoding="utf-8")
    rows = er.parse_ext(text)
    assert [r["section"] for r in rows] == ["kaoyan", "kaoyan", "words", "words", "words"]
    assert rows[0]["done"] is False
    assert rows[0]["key"].startswith("初估轴径按扭转强度")
    assert rows[2]["key"] == "wimp"


def test_knowledge_section_not_mixed_in(env):
    """「📌 错题复测」和「✍️ 知识点挖空」在两段哨兵之外，不能被 ext 解析吃进来。"""
    text = env["sheet"].read_text(encoding="utf-8")
    keys = [r["key"] for r in er.parse_ext(text)]
    assert not any("轴承代号" in k for k in keys)
    assert not any("＿＿＿＿" in k for k in keys)


def test_items_shape(env):
    rows = er.items()
    assert len(rows) == 5
    kinds = [r["kind"] for r in rows]
    assert kinds.count("kaoyan") == 2 and kinds.count("word") == 3
    r0 = rows[0]
    assert r0["source_ref"] == "考研错题·11-24"
    assert r0["ext"]["sheet_day"] == DAY
    assert rows[2]["source_ref"] == "英语单词·11-24"


def test_summary(env):
    s = er.summary()
    assert s["kaoyan"] == 2 and s["words"] == 3
    assert s["kaoyan_done"] == 0 and s["words_done"] == 0
    assert s["available"] is True


def test_matches(env):
    assert er.matches("wimp")
    assert er.matches("comic")
    assert er.matches("初估轴径按扭转强度")
    assert not er.matches("zzzz-not-a-word")


def test_mark_done_word(env):
    res = er.mark_done("comic")
    assert res["ok"] is True and res["already"] is False
    text = env["sheet"].read_text(encoding="utf-8")
    assert "- [x] **comic**" in text
    # 其它行原样
    assert "- [ ] **wimp**" in text
    assert "- [ ] **【考研·机械】" in text


def test_mark_done_is_idempotent(env):
    er.mark_done("comic")
    again = er.mark_done("comic")
    assert again["ok"] is True and again["already"] is True
    text = env["sheet"].read_text(encoding="utf-8")
    assert text.count("- [x] **comic**") == 1


def test_mark_done_kaoyan(env):
    res = er.mark_done("无穷小是「极限为 0 的变量」不是数")
    assert res["ok"] is True
    text = env["sheet"].read_text(encoding="utf-8")
    assert "- [x] **【考研·数学】无穷小是" in text


def test_mark_done_keeps_inline_content(env):
    """行内除了行首那个复选框，别的字符一个都不能动（可能写着主人的作答）。"""
    text = env["sheet"].read_text(encoding="utf-8")
    line_before = next(l for l in text.splitlines() if "comic" in l)
    er.mark_done("comic")
    line_after = next(l for l in env["sheet"].read_text(encoding="utf-8").splitlines() if "comic" in l)
    assert line_after == line_before.replace("- [ ]", "- [x]", 1)


def test_mark_done_missing(env):
    res = er.mark_done("根本不存在的条目")
    assert res["ok"] is False and res["reason"] == "not_in_sheet"


def test_tex2plain_basics():
    assert er.tex2plain(r"$d\ge A_0\sqrt[3]{P/n}$") == "d≥ A_0∛(P/n)"
    assert er.tex2plain(r"$M_e=\sqrt{M^2+(\alpha T)^2}$") == "M_e=√(M^2+(α T)^2)"
    # \left 必须先剥，否则会被 \le 吃成 ≤ft
    assert "≤ft" not in er.tex2plain(r"$\left(\dfrac{C}{P}\right)^{\varepsilon}$")
    assert er.tex2plain("纯中文，没有公式") == "纯中文，没有公式"


def test_items_show_plain_tex_but_keep_raw(env):
    """面板上给降级后的题面（能读），raw 里保留原文（要精确复制时用）。"""
    rows = [r for r in er.items() if r["kind"] == "kaoyan"]
    assert rows, "示例单子里应该有考研条目"
    assert "\\ge" not in rows[0]["concept"]
    assert "\\ge" in rows[0]["raw"] or "\\" in rows[0]["raw"]


def test_mark_done_matches_after_tex_plain(env):
    """前端拿到的是降级题面，回打勾必须还能命中原始行（两边都过 tex2plain 再比）。"""
    rows = [r for r in er.items() if r["kind"] == "kaoyan"]
    res = er.mark_done(rows[0]["concept"])
    assert res["ok"] is True, res


# ---------------------------------------------------------------- 「没记住」✗
def test_mark_wrong_writes_cross(env):
    res = er.mark_wrong("comic")
    assert res["ok"] is True and res["already"] is False and res["wrong"] is True
    line = next(l for l in env["sheet"].read_text(encoding="utf-8").splitlines() if "comic" in l)
    assert line.startswith("- [ ]"), "打 ✗ 不能变成打勾"
    assert "❌" in line


def test_mark_wrong_is_idempotent(env):
    er.mark_wrong("comic")
    again = er.mark_wrong("comic")
    assert again["ok"] is True and again["already"] is True
    text = env["sheet"].read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if "comic" in l)
    assert line.count("❌") == 1


def test_mark_wrong_after_done_reverts_tick(env):
    """先误点 ✓ 再点 ✗：勾要退回去，但只留一个 ❌。"""
    er.mark_done("comic")
    er.mark_wrong("comic")
    line = next(l for l in env["sheet"].read_text(encoding="utf-8").splitlines() if "comic" in l)
    assert line.startswith("- [ ]")
    assert "❌" in line


def test_mark_wrong_missing(env):
    res = er.mark_wrong("根本没有的条目")
    assert res["ok"] is False and res["reason"] == "not_in_sheet"


def test_kaoyan_answer_read_from_book(env, tmp_path, monkeypatch):
    """错题本第 5 段「答案：…」要能出现在 items 里（主人自己补答案的位）。"""
    book = tmp_path / "vault" / "考研" / "错题本.md"
    book.parent.mkdir(parents=True)
    book.write_text(
        "# 考研 · 错题本\n\n"
        "- 2026-11-23 ｜ 机械 ｜ 初估轴径按扭转强度 ｜ 选错 ｜ 答案：用扭转强度初估、弯扭合成校核\n"
        "- 2026-11-20 ｜ 数学 ｜ 无穷小不是数 ｜ 概念混淆\n",
        encoding="utf-8")
    monkeypatch.setattr(er, "KAOYAN_BOOK", book)
    rows = [r for r in er.items() if r["kind"] == "kaoyan"]
    hit = next((r for r in rows if "初估轴径" in r["concept"]), None)
    assert hit is not None
    assert "扭转强度初估" in hit["answer"]


def test_no_ext_section(env):
    p = env["sheet"]
    p.write_text("# 空单子\n\n## 🔁 今日复习\n<!-- review:start -->\n<!-- review:end -->\n", encoding="utf-8")
    assert er.items() == []
    assert er.summary()["available"] is False

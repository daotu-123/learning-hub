# -*- coding: utf-8 -*-
"""错题复测读取/结算的离线回归（2026-11-25）。

全部走 tmp_path，**绝不碰真的 vault / 错题池**：三个路径在 fixture 里
monkeypatch 到临时目录，跑完连同 POOL_DOC 一起消失。
"""
import json
from pathlib import Path

import pytest

from hub import retest_reader as rr

DAY = "2026-11-24"
TODAY = "2026-11-25"

SHEET = """# 🧾 2026-11-24 总结 & 复习

## 📝 今日总结（主人手填）
<!-- summary:start -->
- 1、机械性能包括：硬度，强度
<!-- summary:end -->

## 🔁 今日复习
<!-- review:start -->

### 📌 错题复测（答案写在 `：` 后面）

- [ ] **【错题复测】轴承代号 00、01、02、03 各代表多大内径？6206 的内径是多少毫米？**（连续答对 0/3 · 完成得 5 分）：
- [x] **【错题复测】原装开式 6205、箱内齿轮油飞溅润滑，能直接用 6205-2RS 替吗？为什么？**（连续答对 1/3 · 完成得 5 分）：不能，润滑脂冲不掉
- [ ] **【错题复测】气动三联件是哪三件、各解决什么问题？哪一件不属于三联件？**（连续答对 0/3 · 完成得 5 分）：

### ✍️ 知识点挖空（就业）

- ☐ 1. 机械性能包括：＿＿＿＿

<!-- review:end -->
"""

POOL = {
    "items": [
        {"concept": "轴承代号规则", "question": "轴承代号 00、01、02、03 各代表多大内径？6206 的内径是多少毫米？",
         "source": "每日题组2026-11-01·Q1", "added": "2026-11-01", "times_wrong": 2,
         "streak": 0, "next_due": "2026-11-20", "status": "active",
         "last_wrong_day": "2026-11-01", "history": ["2026-11-01 入池：未作答"]},
        {"concept": "密封方式", "question": "原装开式 6205、箱内齿轮油飞溅润滑，能直接用 6205-2RS 替吗？为什么？",
         "source": "每日题组2026-11-01·Q2", "added": "2026-11-01", "times_wrong": 1,
         "streak": 1, "next_due": "2026-11-20", "status": "active",
         "last_wrong_day": "2026-11-02", "history": ["2026-11-02 入池：结论偏"]},
        {"concept": "气动三联件", "question": "气动三联件是哪三件、各解决什么问题？哪一件不属于三联件？",
         "source": "每日题组2026-11-01·Q3", "added": "2026-11-01", "times_wrong": 3,
         "streak": 2, "next_due": "2026-11-20", "status": "active",
         "last_wrong_day": "2026-11-03", "history": []},
    ]
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    """三个路径全指临时目录；顺手造一份 11-24 的复习单和一个错题池。"""
    sheet_root = tmp_path / "vault" / "总结&复习"
    month = sheet_root / "26年11月"
    month.mkdir(parents=True)
    (month / (DAY + ".md")).write_text(SHEET, encoding="utf-8")

    pool = tmp_path / "mistake_concepts.json"
    pool.write_text(json.dumps(POOL, ensure_ascii=False, indent=1), encoding="utf-8")

    doc_dir = tmp_path / "vault" / "求职"
    doc_dir.mkdir(parents=True)
    doc = doc_dir / "错题知识点.md"

    monkeypatch.setattr(rr, "SHEET_ROOT", sheet_root)
    monkeypatch.setattr(rr, "POOL_JSON", pool)
    monkeypatch.setattr(rr, "POOL_DOC", doc)
    monkeypatch.setattr(rr, "_today", lambda: TODAY)
    return {"sheet_root": sheet_root, "month": month, "pool": pool, "doc": doc}


def _sheet(env) -> Path:
    return env["month"] / (DAY + ".md")


def _pool(env):
    return json.loads(env["pool"].read_text(encoding="utf-8"))


# ---------------------------------------------------------------- 解析
def test_parse_three_retests(env):
    rows = rr.parse_retests(SHEET)
    assert len(rows) == 3
    assert rows[0]["question"].startswith("轴承代号 00")
    assert rows[0]["checked"] is False
    assert rows[0]["streak"] == 0
    assert rows[1]["checked"] is True
    assert rows[1]["streak"] == 1
    assert "润滑脂冲不掉" in rows[1]["answer"]


def test_parse_stops_at_next_heading(env):
    """「知识点挖空」段里的 ☐ 条目不能被当成复测项。"""
    rows = rr.parse_retests(SHEET)
    assert all("机械性能包括" not in r["question"] for r in rows)


def test_falls_back_to_latest_sheet(env):
    """今天（11-25）没有单子 → 往前找到 11-24 那份。"""
    day, rows = rr._rows_with_day()
    assert day == DAY
    assert len(rows) == 3
    assert rr.available() is True


def test_no_sheet_means_unavailable(env, monkeypatch):
    monkeypatch.setattr(rr, "SHEET_ROOT", Path(env["sheet_root"]) / "空目录")
    assert rr.available() is False
    assert rr.items() == []


# ---------------------------------------------------------------- 清单
def test_items_shape_and_settled(env):
    rows = rr.items()
    assert len(rows) == 3
    r0 = rows[0]
    assert r0["kind"] == "retest"
    assert r0["source_ref"] == "错题复测·11-24"
    assert r0["retest"]["sheet_day"] == DAY
    # 错题池 last_retest_day 还没到 11-24 → 未结算
    assert r0["retest"]["settled"] is False
    assert r0["retest"]["in_pool"] is True
    assert r0["retest"]["streak"] == 0
    # 第 3 条池里 streak=2
    assert rows[2]["retest"]["streak"] == 2


def test_summary_counts(env):
    s = rr.summary()
    assert s["total"] == 3 and s["pending"] == 3 and s["done"] == 0
    assert s["day"] == DAY


def test_matches(env):
    assert rr.matches("轴承代号 00、01、02、03 各代表多大内径？6206 的内径是多少毫米？")
    assert not rr.matches("一条压根不存在的复查条目")


# ---------------------------------------------------------------- 结算
def test_advance_correct(env):
    q = "轴承代号 00、01、02、03 各代表多大内径？6206 的内径是多少毫米？"
    res = rr.advance(q)
    assert res["ok"] is True and res["already"] is False
    assert res["source"] == "retest"
    assert res["item"]["retest"]["streak"] == 1
    assert res["item"]["next_review"] == "2026-12-02"     # 结算日 + 7

    it = next(x for x in _pool(env)["items"] if x["question"].startswith("轴承代号"))
    assert it["streak"] == 1
    assert it["last_retest_day"] == TODAY
    assert it["next_due"] == "2026-12-02"
    assert any("中枢复测答对（1/3）" in h for h in it["history"])


def test_advance_writes_sheet_line(env):
    q = "轴承代号 00、01、02、03 各代表多大内径？6206 的内径是多少毫米？"
    rr.advance(q)
    text = _sheet(env).read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if "轴承代号 00" in l)
    assert line.startswith("- [x]"), line
    assert "连续答对 1/3" in line


def test_advance_idempotent_same_day(env):
    q = "轴承代号 00、01、02、03 各代表多大内径？6206 的内径是多少毫米？"
    rr.advance(q)
    again = rr.advance(q)
    assert again["ok"] is True and again["already"] is True
    it = next(x for x in _pool(env)["items"] if x["question"].startswith("轴承代号"))
    assert it["streak"] == 1, "同日重复点不该再 +1"


def test_advance_wrong_resets_streak(env):
    q = "气动三联件是哪三件、各解决什么问题？哪一件不属于三联件？"
    res = rr.advance(q, correct=False)
    assert res["ok"] is True
    it = next(x for x in _pool(env)["items"] if x["question"].startswith("气动三联件"))
    assert it["streak"] == 0
    assert it["times_wrong"] == 4
    assert it["next_due"] == "2026-11-28"                 # 结算日 + 3
    assert res["item"]["retest"]["streak"] == 0


def test_advance_graduates_on_third_hit(env):
    q = "气动三联件是哪三件、各解决什么问题？哪一件不属于三联件？"
    res = rr.advance(q)                                   # 池里 streak=2 → 3
    assert res["graduated"] is True
    it = next(x for x in _pool(env)["items"] if x["question"].startswith("气动三联件"))
    assert it["status"] == "mastered"
    assert it["graduated"] == TODAY
    assert "已毕业" in _sheet(env).read_text(encoding="utf-8")


def test_advance_missing_sheet_entry(env):
    res = rr.advance("根本没有这条复测")
    assert res["ok"] is False and res["reason"] == "not_in_sheet"


def test_source_ref_points_to_sheet_day(env):
    """隔夜补做：结算日 11-25，但「出自」该标 11-24 那份单子。"""
    q = "轴承代号 00、01、02、03 各代表多大内径？6206 的内径是多少毫米？"
    res = rr.advance(q)
    assert res["item"]["source_ref"] == "错题复测·11-24"
    assert res["item"]["next_review"] == "2026-12-02"     # 间隔按结算日算


def test_advance_not_in_pool(env, monkeypatch):
    """文档里有、错题池里没有 → 不猜，明确回报。"""
    patched = {"items": []}
    monkeypatch.setattr(rr, "load_pool", lambda: patched)
    res = rr.advance("轴承代号 00、01、02、03 各代表多大内径？6206 的内径是多少毫米？")
    assert res["ok"] is False and res["reason"] == "not_in_pool"
    # 文档一个字节没动
    assert "- [x] **【错题复测】轴承代号" not in _sheet(env).read_text(encoding="utf-8")


def test_advance_backs_up_pool(env, tmp_path, monkeypatch):
    """写池之前必须留一份备份。"""
    data_dir = tmp_path / "hubdata"
    data_dir.mkdir()
    import config
    monkeypatch.setattr(config, "DATA_DIR", data_dir)
    rr.advance("轴承代号 00、01、02、03 各代表多大内径？6206 的内径是多少毫米？")
    backups = list((data_dir / "backups").glob("retest-*/mistake_concepts.json"))
    assert len(backups) == 1


def test_sheet_line_endings_preserved(env):
    """CRLF 的单子改完还得是 CRLF（Obsidian 在 Windows 上就是这格式）。"""
    p = _sheet(env)
    p.write_bytes(SHEET.replace("\n", "\r\n").encode("utf-8"))
    rr.advance("轴承代号 00、01、02、03 各代表多大内径？6206 的内径是多少毫米？")
    raw = p.read_bytes()
    assert b"\r\n" in raw and raw.count(b"\r\n") > raw.count(b"\n") - raw.count(b"\r\n") - 1
    text = raw.decode("utf-8")
    assert "连续答对 1/3" in text

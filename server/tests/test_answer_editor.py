# -*- coding: utf-8 -*-
"""答案的修正与补充（2026-11-27）。

锁三件事：知识点本的「题干保留、只换答案」、考研错题本的第 5 段，
以及——最容易翻车的那条——**中枢拿到的是降级后的题面（\\to → →），
必须两边都过 tex2plain 才能匹配到原文**。
"""
import json
from pathlib import Path

import pytest

import config
from hub import answer_editor as ae
from hub import extra_reader as er
from hub import knowledge_reader as kr
from hub import retest_reader as rr
from hub import writer as wr

BOOK = {
    "version": 1,
    "items": [
        {"text": "机械性能包括：硬度，强度，塑性，韧性，抗疲劳性", "status": "open",
         "reviews": 1, "first": "2026-11-23", "last": "2026-11-24", "due": "2026-11-25"},
        {"text": "深沟球接触角为：0° | 角接触球轴承为：15°", "status": "open",
         "reviews": 0, "first": "2026-11-24", "due": "2026-11-25"},
    ],
}

KY = """# 考研 · 错题本

- 2026-11-24 ｜ 数学 ｜ $\\lim\\limits_{x\\to0}\\dfrac{1-\\cos x}{x\\sin x}=\\dfrac{1}{2}$：分子… ｜ 未作答
- 2026-11-20 ｜ 机械 ｜ 杆长条件不满足时只能双摇杆 ｜ 误以为要看机架
"""

POOL = {
    "items": [
        {"concept": "轴承内径代号：00→10、01→12", "question": "轴承代号 00、01 各代表多大内径？",
         "status": "active", "streak": 0, "next_due": "2026-11-25"},
    ]
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    book = tmp_path / "面经" / "知识点本.json"
    book.parent.mkdir(parents=True)
    book.write_text(json.dumps(BOOK, ensure_ascii=False, indent=1), encoding="utf-8")
    ky = tmp_path / "考研" / "错题本.md"
    ky.parent.mkdir(parents=True)
    ky.write_text(KY, encoding="utf-8")
    pool = tmp_path / "mistake_concepts.json"
    pool.write_text(json.dumps(POOL, ensure_ascii=False), encoding="utf-8")

    monkeypatch.setattr(kr, "BOOK_JSON", book)
    monkeypatch.setattr(ae, "KAOYAN_BOOK", lambda: ky)
    monkeypatch.setattr(rr, "POOL_JSON", pool)
    monkeypatch.setattr(rr, "POOL_DOC", tmp_path / "错题知识点.md")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    # writer.BACKUP_ROOT 是模块级常量，光改 config.DATA_DIR 它不会跟着变
    monkeypatch.setattr(wr, "BACKUP_ROOT", tmp_path / "data" / "backups")
    (tmp_path / "data").mkdir()
    return {"book": book, "ky": ky, "pool": pool}


# ---------------------------------------------------------------- 知识点本
def test_kb_answer_replaces_only_answer(env):
    res = ae.set_kb_answer("机械性能包括", "硬度、强度、塑性、韧性、抗疲劳性（五项）")
    assert res["ok"] and not res["already"]
    assert res["text"] == "机械性能包括：硬度、强度、塑性、韧性、抗疲劳性（五项）"
    book = json.loads(env["book"].read_text(encoding="utf-8"))
    assert book["items"][0]["text"] == res["text"]


def test_kb_answer_keeps_pipe_segments(env):
    """多空位题目：题干里的 `|` 分段原样保留，只换整段答案。"""
    ae.set_kb_answer("深沟球接触角为", "0° | 角接触球轴承为：15°、25°、40°")
    book = json.loads(env["book"].read_text(encoding="utf-8"))
    assert book["items"][1]["text"] == "深沟球接触角为：0° | 角接触球轴承为：15°、25°、40°"


def test_kb_full_text(env):
    res = ae.set_kb_answer("机械性能包括", None, "机械性能包括：硬度、强度（只留两项）")
    assert res["ok"]
    book = json.loads(env["book"].read_text(encoding="utf-8"))
    assert book["items"][0]["text"].endswith("（只留两项）")


def test_kb_not_found(env):
    res = ae.set_kb_answer("压根没有这条", "x")
    assert res["ok"] is False and res["reason"] == "not_found"


def test_kb_backup_written(env):
    ae.set_kb_answer("机械性能包括", "新答案")
    bdir = Path(config.DATA_DIR) / "backups"
    assert bdir.exists() and any(bdir.rglob("知识点本.json")), "写前必须留备份"


# ---------------------------------------------------------------- 考研错题
def test_kaoyan_answer_matches_after_tex_plain(env):
    """中枢给的是降级题面（\\to → →），原文是 LaTeX —— 必须仍能命中。"""
    concept = r"lim\limits_{x→0}(1-\cos x)/(x\sin x)=(1)/(2)：分子…"
    res = ae.set_kaoyan_answer(concept, "分子 1-cos x ~ x²/2、分母 x·sin x ~ x² → 1/2")
    assert res["ok"], res
    text = env["ky"].read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if "lim" in l)
    assert "｜ 答案：分子 1-cos x" in line
    assert line.startswith("- 2026-11-24 ｜ 数学 ｜")


def test_kaoyan_answer_idempotent(env):
    concept = r"lim\limits_{x→0}(1-\cos x)/(x\sin x)=(1)/(2)"
    ae.set_kaoyan_answer(concept, "同一个答案")
    again = ae.set_kaoyan_answer(concept, "同一个答案")
    assert again["ok"] and again["already"] is True


def test_kaoyan_answer_not_found(env):
    res = ae.set_kaoyan_answer("这条不在错题本里", "x")
    assert res["ok"] is False and res["reason"] == "not_found"


def test_kaoyan_keeps_first_four_segments(env):
    ae.set_kaoyan_answer("杆长条件不满足时只能双摇杆", "四杆机构判据")
    line = next(l for l in env["ky"].read_text(encoding="utf-8").splitlines() if "杆长条件" in l)
    assert "2026-11-20" in line and "机械" in line and "误以为要看机架" in line
    assert line.rstrip().endswith("答案：四杆机构判据")


# ---------------------------------------------------------------- 错题池
def test_retest_answer(env):
    res = ae.set_retest_answer("轴承代号 00、01 各代表多大内径？", "00→10、01→12")
    assert res["ok"]
    pool = json.loads(env["pool"].read_text(encoding="utf-8"))
    assert pool["items"][0]["concept"] == "00→10、01→12"


# ---------------------------------------------------------------- 统一入口
def test_dispatch_kinds(env):
    assert ae.set_answer("kb", "机械性能包括", "A")["ok"]
    assert ae.set_answer("kaoyan", "杆长条件不满足时只能双摇杆", "B")["ok"]
    assert ae.set_answer("retest", "轴承代号 00、01 各代表多大内径？", "C")["ok"]
    bad = ae.set_answer("nope", "x", "y")
    assert bad["ok"] is False and bad["reason"] == "unknown_kind"

# -*- coding: utf-8 -*-
"""2026-11-28 评审回归：P1-2（匹配器统一 + 多条命中不猜）。

修前三套「取前 16 字」的实现各写各的，读写算法还不一致 ——
`answer_editor` 用保留标点的那种，`extra_reader` 用剥标点的那种，
于是「中枢显示得出来、落盘时找不到」。这里锁住新的唯一口径。
"""
import json

import pytest

import config
from hub import answer_editor as ae
from hub import extra_reader as er
from hub import matching
from hub import writer as wr


# ---------------------------------------------------------------- match_key 本身
@pytest.mark.parametrize("a,b,why", [
    (r"$\lim\limits_{x\to0}\dfrac{1}{2}$：分子", r"lim\limits_{x→0}(1)/(2)", "LaTeX 降级后同签名"),
    ("**初估轴径按扭转强度**", "初估轴径按扭转强度", "markdown 加粗不影响"),
    ("【机械】紧螺栓强度", "紧螺栓强度", "科目标签被剥掉"),
    ("螺栓长度确定：＿＿＿＿", "螺栓长度确定", "挖空符被剥掉"),
])
def test_match_key_normalizes(a, b, why):
    ka = matching.match_key(a, plain=er.tex2plain)
    kb = matching.match_key(b, plain=er.tex2plain)
    assert ka == kb or ka in kb or kb in ka, "%s: %r vs %r" % (why, ka, kb)


def test_match_key_is_fixed_length():
    assert len(matching.match_key("一" * 100)) == matching.SIG_LEN


def test_match_key_strips_punctuation():
    assert matching.match_key("A：B、C（D）") == "ABCD"


# ---------------------------------------------------------------- find_one 三态
def test_find_one_unique():
    items = ["苹果的重量是多少", "梨子的价格是多少"]
    hit, keys = matching.find_one("梨子的价格", items)
    assert hit == "梨子的价格是多少"
    assert len(keys) == 1


def test_find_one_none():
    hit, keys = matching.find_one("完全无关的一道题", ["苹果", "梨子"])
    assert hit is None and keys == []


def test_find_one_ambiguous_returns_all_candidates():
    """两条同前缀时必须返回两条候选，而不是挑第一条。"""
    items = ["螺栓长度确定：按被联件厚度", "螺栓长度确定：按螺母厚度"]
    hit, keys = matching.find_one("螺栓长度确定", items)
    assert hit is None, "多条命中时不许返回某一条"
    assert len(keys) == 2


# ---------------------------------------------------------------- 考研错题本三态
KY = """# 错题本

- 2026-11-24 ｜ 数学 ｜ $\\lim\\limits_{x\\to0}\\dfrac{1-\\cos x}{x\\sin x}=\\dfrac{1}{2}$：分子 ｜ 未作答
- 2026-11-20 ｜ 机械 ｜ 螺栓长度确定：按被联件厚度 ｜ 漏算垫片
- 2026-11-21 ｜ 机械 ｜ 螺栓长度确定：按螺母厚度 ｜ 漏算外露
"""


@pytest.fixture
def ky(tmp_path, monkeypatch):
    p = tmp_path / "考研" / "错题本.md"
    p.parent.mkdir(parents=True)
    p.write_text(KY, encoding="utf-8")
    monkeypatch.setattr(ae, "KAOYAN_BOOK", lambda: p)
    monkeypatch.setattr(wr, "BACKUP_ROOT", tmp_path / "backups")
    return p


def test_kaoyan_unique_write(ky):
    res = ae.set_kaoyan_answer(r"lim\limits_{x→0}(1-\cos x)/(x\sin x)=(1)/(2)", "同除 x² → 1/2")
    assert res["ok"] and not res.get("already")
    line = next(l for l in ky.read_text(encoding="utf-8").splitlines() if "lim" in l)
    assert line.rstrip().endswith("答案：同除 x² → 1/2")


def test_kaoyan_ambiguous_returns_409_material(ky):
    """两条「螺栓长度确定：…」→ 必须 ambiguous，且把两条候选都交出来。"""
    res = ae.set_kaoyan_answer("螺栓长度确定", "新答案")
    assert res["ok"] is False
    assert res["reason"] == "ambiguous"
    assert len(res["candidates"]) == 2
    # 文件必须一个字节都没动
    assert ky.read_text(encoding="utf-8") == KY


def test_kaoyan_ambiguous_does_not_write(ky):
    before = ky.read_bytes()
    ae.set_kaoyan_answer("螺栓长度确定", "新答案")
    assert ky.read_bytes() == before


def test_kaoyan_not_found(ky):
    res = ae.set_kaoyan_answer("这条根本不在本子里", "x")
    assert res["ok"] is False and res["reason"] == "not_found"


def test_kaoyan_idempotent(ky):
    c = r"lim\limits_{x→0}(1-\cos x)/(x\sin x)=(1)/(2)"
    ae.set_kaoyan_answer(c, "同一个")
    again = ae.set_kaoyan_answer(c, "同一个")
    assert again["ok"] and again["already"] is True


def test_kaoyan_preserves_first_four_segments(ky):
    ae.set_kaoyan_answer(r"lim\limits_{x→0}(1-\cos x)/(x\sin x)=(1)/(2)", "答案内容")
    line = next(l for l in ky.read_text(encoding="utf-8").splitlines() if "lim" in l)
    assert line.startswith("- 2026-11-24 ｜ 数学 ｜")
    assert "未作答" in line


def test_kaoyan_crlf_file_stays_crlf(ky):
    """错题本是 CRLF 的（Obsidian on Windows），写回不能把全文件改成 LF。"""
    ky.write_bytes(KY.replace("\n", "\r\n").encode("utf-8"))
    ae.set_kaoyan_answer(r"lim\limits_{x→0}(1-\cos x)/(x\sin x)=(1)/(2)", "答案")
    raw = ky.read_bytes()
    assert b"\r\n" in raw
    assert raw.count(b"\r\n") == raw.count(b"\n"), "出现了裸 LF，换行风格被改坏"


# ---------------------------------------------------------------- router 的 409
def test_answer_endpoint_returns_409_on_ambiguous(ky, monkeypatch):
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app)
    r = c.post("/api/hub/answer",
               json={"kind": "kaoyan", "concept": "螺栓长度确定", "answer": "x"},
               headers={"X-Token": "test-token-for-pytest-only"})
    assert r.status_code == 409, r.text

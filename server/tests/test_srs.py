# -*- coding: utf-8 -*-
"""`hub/srs.py` —— 复习排程核心算法（2026-11-28 评审 Batch 3）。

评审原话：「`srs.py`（FSRS 核心算法）**零直接测试**」。
这是全系统最「不可肉眼验证」的一段：它决定每个知识点下次什么时候再出现，
错了不会报错，只会让人在错误的时间复习。所以这里把模型说明里的每条规则
都钉成断言，包括边界与封顶。

模型（见 srs.py 顶部）：
    ✅ D ← max(1, D−0.6)；S ← max(1, S+0.6, S×ease)，ease = 2.2−0.12×D
    ❌ D ← min(10, D+0.8)；S ← max(1, S×0.4)
    间隔取 round(S)，封顶 30、下限 1
"""
import datetime

import pytest

from hub import srs


# ---------------------------------------------------------------- state_of
def test_state_of_defaults():
    """新条目没有 S/D → S=0，D=5（模型里的初始难度）。"""
    s, d = srs.state_of({})
    assert (s, d) == (0.0, 5.0)


def test_state_of_garbage_values():
    s, d = srs.state_of({"stability": "abc", "difficulty": None})
    assert s == 0.0 and d == 5.0


def test_state_of_keeps_valid():
    s, d = srs.state_of({"stability": 7.5, "difficulty": 3.0})
    assert (s, d) == (7.5, 3.0)


def test_state_of_difficulty_floor():
    """difficulty<=0 视为没设过 → 回到 5。"""
    _s, d = srs.state_of({"difficulty": 0})
    assert d == 5.0


# ---------------------------------------------------------------- interval_of
@pytest.mark.parametrize("item,expect", [
    ({"interval_days": 12}, 12),
    ({"stability": 4.4}, 4),              # 无 interval → 由 S 反推
    ({"reviews": 0}, 1),                  # 都没有 → reviews 阶梯
    ({"reviews": 1}, 3),
    ({"reviews": 2}, 7),
    ({"reviews": 3}, 15),
    ({"reviews": 9}, 30),
    ({}, 1),                              # 全空 → 下限 1
])
def test_interval_of(item, expect):
    assert srs.interval_of(item) == expect


def test_interval_of_never_below_one():
    assert srs.interval_of({"interval_days": 0, "stability": 0, "reviews": 0}) == 1


# ---------------------------------------------------------------- due_of
def test_due_of_prefers_due():
    assert srs.due_of({"due": "2026-12-01T10:00:00", "next_review": "2026-11-01"}) == "2026-12-01"


def test_due_of_falls_back():
    assert srs.due_of({"next_review": "2026-11-05"}) == "2026-11-05"


def test_due_of_empty():
    assert srs.due_of({}) == ""


# ---------------------------------------------------------------- schedule_after：答对
def test_first_correct_sets_stability_one():
    """第一次答对：S 从 0 起 → 1.0（不是 0×ease=0）。"""
    it = srs.schedule_after({}, True, "2026-11-28")
    assert it["stability"] == 1.0
    assert it["interval_days"] == 1
    assert it["due"] == "2026-11-29"
    assert it["reviews"] == 1 and it["reps"] == 1


def test_difficulty_decreases_on_correct():
    it = srs.schedule_after({"difficulty": 5.0, "stability": 3.0, "reps": 1}, True, "2026-11-28")
    assert it["difficulty"] == pytest.approx(4.4)


def test_difficulty_floor_is_one():
    it = srs.schedule_after({"difficulty": 1.2, "stability": 3.0, "reps": 2}, True, "2026-11-28")
    assert it["difficulty"] == 1.0, "难度不能低于 1"


def test_stability_grows_with_ease():
    """S 取 max(S+0.6, S×ease) —— 两者都要算对。"""
    # D=5 → D 先降到 4.4；ease = 2.2 − 0.12×4.4 = 1.672
    it = srs.schedule_after({"difficulty": 5.0, "stability": 3.0, "reps": 2}, True, "2026-11-28")
    expect = max(3.0 + 0.6, 3.0 * (2.2 - 0.12 * 4.4))
    assert it["stability"] == pytest.approx(round(expect, 2))


def test_stability_capped_at_max():
    it = srs.schedule_after({"difficulty": 1.0, "stability": 29.0, "reps": 9}, True, "2026-11-28")
    assert it["stability"] == srs.MAX_INTERVAL == 30.0
    assert it["interval_days"] == 30


def test_ease_has_floor():
    """ease 最低 1.05（D 极大时不能退化成不增长）。"""
    it = srs.schedule_after({"difficulty": 10.0, "stability": 2.0, "reps": 5}, True, "2026-11-28")
    assert it["stability"] >= 2.0


# ---------------------------------------------------------------- schedule_after：答错
def test_wrong_resets_reps_and_bumps_difficulty():
    it = srs.schedule_after({"difficulty": 5.0, "stability": 8.0, "reps": 4, "lapses": 1},
                            False, "2026-11-28")
    assert it["reps"] == 0
    assert it["reviews"] == 0
    assert it["lapses"] == 2
    assert it["difficulty"] == pytest.approx(5.8)


def test_wrong_shrinks_stability_to_40_percent():
    it = srs.schedule_after({"difficulty": 5.0, "stability": 10.0, "reps": 3}, False, "2026-11-28")
    assert it["stability"] == pytest.approx(4.0)
    assert it["interval_days"] == 4


def test_wrong_from_zero_stability_stays_at_min():
    it = srs.schedule_after({}, False, "2026-11-28")
    assert it["stability"] == srs.MIN_INTERVAL == 1.0
    assert it["interval_days"] == 1
    assert it["due"] == "2026-11-29"


def test_wrong_difficulty_capped_at_ten():
    it = srs.schedule_after({"difficulty": 9.5, "stability": 3.0}, False, "2026-11-28")
    assert it["difficulty"] == 10.0


# ---------------------------------------------------------------- 写回字段与日期
def test_due_uses_given_day_not_today():
    """due 必须从传入的 day 推，不能用 date.today() —— 否则回填历史会全错。"""
    it = srs.schedule_after({"difficulty": 5.0, "stability": 5.0, "reps": 2}, True, "2026-01-10")
    assert it["last_review"] == "2026-01-10"
    assert it["due"] > "2026-01-10"


def test_bad_day_falls_back_to_today():
    it = srs.schedule_after({}, True, "not-a-date")
    assert it["due"] >= datetime.date.today().isoformat()


def test_schedule_is_idempotent_on_shape():
    """连打两次不炸，字段始终齐全（真实链路里会重复点）。"""
    it = {}
    for _ in range(3):
        it = srs.schedule_after(it, True, "2026-11-28")
    for k in ("stability", "difficulty", "interval_days", "reps", "reviews", "due",
              "last", "last_review"):
        assert k in it


def test_reps_wins_over_stale_reviews():
    """有 reps 时以它为准（reviews 可能是旧字段）。"""
    it = srs.schedule_after({"reps": 0, "reviews": 5, "stability": 2.0}, True, "2026-11-28")
    assert it["reps"] == 1
    assert it["reviews"] == 6

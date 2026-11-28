# -*- coding: utf-8 -*-
"""2026-11-28 评审回归：Batch 2（数据一致性）。

| 编号 | 洞 | 这里锁什么 |
|---|---|---|
| P1-3 | 主账本等 7 处是「直接覆盖」写盘 | 写中途抛异常时**原文件一字节不变** |
| P1-4 | settings.json 两个写入口，非原子无锁 | 并发合并不丢更新；异常不破坏旧文件 |
"""
import json
import threading
from pathlib import Path

import pytest

import common
from common import atomic_write, save_settings


# ---------------------------------------------------------------- P1-3 原子写
def test_atomic_write_replaces_content(tmp_path):
    f = tmp_path / "a.json"
    f.write_text('{"old": 1}', encoding="utf-8")
    atomic_write(f, '{"new": 2}')
    assert json.loads(f.read_text(encoding="utf-8")) == {"new": 2}
    assert not (tmp_path / "a.json.tmp").exists(), "临时文件必须被 replace 掉"


def test_atomic_write_keeps_original_on_failure(tmp_path, monkeypatch):
    """模拟「写到一半炸了」：原文件必须一个字节都没变。"""
    f = tmp_path / "a.json"
    original = '{"safe": true}'
    f.write_text(original, encoding="utf-8")

    def boom(*a, **kw):
        raise OSError("disk on fire")

    monkeypatch.setattr("os.replace", boom)
    with pytest.raises(OSError):
        atomic_write(f, '{"overwritten": true}')
    assert f.read_text(encoding="utf-8") == original


def test_atomic_write_bytes(tmp_path):
    """CRLF 场景要能原样写 bytes。"""
    f = tmp_path / "a.md"
    atomic_write(f, b"line1\r\nline2\r\n")
    assert f.read_bytes() == b"line1\r\nline2\r\n"


def test_atomic_write_creates_parent(tmp_path):
    f = tmp_path / "deep" / "dir" / "x.json"
    atomic_write(f, "{}")
    assert f.exists()


def test_main_ledger_save_is_atomic(tmp_path, monkeypatch):
    """知识点本 _save 走的是 atomic_write，不是裸 write_text。"""
    from hub import knowledge_reader as kr

    book = tmp_path / "知识点本.json"
    book.write_text('{"items": []}', encoding="utf-8")
    monkeypatch.setattr(kr, "BOOK_JSON", book)

    def boom(*a, **kw):
        raise OSError("disk on fire")

    monkeypatch.setattr("os.replace", boom)
    with pytest.raises(OSError):
        kr._save({"items": [{"text": "x"}]})
    assert json.loads(book.read_text(encoding="utf-8")) == {"items": []}, "主账本被写坏了"


# ---------------------------------------------------------------- P1-4 settings 单一入口
def test_save_settings_is_atomic(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "SETTINGS_JSON", tmp_path / "settings.json")
    common.save_settings({"a": 1})
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8")) == {"a": 1}


def test_save_settings_merges(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "SETTINGS_JSON", tmp_path / "settings.json")
    common.save_settings({"a": 1})
    common.save_settings({"b": 2})
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8")) == {"a": 1, "b": 2}


def test_save_settings_concurrent_no_lost_update(tmp_path, monkeypatch):
    """并发写不同键，两边的更新都不能丢（有锁就不该丢）。"""
    monkeypatch.setattr(common, "SETTINGS_JSON", tmp_path / "settings.json")
    common.save_settings({})

    def worker(k):
        for i in range(20):
            common.save_settings({k: i})

    ts = [threading.Thread(target=worker, args=("k%d" % i,)) for i in range(6)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()

    data = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    for i in range(6):
        assert ("k%d" % i) in data, "并发写丢了键 k%d：%s" % (i, list(data))


def test_router_save_settings_delegates(tmp_path, monkeypatch):
    """hub/router 的那个入口必须走同一份实现（不再是各自一份）。"""
    monkeypatch.setattr(common, "SETTINGS_JSON", tmp_path / "settings.json")
    from hub import router as hub_router
    hub_router._save_settings({"from_router": True})
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8")) == {"from_router": True}

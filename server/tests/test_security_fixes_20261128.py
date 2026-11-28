# -*- coding: utf-8 -*-
"""2026-11-28 评审回归：Batch 1（安全三件套）。

锁三件事，每条都对应报告里一个可复现的洞：

| 编号 | 洞 | 这里锁什么 |
|---|---|---|
| P0-1 | `/app//<绝对路径>` 丢 root → 未授权任意文件读取 | `safe_join` 拒绝绝对路径/穿越/盘符；三条路由都接上 |
| P0-2 | 公网模式下 `/api/auth/token` 把共享令牌交给公网 | 隧道回源（127.0.0.1）但策略不豁免时 → 403 |
| P1-1 | 限流注册在鉴权内层 → 未鉴权流量完全不限流 | 连打超出桶容量必须出现 429 |
"""
import pytest
from fastapi.testclient import TestClient

import main
from common import UnsafePath, safe_join


# ---------------------------------------------------------------- P0-1 safe_join
@pytest.mark.parametrize("bad", [
    "/etc/passwd",                    # 绝对路径（Windows 上会丢 root）
    "//agent/learning-hub/README.md",  # 双斜杠 → 同上
    "\\Windows\\win.ini",             # 反斜杠开头
    "C:\\Windows\\win.ini",           # 盘符
    "../config.py",                   # 相对穿越
    "assets/../../config.py",         # 中间穿越
    "a/../../b",                      # 混合
    "",                               # 空
    "/",                              # 只有分隔符
    "./",                             # 只有点
])
def test_safe_join_rejects_escape(tmp_path, bad):
    with pytest.raises(UnsafePath):
        safe_join(tmp_path, bad)


@pytest.mark.parametrize("good", [
    "index.html",
    "assets/index-abc.js",
    "a/b/c.png",
    "./a/b.txt",
    "a\\b.txt",                       # 反斜杠在内层是合法的分隔符写法
])
def test_safe_join_accepts_normal(tmp_path, good):
    p = safe_join(tmp_path, good)
    assert p.is_relative_to(tmp_path.resolve())
    assert ".." not in p.parts


def test_safe_join_blocks_symlink_escape(tmp_path):
    """符号链接指到 root 外也要拦（resolve 之后比对）。"""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("x", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    link = root / "escape"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("当前环境不支持创建符号链接")
    with pytest.raises(UnsafePath):
        safe_join(root, "escape/secret.txt")


# ---------------------------------------------------------------- P0-1 三条路由
@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.mark.parametrize("path", [
    "/app//agent/learning-hub/README.md",
    "/app/C:/Windows/win.ini",
    "/app/../config.py",
    "/app/assets/../../config.py",
    "/hub//agent/learning-hub/README.md",
    "/hub/../main.py",
])
def test_static_routes_block_absolute_and_traversal(client, path):
    """静态路由不走鉴权 —— 所以必须自己挡住，不能靠 401。"""
    r = client.get(path, headers={"X-Token": "test-token-for-pytest-only"})
    assert r.status_code in (400, 404), "%s 应被拒，实际 %s" % (path, r.status_code)
    assert b"root:" not in r.content and b"auth_token" not in r.content


def test_static_normal_asset_still_works(client):
    """正常资源不能因为加固而 404。"""
    r = client.get("/app/index.html")
    assert r.status_code == 200
    assert b"<" in r.content


@pytest.mark.parametrize("path", [
    "/img//agent/learning-hub/README.md",
    "/img/../config.py",
    "/img/C:/Windows/win.ini",
])
def test_media_img_blocks_escape(client, path):
    r = client.get(path, headers={"X-Token": "test-token-for-pytest-only"})
    assert r.status_code in (400, 404)


# ---------------------------------------------------------------- P0-2 令牌端点
def test_token_endpoint_denied_when_public_mode(monkeypatch):
    """公网模式下，隧道从 127.0.0.1 回源 —— 也绝不能发令牌。"""
    monkeypatch.setattr(main, "_loopback_exempt", lambda host: False)
    c = TestClient(main.app)
    r = c.get("/api/auth/token")          # 来源是 testclient，非回环
    assert r.status_code == 403, r.text
    assert "token" not in r.json()


def test_token_endpoint_allowed_for_loopback_in_local_mode(monkeypatch):
    """本机模式（默认）下桌面端照旧能读到令牌。"""
    monkeypatch.setattr(main, "_loopback_exempt", lambda host: True)
    c = TestClient(main.app)
    r = c.get("/api/auth/token")
    assert r.status_code == 200
    assert r.json().get("token")


# ---------------------------------------------------------------- P1-1 限流在最外层
def test_unauthenticated_traffic_gets_rate_limited():
    """限流必须跑在鉴权外层：无令牌连打也要先撞 429。

    修复前实测 140 次全是 401、0 个 429 —— 未认证扫描不消耗任何额度。
    """
    import ratelimit
    ratelimit.LIMITER.reset()
    c = TestClient(main.app)
    codes = [c.get("/api/hub/overview").status_code for _ in range(400)]
    assert 429 in codes, "限流没在鉴权外层生效：%s" % {x: codes.count(x) for x in set(codes)}
    # 而且 401 仍然会出现（没把正常鉴权挡掉）
    assert 401 in codes


def test_loopback_exempt_still_skips_rate_limit(monkeypatch):
    """本机桌面端不该被自己的轮询限死。"""
    import ratelimit
    ratelimit.LIMITER.reset()
    monkeypatch.setattr(main, "_loopback_exempt", lambda host: True)
    c = TestClient(main.app)
    codes = [c.get("/api/hub/overview").status_code for _ in range(200)]
    assert 429 not in codes

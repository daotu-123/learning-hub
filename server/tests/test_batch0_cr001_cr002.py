# -*- coding: utf-8 -*-
"""Batch 0 回归：CR-001（登录退避）与 CR-002（CORS 预检）。

两条都是「公网模式下才炸、本机永远测不出来」的类型，
所以必须**显式把环境打成公网/跨源**再断言 —— 上一轮 `test_cors.py`
就是自带令牌跑通的，把 401 的洞盖住了。
"""
import pytest
from fastapi.testclient import TestClient

import main
import publicmode
from ratelimit import LIMITER


@pytest.fixture(autouse=True)
def _clean_limiter():
    LIMITER.reset()
    yield
    LIMITER.reset()


# ---------------------------------------------------------------- CR-002
def test_preflight_without_token_is_not_401():
    """CORS 预检不带凭据，绝不能被鉴权挡成 401。

    修前：`auth_guard` 对 `/api/*` 一律要令牌，OPTIONS 也不例外 →
    浏览器拿到 401 → 拒绝发真正的请求 → 跨源接口全挂。
    """
    c = TestClient(main.app)
    r = c.options(
        "/api/hub/overview",
        headers={
            "Origin": "http://example.com",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-token",
        },
    )
    # 核心诉求只有一条：**别被鉴权挡成 401**。
    # 400 是 CORS 白名单里没有这个 Origin（example.com 不在 allow_origins），
    # 属于 CORS 层自己的判断，与鉴权无关 —— 前端同源请求不带 Origin，走不到这里。
    assert r.status_code != 401, "预检被鉴权挡了：%s %s" % (r.status_code, r.text)


def test_preflight_on_media_prefix_without_token():
    """媒体路径同样要放过预检（它也是 /api/ 之外被鉴权覆盖的那类）。"""
    c = TestClient(main.app)
    r = c.options("/img/x.png", headers={
        "Origin": "http://example.com",
        "Access-Control-Request-Method": "GET",
    })
    assert r.status_code != 401, "媒体路径的预检被鉴权挡了：%s" % r.status_code


def test_real_api_still_requires_token():
    """放过 OPTIONS 不能顺带放过真正的请求。"""
    c = TestClient(main.app)
    r = c.get("/api/hub/overview")
    assert r.status_code == 401


# ---------------------------------------------------------------- CR-001
def _login(c: TestClient, user="someone", pwd="whatever"):
    return c.post("/api/auth/login", json={"username": user, "password": pwd})


def test_login_backoff_applies_for_loopback_in_public_mode(monkeypatch):
    """公网模式 + 隧道回源（127.0.0.1）→ **必须**退避。

    修前：`routers/auth.py` 用 `is_loopback(peer)`（事实）判断，公网模式下
    隧道进来的请求全被当成"本机"，无限撞口令、白白烧 Argon2id。
    """
    monkeypatch.setattr(publicmode, "local_bypass_enabled", lambda *a, **k: False)
    c = TestClient(main.app, client=("127.0.0.1", 51234))
    codes = [_login(c).status_code for _ in range(10)]
    assert 429 in codes, "公网模式下回环来源没被退避：%s" % codes


def test_login_backoff_skipped_for_loopback_in_local_mode(monkeypatch):
    """本机模式（回环豁免生效）→ 不该把主人自己锁在门外。"""
    monkeypatch.setattr(publicmode, "local_bypass_enabled", lambda *a, **k: True)
    c = TestClient(main.app, client=("127.0.0.1", 51234))
    codes = [_login(c).status_code for _ in range(10)]
    assert 429 not in codes, "本机模式不该退避：%s" % codes


def test_login_backoff_applies_for_non_loopback(monkeypatch):
    """非回环（局域网/公网直连）本来就要退避，别被这次改动弄丢。"""
    monkeypatch.setattr(publicmode, "local_bypass_enabled", lambda *a, **k: True)
    c = TestClient(main.app, client=("192.168.1.50", 51234))
    codes = [_login(c).status_code for _ in range(10)]
    assert 429 in codes, "非回环没退避：%s" % codes

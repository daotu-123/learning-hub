# -*- coding: utf-8 -*-
"""静态页与静态资源（M1b-2 从 main.py 拆出）。

路由（注册顺序敏感，勿调）：
    GET /hub              旧版学习中枢入口页
    GET /server.js        旧页公共模块
    GET /hub/{path:path}  旧页静态资源
    GET /app              新版单 App SPA 入口
    GET /app/{path:path}  SPA 静态资源

`/hub` 必须排在 `/hub/{path:path}` 前、`/app` 必须排在 `/app/{path:path}` 前
（tests/test_routers.py 有断言锁顺序）。
"""
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

from config import HUB_ROOT

router = APIRouter(tags=["static"])


@router.get("/hub/")
def hub_page_slash():
    """`/hub/` 规范化到 `/hub`。

    使用痕迹里 `/hub/` 出现过 404、`/hub` 200：通配路由 `/hub/{path:path}` 把空
    path 接走，去 hub_web 目录下找文件自然找不到。浏览器书签/历史里存了带斜杠的
    地址就是死链。这里显式给 307（保持方法）到规范地址。
    """
    return RedirectResponse(url="/hub", status_code=307)


@router.get("/app")
def app_index_no_slash():
    """`/app` 规范化到 `/app/`——**方向与 /hub 相反，这是被 404 逼出来的**。

    Vite 产物里的资源是相对路径（`./assets/index-xxx.js`）：
      · 页面在 `/app/`  → 解析成 `/app/assets/...`  ✅
      · 页面在 `/app`   → 解析成 `/assets/...`      ❌ 404
    历史日志里 `/app/assets/*` 各 6 次 404 就是这么来的：入口少了尾斜杠。
    所以 SPA 的规范地址必须带斜杠，`/app` 只做跳转。
    """
    return RedirectResponse(url="/app/", status_code=307)


@router.get("/app/")
def app_index():
    """新版单 App 入口（SPA index.html，规范地址带尾斜杠）。"""
    p = APP_DIST / "index.html"
    if not p.exists():
        raise HTTPException(status_code=404, detail="index.html 未构建")
    return FileResponse(str(p))

HUB_WEB = HUB_ROOT / "server" / "hub_web"
if not HUB_WEB.exists() and getattr(sys, "frozen", False):
    # PyInstaller 打包运行时：磁盘路径缺失时回退到包内资源（hub_web 随 --add-data 打入）
    HUB_WEB = Path(sys._MEIPASS) / "hub_web"

APP_DIST = HUB_ROOT / "server" / "web_dist" / "app"
if not APP_DIST.exists() and getattr(sys, "frozen", False):
    APP_DIST = Path(sys._MEIPASS) / "web_dist" / "app"


def _media_of(path: str):
    if path.endswith(".js"):
        return "text/javascript"
    if path.endswith(".css"):
        return "text/css"
    if path.endswith(".html"):
        return "text/html"
    if path.endswith(".json"):
        return "application/json"
    return None


@router.get("/hub")
def hub_page():
    """学习中枢入口页"""
    p = HUB_WEB / "hub.html"
    if not p.exists():
        raise HTTPException(status_code=404, detail="hub.html 未构建")
    return FileResponse(str(p))


@router.get("/server.js")
def server_js():
    """公共服务器模块（学习中枢页引用）"""
    p = HUB_WEB / "server.js"
    if not p.exists():
        raise HTTPException(status_code=404, detail="server.js 未部署")
    return FileResponse(str(p), media_type="application/javascript")


@router.get("/hub/{path:path}")
def hub_assets(path: str):
    """学习中枢静态资源（css/js）"""
    if ".." in path or "\\" in path or ":" in path:
        raise HTTPException(status_code=400, detail="非法路径")
    p = HUB_WEB / path
    if not p.exists() or not p.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(str(p))


@router.get("/app/{path:path}")
def app_assets(path: str):
    """SPA 静态资源（hash 路由，无需服务端回退）"""
    if not path:
        path = "index.html"          # /app/ 与 /app 都落到入口
    if ".." in path or "\\" in path or ":" in path:
        raise HTTPException(status_code=400, detail="非法路径")
    p = APP_DIST / path
    if not p.exists() or not p.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(str(p), media_type=_media_of(path))

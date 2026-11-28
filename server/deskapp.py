# -*- coding: utf-8 -*-
"""学习中枢 · 桌面 App 外壳（2026-11-27）

问题
----
原来用它是「双击桌面图标 → 启动器 vbs 起服务(exe) → 再开浏览器 → 页面上多个标签」，
三个窗口、一个地址栏，还得记住 `127.0.0.1:8637`。主人 2026-11-27 提：
「能不能整成一个软件，就是不依赖网页」。

做法
----
一个进程里两件事：

    ┌──────────────────────────────────────────┐
    │  pywebview 窗口（Edge WebView2 内核）       │
    │      ↓ 指向 http://127.0.0.1:8637/app/    │
    │  uvicorn 后台线程（就是原来的 FastAPI）     │
    └──────────────────────────────────────────┘

窗口关掉 → 后台服务一起退出。用户看到的是一个独立窗口，有标题栏、任务栏图标，
**没有浏览器地址栏、没有标签页**；底层还是同一套前端与接口，所以功能零差异。

为什么不用 Electron：那要多装 150MB+ 的 Chromium，而本机 Win11 自带 WebView2
（实测 `158.0.4370.45`），pywebview 只是把它当控件用，包体只多几 MB。
为什么不用纯原生重写（WinUI/Qt）：整个界面 7800 行 Vue，重写是另一个项目。

用法
----
    python main.py --app              # 源码模式（开发/验证用）
    LearningHubApp.exe                # 打包版（双击桌面图标就是它）

端口被占时不会再起第二个服务：先探 8637，已经在跑就直接连它（多开窗口共享同一个服务）。
"""
from __future__ import annotations

import socket
import sys
import threading
import time

TITLE = "学习中枢"
WIDTH, HEIGHT = 1280, 920          # 兜底值（拿不到屏幕尺寸时用）
MIN_SIZE = (1000, 700)
BG = "#e9f2e3"          # 与前端 body 同色，窗口首帧不会闪白


def _screen_size() -> tuple:
    """主屏物理分辨率（不引 tkinter，直接用 user32）。"""
    try:
        import ctypes
        u = ctypes.windll.user32
        return int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1))
    except Exception:  # noqa: BLE001
        return 0, 0


def fit_window() -> tuple:
    """按屏幕 72% 开窗并限幅。

    2026-11-27 主人屏 2560×1600，写死 1280×920 只占中间一小块，四周全是壁纸；
    改成跟着屏幕走，大屏才用得上。上限 1800×1150 —— 再大就不像「窗口」了。
    """
    sw, sh = _screen_size()
    if sw <= 0 or sh <= 0:
        return WIDTH, HEIGHT
    w = max(MIN_SIZE[0], min(int(sw * 0.72), 1800))
    h = max(MIN_SIZE[1], min(int(sh * 0.72), 1150))
    return w, h


def _port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.3) -> bool:
    try:
        with socket.create_connection((host, port), timeout):
            return True
    except OSError:
        return False


def _wait_port(port: int, seconds: float = 30.0) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if _port_open(port):
            return True
        time.sleep(0.15)
    return False


def run(port: int, host: str = "127.0.0.1") -> int:
    """起窗口。返回 0 = 正常关闭。"""
    import webview

    server = None
    own_server = False

    if _port_open(port):
        # 已经有一份服务在跑（比如启动器起的 exe）——直接连，不再开第二个
        pass
    else:
        try:
            import uvicorn
            import main as hub_main
        except Exception as exc:  # noqa: BLE001
            print("服务模块加载失败：%s" % exc, file=sys.stderr)
            return 2
        try:
            cfg = uvicorn.Config(hub_main.app, host=host, port=port,
                                 log_level="warning", access_log=False)
            server = uvicorn.Server(cfg)
            threading.Thread(target=server.run, daemon=True, name="uvicorn").start()
            own_server = True
        except Exception as exc:  # noqa: BLE001
            print("本地服务启动失败：%s" % exc, file=sys.stderr)
            return 3

        if not _wait_port(port, 40):
            print("本地服务 40 秒内没起来（端口 %d）" % port, file=sys.stderr)
            return 4

    url = "http://%s:%d/app/" % (host, port)
    w, h = fit_window()
    try:
        webview.create_window(TITLE, url, width=w, height=h,
                              min_size=MIN_SIZE, background_color=BG,
                              text_select=True)
        webview.start()          # 阻塞到窗口关闭
    finally:
        if own_server and server is not None:
            server.should_exit = True
            time.sleep(0.3)
    return 0

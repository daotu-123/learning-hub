# -*- coding: utf-8 -*-
"""桌面悬浮小时钟（置顶小窗）。

2026-11-15 主人要求：「学习中枢那个界面即使最小化了，这个时钟也能单独显示在所有页面上方」。

为什么不是网页方案：
  · 页面里的 position:fixed 只活在标签页里，窗口一最小化就看不见；
  · Document Picture-in-Picture 能开出真窗口，但 Chrome 里**尺寸不可控**
    （请求 268×344 实际给整屏那么大，resizeTo 还要求用户手势），当不了小钟用。
所以这里用 tkinter 画一个自己的置顶窗口（overrideredirect + -topmost），
状态从本地服务 /api/hub/pomo/state 拉，位置记在 data 目录里。

用法（由 main.py 转进来）：  python main.py --clock --port=8637
"""
import json
import math
import sys
import threading
import time
import urllib.request

BG = "#f7fbf4"
FG = "#17331f"
MUTED = "#4f6b5c"
LINE = "#dbe7dd"
RING_OFF = "#c8d8cc"
RING_ON = "#2f8a58"
RING_HEAD = "#16331f"
BTN = "#22412f"
MAGIC = "#ff00fe"          # 透明色键：涂上它的地方会透出桌面（用来做圆角）

# 设计尺寸（96dpi 下的逻辑像素）；真正开窗时按屏幕 DPI 等比放大
BASE_W, BASE_H = 196, 244

_state = {"running": False, "endAt": 0, "total": 0, "remain": 0, "minutes": 25, "cycle": 1}
_stop = threading.Event()


def _pos_file():
    try:
        import config
        return config.DATA_DIR / "clock_pos.json"
    except Exception:  # noqa: BLE001
        from pathlib import Path
        return Path.home() / "clock_pos.json"


def _load_pos():
    try:
        d = json.loads(_pos_file().read_text(encoding="utf-8"))
        return int(d.get("x", -1)), int(d.get("y", -1))
    except Exception:  # noqa: BLE001
        return -1, -1


def _save_pos(x, y):
    try:
        _pos_file().write_text(json.dumps({"x": x, "y": y}), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def _get(url, timeout=0.6):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _post(url, payload):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=0.8) as r:
        return json.loads(r.read().decode("utf-8"))


def _poll(base):
    """后台线程：每 400ms 拉一次状态（别在主线程里做网络，Tk 会卡）。"""
    while not _stop.is_set():
        try:
            s = _get(base + "/api/hub/pomo/state")
            _state.update({
                "running": bool(s.get("running")),
                "endAt": int(s.get("endAt") or 0),
                "total": int(s.get("total") or 0),
                "remain": int(s.get("remain") or 0),
                "minutes": int(s.get("minutes") or 25),
                "cycle": int(s.get("cycle") or 1),
            })
        except Exception:  # noqa: BLE001
            pass
        _stop.wait(0.4)


def run_clock(port: int) -> int:
    # 高 DPI：先声明 DPI 感知，否则 Tk 拿到的是"虚拟化"尺寸，坐标一乘就跑到屏幕外
    if sys.platform == "win32":
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)      # per-monitor aware
            except Exception:  # noqa: BLE001
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass

    # 单实例：已经有一个钟在跑就直接退出（两个窗口叠在一起，看着就是文字重影）。
    # 用 pid 文件判断，比互斥体读 GetLastError 靠谱。
    import os
    _lock = None
    try:
        import config
        _lock = config.DATA_DIR / "clock.pid"
    except Exception:
        from pathlib import Path
        _lock = Path.home() / "clock.pid"
    if _lock.exists():
        try:
            old_pid = int((_lock.read_text(encoding="utf-8") or "0").strip() or 0)
        except Exception:
            old_pid = 0
        if old_pid and old_pid != os.getpid():
            alive = False
            try:
                import ctypes
                h = ctypes.windll.kernel32.OpenProcess(0x1000, False, old_pid)
                if h:
                    ctypes.windll.kernel32.CloseHandle(h)
                    alive = True
            except Exception:
                alive = False
            if alive:
                return 0
    try:
        _lock.write_text(str(os.getpid()), encoding="utf-8")
    except Exception:
        pass

    import tkinter as tk

    base = "http://127.0.0.1:%d" % port
    root = tk.Tk()
    root.title("专注小时钟")
    root.overrideredirect(True)          # 无边框
    root.attributes("-topmost", True)    # 永远在最前
    root.configure(bg=MAGIC)
    try:
        root.attributes("-transparentcolor", MAGIC)   # Windows 专属：圆角靠它挖出来
    except Exception:  # noqa: BLE001
        pass

    # DPI 缩放：150% 屏上 196px 的小窗只有巴掌三分之一大，得跟着放大
    try:
        S = max(1.0, root.winfo_fpixels("1i") / 96.0)
    except Exception:  # noqa: BLE001
        S = 1.0
    W, H = int(BASE_W * S), int(BASE_H * S)

    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    x, y = _load_pos()
    if x < 0 or y < 0:
        x, y = sw - W - int(40 * S), sh - H - int(80 * S)
    x = max(0, min(x, sw - W))
    y = max(0, min(y, sh - H))
    root.geometry("%dx%d+%d+%d" % (W, H, x, y))

    cv = tk.Canvas(root, width=W, height=H, bg=MAGIC, highlightthickness=0)
    cv.pack(fill="both", expand=True)

    # 圆角面板：四角由透明色键挖空，看起来就是一张圆角卡片
    rad = 21 * S          # 圆角半径（主人要求：在 14 的基础上再大 50%）

    def round_pts(x1, y1, x2, y2, r, steps=8):
        pts = []
        for cx, cy, a0, a1 in ((x2 - r, y1 + r, -90, 0), (x2 - r, y2 - r, 0, 90),
                               (x1 + r, y2 - r, 90, 180), (x1 + r, y1 + r, 180, 270)):
            for i in range(steps + 1):
                a = math.radians(a0 + (a1 - a0) * i / steps)
                pts.extend([cx + r * math.cos(a), cy + r * math.sin(a)])
        return pts

    cv.create_polygon(round_pts(0.5, 0.5, W - 0.5, H - 0.5, rad),
                      fill=BG, outline=LINE, width=1)

    f_sub = ("Microsoft YaHei", -max(11, int(11 * S)))
    f_big = ("Segoe UI", -max(28, int(30 * S)), "bold")
    f_num = ("Segoe UI", -max(38, int(40 * S)), "bold")
    f_unit = ("Microsoft YaHei", abs(f_sub[1]))
    f_btn = ("Microsoft YaHei", -max(15, int(16 * S)))

    drag = {"x": 0, "y": 0, "moving": False}

    def on_press(e):
        drag["x"], drag["y"], drag["moving"] = e.x, e.y, False

    def on_drag(e):
        drag["moving"] = True
        root.geometry("+%d+%d" % (e.x_root - drag["x"], e.y_root - drag["y"]))

    def on_release(_e):
        if drag["moving"]:
            _save_pos(root.winfo_x(), root.winfo_y())

    cv.bind("<Button-1>", on_press)
    cv.bind("<B1-Motion>", on_drag)
    cv.bind("<ButtonRelease-1>", on_release)

    def action(name):
        try:
            _post(base + "/api/hub/pomo/action", {"action": name})
        except Exception:  # noqa: BLE001
            pass

    def close(_e=None):
        _save_pos(root.winfo_x(), root.winfo_y())
        try:
            _lock.unlink()
        except Exception:  # noqa: BLE001
            pass
        _stop.set()
        root.destroy()

    # 表盘
    cx, cy = W / 2.0, H * 0.38
    r_out = min(W * 0.33, H * 0.30)
    r_in = r_out - 9 * S

    # 底部两个圆钮（暂停 / 关闭）
    by = H - 30 * S
    pr = 17 * S
    pause_o = cv.create_oval(cx - pr - 22 * S, by - pr, cx - 22 * S + pr, by + pr, fill=BTN, outline="")
    bar1 = cv.create_rectangle(cx - pr - 22 * S + 11 * S, by - 7 * S, cx - pr - 22 * S + 15 * S, by + 7 * S, fill="#ffffff", outline="")
    bar2 = cv.create_rectangle(cx - pr - 22 * S + 19 * S, by - 7 * S, cx - pr - 22 * S + 23 * S, by + 7 * S, fill="#ffffff", outline="")
    ax, ay = cx - 22 * S, by
    play = cv.create_polygon(ax - 5 * S, ay - 8 * S, ax - 5 * S, ay + 8 * S, ax + 8 * S, ay,
                             fill="#ffffff", outline="", state="hidden")
    close_o = cv.create_oval(cx + 22 * S - pr, by - pr, cx + 22 * S + pr, by + pr, fill="#ffffff", outline="#cfdcd2")
    close_x = cv.create_text(cx + 22 * S, by, text="×", fill="#5d7a68", font=f_btn)

    for item in (pause_o, bar1, bar2, play):
        cv.tag_bind(item, "<Button-1>", lambda e: action("toggle"))
    for item in (close_o, close_x):
        cv.tag_bind(item, "<Button-1>", lambda e: close())

    # 60 根刻度**只建一次**（每帧删了重建会把 Tcl 画布搞坏：alloc: invalid block）
    tick_ids = []
    for i in range(60):
        ang = math.radians(i * 6 - 90)
        ca, sa = math.cos(ang), math.sin(ang)
        tick_ids.append(cv.create_line(
            cx + ca * r_in, cy + sa * r_in, cx + ca * r_out, cy + sa * r_out,
            fill=RING_OFF, width=max(2, int(2.6 * S)), capstyle="round"))

    nums = cv.create_text(cx, cy, text="25", fill=FG, font=f_num)
    unit = cv.create_text(cx + 26 * S, cy + 9 * S, text="分钟", fill=MUTED, font=f_unit, anchor="w")
    sub = cv.create_text(cx, cy + r_out + 16 * S, text="准备好了就开始", fill=MUTED, font=f_sub)

    def fmt(sec):
        return "%02d:%02d" % (sec // 60, sec % 60)

    # 只在**真的变了**的时候动画布。
    # 之前每 250ms 无脑 itemconfigure 一遍（连 font 都重设），Tk 会不断重建字体对象，
    # 跑几分钟就 alloc: invalid block 崩掉；顺带也省 CPU。
    prev = {"tick": None, "text": None, "mode": None}

    def draw():
        if _stop.is_set():
            return
        running = _state["running"]
        total = _state["total"] or (_state["minutes"] * 60)
        if running and _state["endAt"]:
            remain = max(0, int(round(_state["endAt"] / 1000.0 - time.time())))
        elif _state["remain"]:
            # 暂停态：显示暂停时剩下的时间，而不是整轮的总时长
            remain = _state["remain"]
        else:
            remain = total
        frac = 0.0 if total <= 0 else max(0.0, min(1.0, (total - remain) / float(total)))
        started = running or remain < total
        head = int(round(frac * 60)) % 60 if started else -1

        tick_key = (head, int(frac * 60))
        if tick_key != prev["tick"]:
            prev["tick"] = tick_key
            for i in range(60):
                on = frac > 0 and (i / 60.0) < frac
                color = RING_HEAD if i == head else (RING_ON if on else RING_OFF)
                width = max(2, int((3.6 if i == head else 2.6) * S))
                cv.itemconfigure(tick_ids[i], fill=color, width=width)

        mode = "run" if started else "idle"
        text = fmt(remain) if started else str(_state["minutes"])
        if text != prev["text"] or mode != prev["mode"]:
            prev["text"], prev["mode"] = text, mode
            if started:
                cv.itemconfigure(nums, text=text, font=f_big)
                cv.coords(nums, cx, cy)
                cv.itemconfigure(unit, text="")
            else:
                # 待机态：先量数字实际宽度，再把「分钟」接在后面并让整组居中。
                # 原来用固定偏移，45 这种两位数就会和单位压在一起（主人看到的重叠）。
                cv.itemconfigure(nums, text=text, font=f_num)
                cv.coords(nums, cx, cy)
                cv.itemconfigure(unit, text="分钟")
                nb = cv.bbox(nums)
                ub = cv.bbox(unit)
                nw = (nb[2] - nb[0]) if nb else 0
                uw = (ub[2] - ub[0]) if ub else 0
                gap = 4 * S
                left = cx - (nw + gap + uw) / 2.0
                cv.coords(nums, left + nw / 2.0, cy)
                cv.coords(unit, left + nw + gap, cy + 9 * S)

            if running:
                sub_text = "第 %d 轮 · 专注中" % _state["cycle"]
            else:
                sub_text = "已暂停" if started else "准备好了就开始"
            cv.itemconfigure(sub, text=sub_text)
            cv.itemconfigure(bar1, state="normal" if running else "hidden")
            cv.itemconfigure(bar2, state="normal" if running else "hidden")
            cv.itemconfigure(play, state="hidden" if running else "normal")

        root.after(400, draw)

    def keep_top():
        # 置顶会被别的窗口抢走（实测被 Word 盖住过一次），每 2 秒重新压一次。
        #
        # 2026-11-26 修（主人反馈「点最小化关不掉，会弹回最大化」）：
        # 原来这里无条件 `root.lift()`。Windows 上对一个**已经最小化**的窗口调 lift()
        # 会把它强行恢复并抢到前台 —— 于是最小化一秒后又弹回来，看着就像关不掉。
        # 现在：
        #   · 窗口被最小化/隐藏 → 连 topmost 一起摘掉（别压着别人的窗口），也不 lift
        #   · 窗口正常显示 → 重钉 topmost + lift（原来的防遮挡效果保留）
        minimized = False
        try:
            minimized = root.state() in ("iconic", "withdrawn")
        except Exception:  # noqa: BLE001
            pass
        try:
            if minimized:
                root.attributes("-topmost", False)
            else:
                root.attributes("-topmost", True)
        except Exception:  # noqa: BLE001
            pass
        if not minimized:
            try:
                if root.winfo_viewable() and root.winfo_ismapped():
                    root.lift()                 # 只有正常显示态才抢前台
            except Exception:  # noqa: BLE001
                pass
        root.after(2000, keep_top)

    root.bind("<Escape>", close)
    # 2026-11-26：无边框窗口拿不到标题栏的关闭键，再给一个「双击任意处关闭」的出口。
    # 万一窗口被拖到屏幕外/被遮挡，Esc 和这个双击都比摸黑找底部那个 × 稳。
    cv.bind("<Double-Button-1>", close)
    threading.Thread(target=_poll, args=(base,), daemon=True).start()
    keep_top()
    draw()
    root.mainloop()
    return 0


if __name__ == "__main__":
    _p = 8637
    for a in sys.argv:
        if a.startswith("--port="):
            try:
                _p = int(a.split("=", 1)[1])
            except ValueError:
                pass
    sys.exit(run_clock(_p))

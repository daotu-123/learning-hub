# -*- coding: utf-8 -*-
"""学习中枢 · 桌面 App 入口（2026-11-27）

打包成 `学习中枢.exe`，双击直接出一个窗口 —— 不经过启动器 vbs、不要浏览器。

与 `学习中枢服务.exe` 的分工
--------------------------
| exe | 形态 | 谁用 |
|---|---|---|
| `学习中枢.exe` | 窗口 + 内置服务（仅本机 127.0.0.1） | 主人自己在 PC 上用 |
| `学习中枢服务.exe` | 纯服务（可绑 LAN，给手机 APK 连） | 手机端 / 启动器 vbs |

App 启动时会先探 8637：**已经在跑就直接连那个服务**（不重复起），
所以哪怕服务是启动器拉起来的，App 窗口也能直接挂上去。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# 数据目录：**不在这里写死**（2026-11-28 评审 P1-3）。
#
# 原来这里有一行 setdefault 指向 `<项目根>\server\data` —— 那是旧仓库名，
# 换台机器或改目录就静默失效：不报错，只是起一个空库，看着像数据全丢了。
# 现在路径归部署配置：桌面快捷方式 → `启动学习中枢App.vbs` 里设 HUB_DATA_DIR 再起 exe。
# 没设就落 config 的缺省（exe 同级 data），并在下面提示一句改哪儿。
if not os.environ.get("HUB_DATA_DIR"):
    print("[学习中枢] 未设置 HUB_DATA_DIR，将使用缺省数据目录（exe 同级 data）。",
          file=sys.stderr)
    print("[学习中枢] 要让 App 读主人的真实账本，请用 启动学习中枢App.vbs 启动，"
          "或先设环境变量。", file=sys.stderr)
# 窗口模式只服务本机：别顺手把 8637 摊到局域网
os.environ.setdefault("HUB_LOCAL_ONLY", "1")

try:
    from config import DATA_DIR, HUB_PORT
except Exception as exc:  # noqa: BLE001
    print("配置加载失败：%s" % exc, file=sys.stderr)
    raise SystemExit(2)

DATA_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    port = HUB_PORT
    for a in sys.argv[1:]:
        if a.startswith("--port="):
            try:
                port = int(a.split("=", 1)[1])
            except ValueError:
                pass
    from deskapp import run as run_desktop_app
    return run_desktop_app(port)


if __name__ == "__main__":
    raise SystemExit(main())

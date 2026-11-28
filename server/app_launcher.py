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

# 数据目录：**不写死，也不靠启动器设环境变量**（2026-11-28 评审 P1-3 的收尾）。
#
# 演进过程，留个记录：
#   ① 最早硬编码 `<项目根>\server\data` —— 旧仓库名，换机器就静默起空库；
#   ② 改成「vbs 里 sh.Environment("Process") 设 HUB_DATA_DIR」—— **不生效**：
#      wscript 下那行既不报错也不抛异常，App 仍走缺省目录。隐蔽点在于
#      知识点/错题账本在 Obsidian 与 hermes 目录（不走 DATA_DIR），所以复习页
#      看着完全正常，只有 `plans.json` / `settings.json` / 番茄钟静默落到空目录；
#   ③ 现在：读 **exe 同级 `data-dir.txt`**（第一行 = 数据目录）。
#      配置文件跟 exe 放一起，主人改路径只改这个文件，不用碰代码、不用重新打包。
_DATA_DIR_FILE = Path(sys.executable).parent / "data-dir.txt"
if not os.environ.get("HUB_DATA_DIR") and _DATA_DIR_FILE.exists():
    try:
        _p = _DATA_DIR_FILE.read_text(encoding="utf-8-sig").strip().splitlines()[0].strip()
        if _p:
            os.environ["HUB_DATA_DIR"] = _p
            print("[学习中枢] 数据目录取自 %s -> %s" % (_DATA_DIR_FILE.name, _p), file=sys.stderr)
    except Exception as exc:  # noqa: BLE001
        print("[学习中枢] 读 data-dir.txt 失败：%s" % exc, file=sys.stderr)
if not os.environ.get("HUB_DATA_DIR"):
    print("[学习中枢] 未设置 HUB_DATA_DIR，将使用缺省数据目录（exe 同级 data）。",
          file=sys.stderr)
    print("[学习中枢] 要读主人的真实账本，请在 exe 旁边放一个 data-dir.txt，"
          "第一行写数据目录。", file=sys.stderr)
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

    # 2026-11-28 修：桌面小窗（`/api/hub/clock/show`）在打包版里是用
    # `sys.executable --clock` 把**自己**再拉一次起来的（见 hub/router.py 的
    # `_clock_cmd`）。但 App 这份 exe 的入口是本文件，原来不认 `--clock` ——
    # 于是那一下等于又开一个主窗口，主人看到的就是「点专注，弹出一个错误的软件界面」。
    #
    # 这里补上分叉：带了 `--clock` 就只画那个置顶小闹钟，不碰 pywebview、不抢 8637。
    if "--clock" in sys.argv:
        from clock_widget import run_clock
        return run_clock(port)

    from deskapp import run as run_desktop_app
    return run_desktop_app(port)


if __name__ == "__main__":
    raise SystemExit(main())

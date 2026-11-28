# -*- mode: python ; coding: utf-8 -*-
"""学习中枢 · 桌面 App 打包配置（2026-11-27）

产物：`exe/学习中枢.exe` —— 双击出一个窗口，不依赖浏览器、不依赖启动器 vbs。

为什么单独一份 spec 而不是塞进 `LearningHub.spec`
--------------------------------------------------
服务端那三个 exe（GUI/Svc/Manage）共享同一份 Analysis：一份 main.py 依赖树，
三种子系统/入口。App 这份**入口不同（app_launcher.py）+ 依赖不同（pywebview /
pythonnet / clr_loader）**，硬塞进去会把 pywebview 的 DLL 和 JS 资源一起打进
服务端产物（体积白涨、还多一条可能崩的加载路径）。

代价是 FastAPI 那套被收两遍，两个 exe 各自 ~21MB。接受：它们职责不同，
一个给手机/服务化，一个给人用；升级其中一个不会误伤另一个。

打包要点
--------
1. `collect_all('webview')` —— pywebview 的窗口控制 JS（`webview/js/*.js`）是
   数据文件，modulegraph 看不见，必须显式收，否则窗口能起但 `evaluate_js` 全废。
2. `collect_all('pythonnet')` + `clr_loader` —— Python.NET 靠 `Python.Runtime.dll`
   加载 .NET 运行时（WebView2 走 WinForms 宿主）。这层 DLL 漏了的表现是：
   导入 webview 成功、`webview.start()` 抛 `Unable to find assembly`。
3. 保留 `pyi_rth_utf8_io.py` 运行时钩子 —— 中文路径/输出在 GUI 子系统里会炸。
4. `console=False`：双击不弹黑窗。

构建：
    .venv\\Scripts\\python.exe -m PyInstaller --noconfirm --clean ^
        --distpath ..\\exe LearningHubApp.spec
"""
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

SPEC_DIR = Path(SPECPATH)
ICON = str(SPEC_DIR / '..' / 'exe' / 'learninghub_icon.ico')

# pywebview / pythonnet / clr_loader：数据 + 二进制 + 隐藏导入一起收
wv_datas, wv_binaries, wv_hidden = collect_all('webview')
pn_datas, pn_binaries, pn_hidden = collect_all('pythonnet')
cl_datas, cl_binaries, cl_hidden = collect_all('clr_loader')

a = Analysis(
    ['app_launcher.py'],
    pathex=[str(SPEC_DIR)],
    binaries=wv_binaries + pn_binaries + cl_binaries,
    datas=(
        [
            (str(SPEC_DIR / 'hub_web'), 'hub_web'),
            (str(SPEC_DIR / 'web_dist'), 'web_dist'),
        ]
        + wv_datas + pn_datas + cl_datas
    ),
    hiddenimports=(
        [
            '_argon2_cffi_bindings',
            '_argon2_cffi_bindings._ffi',
            'argon2',
            'argon2.low_level',
            'argon2.profiles',
            'argon2._password_hasher',
            'argon2._legacy',
            'argon2._utils',
            'argon2.exceptions',
            # 窗口后端：Windows 走 WebView2（EdgeChromium）
            'webview.platforms.edgechromium',
            'webview.platforms.winforms',
            # 桌面小窗（`/api/hub/clock/show`）在打包版里是拿本 exe 加 `--clock`
            # 再拉一次起来的，那条路径要用 tkinter。它在 clock_widget.py 里是
            # **函数内延迟导入**的，PyInstaller 的静态扫描容易看漏 → 显式钉住。
            'tkinter',
            'tkinter.ttk',
            'tkinter.font',
            'clock_widget',
        ]
        + wv_hidden + pn_hidden + cl_hidden
    ),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[str(SPEC_DIR / 'pyi_rth_utf8_io.py')],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe_app = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='学习中枢',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                  # pythonnet 的 DLL 被 UPX 压过容易加载失败，别压
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,              # 双击不弹黑窗
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON,
)

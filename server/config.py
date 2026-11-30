# -*- coding: utf-8 -*-
"""服务端配置（M1a 配置化）。

环境变量驱动，缺省值 = 历史硬编码值：不设任何环境变量时，行为与改前逐字一致。

设计约束：
1. 所有默认值都必须能在 git 历史里找到对应硬编码，禁止"顺手改默认值"。
2. 业务模块只 import 本模块，不再各自硬编码路径（vault 根曾 3 处重复）。
3. PROJECT_ROOT 保留绝对路径而不用 Path(__file__)：PyInstaller 打包运行时
   __file__ 指向包内临时目录，改用它会改变数据落点。

新增环境变量清单：
    HUB_HOST          监听地址            默认 0.0.0.0
    HUB_PORT          监听端口            默认 8637
    HUB_ROOT          项目根              默认 源码=仓库根 / 打包=exe 目录
    HUB_VAULT         Obsidian 主 vault   默认 server/local_paths.json，缺省 ~/Documents/Obsidian
    HUB_FAVORITES     收藏库 vault        默认同上
    HUB_HERMES_DIR    hermes 账本目录     默认 ~/.hermes/scripts
    HUB_DEEPTUTOR_DIR DeepTutor 数据目录  默认 ~/.deeptutor/data

本机真实路径不写进仓库：放 server/local_paths.json（.gitignore 掉），
或打包运行时放 %LOCALAPPDATA%\\LearningHub\\local_paths.json。
两个文件都只是给缺省值兜底，环境变量仍然最优先。
    HUB_DATA_DIR      数据目录            默认 <HUB_ROOT>\\server\\data
    HUB_UDP_PORT      UDP 发现广播端口    默认 8638
    HUB_AUTH_TOKEN   访问令牌（可选）     默认空 = 沿用 settings.json 惰性生成链路

M2c 新增：
    HUB_API_LIMIT_PER_MIN    全局 API 限流（每分钟）   默认 120
    HUB_API_BURST            全局 API 突发容量          默认 60
    HUB_UPLOAD_LIMIT_PER_MIN 上传类限频（每分钟）      默认 12
    HUB_UPLOAD_BURST         上传类突发容量             默认 4
    HUB_LOGIN_MAX_FAILURES   连续失败几次后开始退避    默认 5
    HUB_LOGIN_BASE_DELAY     第一次退避秒数            默认 1
    HUB_LOGIN_MAX_DELAY      退避封顶秒数              默认 60
    HUB_LOGIN_WINDOW         "连续失败"窗口秒数        默认 900
    HUB_TRUSTED_PROXIES      受信反代 IP/CIDR（逗号分隔）默认空 = 不采信 XFF

M3-P5 新增（公网模式）：
    HUB_PUBLIC       1 = 本机服务经隧道/反代对公网暴露。改变四件事：
                     监听缺省收成 127.0.0.1、关 UDP 发现广播、
                     **关掉回环免鉴权豁免**（隧道流量看起来来自 127.0.0.1，
                     不关等于公网裸奔）、要求显式指定 HUB_DATA_DIR。
                     不设 = 行为与之前逐字一致。
    HUB_LOCAL_BYPASS 1 = 本机免令牌调试。**默认关**，公网模式下极危险。
"""
import json
import os
import sys
from pathlib import Path


def _env(name: str, default: str) -> str:
    """读环境变量：空串/纯空白视为未设置，回落默认值。"""
    v = (os.environ.get(name) or "").strip()
    return v if v else default


def _env_path(name: str, default: str) -> Path:
    return Path(_env(name, default))


def _env_int(name: str, default: str) -> int:
    try:
        return int(_env(name, default))
    except ValueError:
        # 配置写错时不要静默换成默认端口（那会让"改端口没生效"变得极难排查）
        raise RuntimeError(f"环境变量 {name} 不是合法整数: {os.environ.get(name)!r}")


def _env_bool(name: str, default: str = "0") -> bool:
    """布尔环境变量。

    只认明确的肯定写法（1/true/yes/on，大小写不敏感），其余一律为假。
    **故意不认 "false"/"0" 之外的模糊值**：这类开关配错的后果不对称——
    HUB_PUBLIC 配错会让服务绑到公网、关掉回环豁免；宁可少认几个写法，
    也不能让 `HUB_PUBLIC=yes please` 这种值悄悄生效。
    """
    v = (os.environ.get(name) or "").strip().lower()
    return v in ("1", "true", "yes", "on")


# ---------------------------------------------------------------- 本机私有路径
# 开发机的真实路径不进仓库。lookup 顺序：
#   1) HUB_NO_LOCAL_PATHS=1  → 完全不读（测试用来锁定「中性默认值」）
#   2) server/local_paths.json                    ← 源码运行
#   3) %LOCALAPPDATA%/LearningHub/local_paths.json ← 打包运行（exe 读不到仓库目录）
# 都没有 = 空字典，全部走下面的中性默认；环境变量仍然最外层优先。
def _load_local_paths() -> dict:
    if (os.environ.get("HUB_NO_LOCAL_PATHS") or "").strip() == "1":
        return {}
    cands = []
    try:
        cands.append(Path(__file__).resolve().parent / "local_paths.json")
    except OSError:
        pass
    localapp = (os.environ.get("LOCALAPPDATA") or "").strip()
    if localapp:
        cands.append(Path(localapp) / "LearningHub" / "local_paths.json")
    for fp in cands:
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            continue
    return {}


LOCAL_PATHS = _load_local_paths()


def _home() -> Path:
    return Path(os.environ.get("USERPROFILE") or Path.home())


def _private(key: str, fallback: str) -> str:
    """local_paths.json 里的值 > 中性默认。"""
    v = LOCAL_PATHS.get(key)
    return str(v) if v else fallback


def private_path(key: str, fallback: str) -> str:
    """公开别名：openmaic / make_icon 也要读同一份本机路径。"""
    return _private(key, fallback)


# ---------------------------------------------------------------- 项目根
# 原 main.py:30 的硬编码。VPS 上项目不会装在开发机的仓库路径，必须可覆盖。
#
# 2026-11-14 修：缺省值不再写死仓库绝对路径，否则仓库被搬走（本次从
# 仓库曾经搬过一次家），静态托管仍去旧路径找
# server/web_dist，/app 与 /hub 全 404，而 HUB_DATA_DIR 又指对新目录——
# 表现为"服务能起、页面打不开"，极难判断是路径问题。
#   · 打包运行（frozen）：exe 所在目录（部署目录），与 DATA_DIR 缺省口径一致
#   · 源码运行：本文件上两级的仓库根（config.py → server → 仓库根）
# 显式设 HUB_ROOT 仍然最优先，行为与之前一致。
def _default_root() -> str:
    if getattr(sys, "frozen", False):
        try:
            return str(Path(sys.executable).resolve().parent)
        except OSError:
            return str(Path.cwd())
    try:
        return str(Path(__file__).resolve().parent.parent)
    except OSError:
        return str(Path.cwd())


HUB_ROOT = _env_path("HUB_ROOT", _default_root())
PROJECT_ROOT = HUB_ROOT          # 兼容旧名（main.py 里以 APP_ROOT 引用）

# ---------------------------------------------------------------- 监听地址
HUB_HOST = _env("HUB_HOST", "0.0.0.0")
HUB_PORT = _env_int("HUB_PORT", "8637")
UDP_PORT = _env_int("HUB_UDP_PORT", "8638")   # 原 main.py 里写死的广播目标端口

# ---------------------------------------------------------------- 公网模式
# HUB_PUBLIC=1 表示「这台机器上的服务会被隧道/反代送到公网」。
# 数据策略不变（vault 仍在家用 PC），变的只是**暴露面**：
#   监听   缺省从 0.0.0.0 收到 127.0.0.1 —— TLS 由隧道或反代终结，
#         没有任何理由让服务本身直接监听公网网卡
#   UDP    关掉局域网自动发现广播。广播是给同一广播域里的手机 App 用的，
#         公网模式下它只会告诉同网段的所有设备"这里有个服务"，
#         而公网部署者要的恰恰相反
#   回环   **关掉「回环免鉴权」豁免**。这一条是公网模式最致命的地方：
#         cloudflared / tailscale funnel 都是从**本机 127.0.0.1** 连进来的，
#         不关豁免等于给公网开了一扇后门——所有流量都以"本机"的身份进来，
#         永远不需要令牌。
#   数据目录 必须显式指定（见 startup_public_guard）：
#         公网模式下数据落点含糊 = 账号落在没人记得的地方
#
# 不设 HUB_PUBLIC 时，以上全部不生效，本机/局域网行为与之前逐字一致。
HUB_PUBLIC = _env_bool("HUB_PUBLIC", "0")

# 本机免令牌调试开关。**只在公网模式下被读取**（判定见 publicmode.local_bypass_enabled）：
#   未设 HUB_PUBLIC      → 回环豁免照旧开启（历史行为，不看这个变量）
#   HUB_PUBLIC=1         → 只有 HUB_LOCAL_BYPASS=1 才开豁免
# 公网模式下它是三个开关里最危险的一个：开了之后任何人都能免令牌访问
# （因为他们的流量经隧道后看起来来自 127.0.0.1）。启动横幅与 server.log
# 都会打印它是否开启，见 main.print 横幅与 main._log_security_mode。
HUB_LOCAL_BYPASS = _env_bool("HUB_LOCAL_BYPASS", "0")

# ---------------------------------------------------------------- 本地模式（2026-11-14 owner 决定）
# `HUB_LOCAL_ONLY=1`：只用本机，不联网、不给手机用。
#   · 监听缺省收成 127.0.0.1（同局域网的其它设备也连不上）
#   · 关闭 UDP 自动发现广播（手机 App 找不到这台机器，也就不会误连）
#   · **回环豁免保持开启**：本机浏览器直接可用，不需要登录
#   · 不触发公网模式的数据目录硬闸（本机跑不需要那套纪律）
# 与 HUB_PUBLIC 同时设置时，HUB_PUBLIC 优先（公网更严格，宁可绑死也不放开）。
HUB_LOCAL_ONLY = _env_bool("HUB_LOCAL_ONLY", "0")


def _default_host() -> str:
    """监听地址缺省值：公网/本地模式都只绑回环，其余（局域网）绑全网卡。"""
    if HUB_PUBLIC or HUB_LOCAL_ONLY:
        return "127.0.0.1"
    return "0.0.0.0"


# 显式设了 HUB_HOST 仍然优先——那是用户明确意图。
HUB_HOST = _env("HUB_HOST", _default_host())

# ---------------------------------------------------------------- 数据落点
# 原 main.py:31 / hub/router.py:31 / hub/openmaic.py:33 / hub/writer.py:26
#
# 缺省值分两种情况，**只有打包运行时不同**：
#   源码运行  <HUB_ROOT>\server\data          （历史行为，逐字不变）
#   打包运行  <exe 所在目录>\data
#
# 为什么打包时要另算：源码运行时 HUB_ROOT 的缺省值是仓库根，
# 这个字符串会被原样打进 exe。部署机上它不存在，于是 sqlite3.connect
# 报一个看不懂的错；更糟的是若部署机上恰好有同名路径，账号会被**悄悄**
# 写进去——本轮实测踩到：不带 HUB_DATA_DIR 跑 LearningHubManage.exe，
# 账号写进了开发机的 server/data/account.json。
# 其它 HUB_ROOT 派生路径（hub_web / web_dist）都有"不存在就回退到
# sys._MEIPASS"的判断，唯独 DATA_DIR 没有（它是要被创建的目标，
# 没法用存在性判断），所以必须在这里显式处理。
def _default_data_dir() -> str:
    if getattr(sys, "frozen", False):
        try:
            return str(Path(sys.executable).resolve().parent / "data")
        except OSError:
            return "data"
    return str(HUB_ROOT / "server" / "data")


DATA_DIR = _env_path("HUB_DATA_DIR", _default_data_dir())
USAGE_DB = DATA_DIR / "usage.db"     # 原 main.py:34 / hub/router.py:35

# ---------------------------------------------------------------- Obsidian vault
# 原 main.py:37、hub/vault_reader.py:16、hub/openmaic.py:42（三处重复 → 现在同一来源）
OBSIDIAN_VAULT = _env_path(
    "HUB_VAULT",
    _private("HUB_VAULT", str(_home() / "Documents" / "Obsidian")),
)
# 原 main.py:39（XHS_DIR）、hub/vault_reader.py:19（CLASS_DIR）
FAVORITES_ROOT = _env_path(
    "HUB_FAVORITES",
    _private("HUB_FAVORITES", str(_home() / "Documents" / "Obsidian")),
)

# ---------------------------------------------------------------- hermes 账本
# 原 hub/vault_reader.py:20、hub/queue_reader.py:16（两处重复）
HERMES_DIR = _env_path(
    "HUB_HERMES_DIR", _private("HUB_HERMES_DIR", str(_home() / ".hermes" / "scripts"))
)

# ---------------------------------------------------------------- DeepTutor
# 原 main.py:50-51（chat_history.db 与 logs/deeptutor.jsonl）
DEEPTUTOR_DIR = _env_path(
    "HUB_DEEPTUTOR_DIR", _private("HUB_DEEPTUTOR_DIR", str(_home() / ".deeptutor" / "data"))
)

# ---------------------------------------------------------------- 派生：错题池 / 错题本
# retest_reader.py 与 routers/ai.py 原来各自写死绝对路径，现在统一从这里派生。
RETEST_POOL_JSON = _env_path(
    "LH_RETEST_POOL", _private("LH_RETEST_POOL", str(HERMES_DIR / "mistake_concepts.json"))
)
RETEST_POOL_DOC = _env_path(
    "LH_RETEST_POOL_DOC",
    _private("LH_RETEST_POOL_DOC", str(OBSIDIAN_VAULT / "求职" / "错题知识点.md")),
)
HOMEWORK_WEAK = _env_path(
    "HUB_HOMEWORK_WEAK",
    _private("HUB_HOMEWORK_WEAK", str(_home() / "Documents" / "Obsidian" / "AI错题本" / "薄弱点分析.md")),
)

# ---------------------------------------------------------------- 访问令牌
# 空 = 不改动既有链路：WORKBENCH_AUTH_TOKEN → settings.json → 首次非回环请求时
# 惰性生成并写回 settings.json（见 main.auth_token）。来源顺序不许变。
HUB_AUTH_TOKEN = _env("HUB_AUTH_TOKEN", "")

# ---------------------------------------------------------------- M2c 限流阈值
# 全部是**建议值**，缺省即上方 ratelimit 模块里的常量。
# 单账号自用的量级；如果将来放开多人使用，这几个数必须重新标定。
HUB_API_LIMIT_PER_MIN = _env_int("HUB_API_LIMIT_PER_MIN", "120")      # 全局令牌桶速率
HUB_API_BURST = _env_int("HUB_API_BURST", "60")                        # 全局桶容量（突发）
HUB_UPLOAD_LIMIT_PER_MIN = _env_int("HUB_UPLOAD_LIMIT_PER_MIN", "12")  # 上传类限频
HUB_UPLOAD_BURST = _env_int("HUB_UPLOAD_BURST", "4")
HUB_LOGIN_MAX_FAILURES = _env_int("HUB_LOGIN_MAX_FAILURES", "5")      # 连续失败几次后退避
HUB_LOGIN_BASE_DELAY = float(_env("HUB_LOGIN_BASE_DELAY", "1"))        # 第一次退避 1s
HUB_LOGIN_MAX_DELAY = float(_env("HUB_LOGIN_MAX_DELAY", "60"))         # 退避封顶 60s
HUB_LOGIN_WINDOW = float(_env("HUB_LOGIN_WINDOW", "900"))              # "连续"窗口 15 分钟

# 受信反向代理（HUB_TRUSTED_PROXIES）：逗号分隔的 IP 或 CIDR。
# **默认为空 = 不采信任何 X-Forwarded-For**。
# 部署在 Caddy/Nginx 后面时必须显式配上，否则限流会把整个代理当成一个 IP。
HUB_TRUSTED_PROXIES = [x.strip() for x in _env("HUB_TRUSTED_PROXIES", "").split(",") if x.strip()]

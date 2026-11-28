# -*- coding: utf-8 -*-
"""跨 router 共享的"非鉴权"基础设施。

放什么：settings 读写、文件/路径工具、时间与格式化。
**不放**：auth_token / _loopback / AUTH_EXEMPT_API —— 那三样是鉴权代码，
按 M1b-2 的要求留在 main.py，不许搬进来（避免鉴权逻辑散落多个文件）。

约束：本模块不许 import main，也不许 import routers/*（否则必成环）。
"""
import datetime
import json
import threading
from pathlib import Path
from typing import Optional

from config import DATA_DIR

SETTINGS_JSON = DATA_DIR / "settings.json"


# ---------------------------------------------------------------- settings
def get_settings() -> dict:
    """读全局 settings.json；损坏或不存在时返回空 dict（与原实现一致）。"""
    if SETTINGS_JSON.exists():
        try:
            return json.loads(SETTINGS_JSON.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


# settings.json 的写锁（2026-11-28 评审 P1-4）。
# 两个写入口（这里的 save_settings、hub/router 的 _save_settings）原来是各自
# 「读全量 → 合并 → 整文件覆盖」，并发 PUT 会丢更新；更糟的是写到一半崩溃会让
# auth_token() 读到空 dict → **重新生成令牌** → 所有已配对的手机端 401。
# 现在：单一实现 + 进程内锁 + 原子写。
_SETTINGS_LOCK = threading.Lock()


def save_settings(patch: dict) -> dict:
    """合并写入 settings.json（浅合并）。**唯一写入口**，线程安全、原子落盘。"""
    with _SETTINGS_LOCK:
        s = get_settings()
        s.update(patch)
        atomic_write(SETTINGS_JSON, json.dumps(s, ensure_ascii=False, indent=2))
        return s


# ---------------------------------------------------------------- 时间与格式化
def utc_to_local(dt_str: str) -> Optional[datetime.datetime]:
    """把带时区的 ISO 时间转成本地 datetime；失败返回 None。"""
    if not dt_str:
        return None
    s = dt_str.strip()
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.replace(tzinfo=None)
    except Exception:
        return None


def today_iso() -> str:
    """Query(default_factory=...) 用的今天日期。"""
    return datetime.date.today().isoformat()


def month_dir_name(d: datetime.date) -> str:
    """Obsidian 日记月份目录名，如 26年10月。"""
    return f"{str(d.year)[2:]}年{d.month}月"


def md5_text(text: str) -> str:
    """内容指纹（日记/文档同步冲突检测用）。"""
    import hashlib

    return hashlib.md5(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- 文件/文本工具
def parse_frontmatter(text: str) -> dict:
    """解析 markdown 前部的 YAML frontmatter（只支持扁平 key: value）。"""
    import re

    m = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.S)
    if not m:
        return {}
    meta = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, _, v = line.partition(":")
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        meta[k] = v
    return meta


def read_head(p: Path, size: int = 2048) -> str:
    """只读文件头（覆盖 frontmatter），避免全量读大文件。"""
    try:
        with open(p, "rb") as fh:
            raw = fh.read(size)
        return raw.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def touch_modified(text: str) -> str:
    """更新 frontmatter dateModified 字段（Obsidian Tasks 插件约定）。"""
    import re

    now = datetime.datetime.now().isoformat(timespec="milliseconds") + "+08:00"
    if re.search(r"^dateModified:.*$", text, flags=re.M):
        return re.sub(r"^dateModified:.*$", f"dateModified: {now}", text, count=1, flags=re.M)
    return text


# ---------------------------------------------------------------- 路径安全（P0-1）
class UnsafePath(ValueError):
    """用户给的相对路径越界（绝对路径 / 盘符 / 穿越）。"""


def safe_join(root, rel: str):
    """把**用户可控的相对路径**安全地拼到 root 下，返回 `Path`。

    为什么必须有它（2026-11-28 评审 P0-1）：
        原来三处静态/媒体路由只挡了 `..`、`\\`、`:`，**没挡以 `/` 开头的路径**。
        Windows 上 `Path(root) / "/x"` 会**丢掉 root**，直接变成当前盘符根：

            Path(r"E:/…/web_dist/app") / "/agent/learning-hub/README.md"
            -> WindowsPath('<项目根>/README.md')

        而 `/app/*` 属于静态路径、不走鉴权 —— 于是同盘符下任意文件都能被
        未授权读取（实测 `/app//agent/learning-hub/server/data/settings.json` 直接 200）。

    判定顺序（先便宜后昂贵，先语法后文件系统）：
        1. 空 / 全是分隔符      → 拒绝
        2. 绝对路径（`/` `\\` `C:`）→ 拒绝
        3. 任何一段是 `..` 或含 `:` → 拒绝
        4. 解析后必须仍在 root 之内（防符号链接与 Windows 短名绕过）
    """
    from pathlib import Path as _P

    base = _P(root).resolve()
    raw = str(rel or "").strip()
    if not raw:
        raise UnsafePath("empty")
    # 绝对路径一律拒（Windows 上 `base / "/x"` 会丢掉 base，落到当前盘符根）。
    # 注意：这里**不能靠切段把前导斜杠吃掉** —— 那样 "/etc/passwd" 会悄悄变成
    # "base/etc/passwd"，看着安全，但语义上已经把「绝对路径」当相对路径放行了；
    # 一旦 base 恰好是盘符根，就变成真读。
    if raw.startswith(("/", "\\")):
        raise UnsafePath("absolute")
    if len(raw) >= 2 and raw[1] == ":":          # C: / D:\ ...
        raise UnsafePath("drive")
    # 统一分隔符后切段；空段和 "." 直接丢掉
    parts = [p for p in raw.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts:
        raise UnsafePath("empty")
    if any(p == ".." or ":" in p for p in parts):
        raise UnsafePath("traversal")
    # Windows 盘符/UNC 的另一种写法：`C:\x` 会被切成 ["C:", ...] —— 上面的 `:` 已拦
    target = base.joinpath(*parts).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        raise UnsafePath("escape")
    return target

# ---------------------------------------------------------------- 原子写盘（P1-3）
def atomic_write(path, data) -> None:
    """先写临时文件再 `os.replace`，崩溃/断电不会留下半截文件。

    `data` 可以是 `str`（UTF-8 写）或 `bytes`（原样写，给要保持 CRLF 的场合）。

    为什么下沉到 common（2026-11-28 评审 P1-3）：
        `writer.py` 顶部一直承诺「临时文件 + os.replace 原子替换」，但只覆盖了
        它自己那几个入口；真正的主账本 `知识点本.json` 走 `knowledge_reader._save()`
        的 `write_text` 直接覆盖 —— 写到一半崩溃，账本就成了截断的 JSON，
        `_load()` 解析失败返回 None，页面表现为「知识点全没了」且没有任何报错。

        放在 common 而不是 writer，是因为 `writer` 会 import hub 里的读取器，
        反过来让 `knowledge_reader` import `writer` 就成环了。
    """
    import os as _os
    import time as _time
    import uuid as _uuid
    from pathlib import Path as _P

    p = _P(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    # 临时名必须**唯一**：固定名 "xxx.tmp" 在多线程/多进程下会互相覆盖。
    # 2026-11-28 实测：并发写同一个文件时两个线程同时写同一个 .tmp，
    # 一个 replace 之后另一个就写到孤儿文件上了 —— 表现为「随机丢更新」，
    # 而且单独跑测试永远是绿的（只有全量并发时才偶发）。
    tmp = p.with_name("%s.%s.tmp" % (p.name, _uuid.uuid4().hex[:12]))
    try:
        if isinstance(data, (bytes, bytearray)):
            with open(tmp, "wb") as fh:
                fh.write(bytes(data))
                fh.flush()
                _os.fsync(fh.fileno())
        else:
            with open(tmp, "w", encoding="utf-8", newline="") as fh:
                fh.write(str(data))
                fh.flush()
                _os.fsync(fh.fileno())
        # Windows 上 `os.replace` 可能撞上「文件被别的线程/进程短暂占用」
        # （杀毒扫描、索引器、并发读）。裸调一次就抛 PermissionError，
        # 那一次更新就丢了 —— 表现为「随机丢更新」，且单跑永远绿。
        # 退避重试几次即可，总代价 < 0.3 s。
        last = None
        for attempt in range(6):
            try:
                _os.replace(tmp, p)
                last = None
                break
            except PermissionError as exc:      # WinError 5 / 32
                last = exc
                _time.sleep(0.01 * (attempt + 1))
        if last is not None:
            raise last
    except BaseException:
        # 失败路径把自家临时文件清掉，别在数据目录里留一地 .tmp
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
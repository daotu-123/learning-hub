"""配置化回归测试（M1a）。

锁定两件事：
1. **默认值逐字等于历史硬编码** —— 不设任何环境变量时，行为不许变；
2. **三处 vault 硬编码已收敛到同一来源** —— 防止有人再复制一份路径进去。

环境变量覆盖用例跑在子进程里：直接 reload config 会污染当前进程的模块状态，
进而影响同会话其它测试。
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SERVER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SERVER_DIR.parent

# 缺省值基线（与 git 历史里的硬编码一一对应）。
#
# 2026-11-14 变更：root / data 不再钉死仓库绝对路径。
# 起因：仓库被搬动（旧仓库名 → learning-hub）后，config 仍把
# 缺省根指向旧路径，静态托管去旧路径找 web_dist，/app 与 /hub 全 404，而数据目录
# 又指对新仓库 —— "服务能起、页面打不开"，极难判断。现改为：源码运行 = 仓库根，
# 打包运行 = exe 所在目录（见 config._default_root）。其余值仍逐字比对历史硬编码。
def _home() -> Path:
    """与 config._home() 同一个口径（USERPROFILE 优先）。"""
    return Path(os.environ.get("USERPROFILE") or Path.home())


# 缺省值基线。2026-11-30：路径类默认值不再指向开发机（仓库要公开），
# 改为「local_paths.json 覆盖，否则中性默认」。本机真实路径在
# server/local_paths.json（.gitignore 掉），不给公开克隆看。
HARDCODED = {
    "host": "0.0.0.0",
    "port": "8637",
    "root": str(REPO_ROOT),
    "vault": str(_home() / "Documents" / "Obsidian"),
    "favorites": str(_home() / "Documents" / "Obsidian"),
    "hermes": str(_home() / ".hermes" / "scripts"),
    "deeptutor": str(_home() / ".deeptutor" / "data"),
    "data": str(REPO_ROOT / "server" / "data"),
    "udp_port": "8638",
}


def _config_env(extra: dict, disable_local: bool = True) -> dict:
    """子进程里加载 config 并 dump 关键值，避免污染当前进程。

    disable_local=True 时强制无视 server/local_paths.json，锁定「中性默认值」。
    """
    extra = dict(extra)
    if disable_local:
        extra["HUB_NO_LOCAL_PATHS"] = "1"
    code = (
        "import json,os;"
        + "".join(f"os.environ[{k!r}]={v!r};" for k, v in extra.items())
        + "import config;"
        "print(json.dumps({'host':config.HUB_HOST,'port':config.HUB_PORT,"
        "'root':str(config.HUB_ROOT),'vault':str(config.OBSIDIAN_VAULT),"
        "'fav':str(config.FAVORITES_ROOT),'hermes':str(config.HERMES_DIR),"
        "'deeptutor':str(config.DEEPTUTOR_DIR),'data':str(config.DATA_DIR),"
        "'udp':config.UDP_PORT,'token':config.HUB_AUTH_TOKEN}))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True, encoding="utf-8", errors="replace", cwd=str(SERVER_DIR), check=True,
    )
    return json.loads(out.stdout.strip().splitlines()[-1])


# ---------------- 默认值 = 历史硬编码 ----------------

def test_defaults_equal_hardcoded():
    """中性默认值：清空环境变量、无视 local_paths.json 后逐项比对。"""
    got = _config_env({})
    assert got["host"] == HARDCODED["host"]
    assert got["port"] == int(HARDCODED["port"])
    assert got["root"] == HARDCODED["root"]
    assert got["vault"] == HARDCODED["vault"]
    assert got["fav"] == HARDCODED["favorites"]
    assert got["hermes"] == HARDCODED["hermes"]
    assert got["deeptutor"] == HARDCODED["deeptutor"]
    assert got["data"] == HARDCODED["data"]
    assert got["udp"] == int(HARDCODED["udp_port"])
    assert got["token"] == ""      # 空 = 沿用 settings.json 惰性生成


def test_local_paths_json_overrides_neutral_defaults():
    """本机 private 路径文件存在时，四个默认值要被它接管。"""
    lp = SERVER_DIR / "local_paths.json"
    if not lp.exists():
        pytest.skip("本机没有 server/local_paths.json（公开克隆的正常状态）")
    data = json.loads(lp.read_text(encoding="utf-8"))
    got = _config_env({}, disable_local=False)
    assert got["vault"] == data["HUB_VAULT"]
    assert got["fav"] == data["HUB_FAVORITES"]
    assert got["hermes"] == data["HUB_HERMES_DIR"]
    assert got["deeptutor"] == data["HUB_DEEPTUTOR_DIR"]


def test_env_beats_local_paths():
    """环境变量仍然最优先：同时存在时以环境变量为准。"""
    lp = SERVER_DIR / "local_paths.json"
    if not lp.exists():
        pytest.skip("本机没有 server/local_paths.json")
    got = _config_env({"HUB_VAULT": r"D:\tmp\vault"}, disable_local=False)
    assert got["vault"] == r"D:\tmp\vault"


def test_defaults_unchanged_with_clean_env():
    """显式清空相关环境变量后再加载一遍，确认没有隐性依赖。"""
    clean = {k: "" for k in (
        "HUB_HOST", "HUB_PORT", "HUB_ROOT", "HUB_VAULT", "HUB_FAVORITES",
        "HUB_HERMES_DIR", "HUB_DEEPTUTOR_DIR", "HUB_DATA_DIR", "HUB_UDP_PORT",
        "HUB_AUTH_TOKEN",
    )}
    got = _config_env(clean)
    assert got == {
        "host": HARDCODED["host"],
        "port": int(HARDCODED["port"]),
        "root": HARDCODED["root"],
        "vault": HARDCODED["vault"],
        "fav": HARDCODED["favorites"],
        "hermes": HARDCODED["hermes"],
        "deeptutor": HARDCODED["deeptutor"],
        "data": HARDCODED["data"],
        "udp": int(HARDCODED["udp_port"]),
        "token": "",
    }


# ---------------- 三处 vault 同源 ----------------

def test_vault_single_source():
    """main / vault_reader / openmaic 必须共用同一个 vault 根对象。

    M1b-2 后 main.py 不再持有 OBSIDIAN_VAULT（media/docs 等域各自从 config 派生），
    因此这里验证"引用 config 的三个使用方"，而不是 main。
    """
    import config
    import hub.openmaic as om
    import hub.vault_reader as vr
    from routers import docs, media

    assert vr.OBSIDIAN_VAULT is config.OBSIDIAN_VAULT
    assert docs.OBSIDIAN_VAULT is config.OBSIDIAN_VAULT
    assert media.OBSIDIAN_VAULT is config.OBSIDIAN_VAULT
    # openmaic 的 roots 是 JSON 配置（字符串），比对值而不是对象 identity
    assert str(om.DEFAULT_CFG["roots"][0]) == str(config.OBSIDIAN_VAULT)


def test_favorites_single_source():
    """收藏库 vault 同源：main 的派生常量已随 favorites 域搬走，
    改为验证 routers/favorites 的派生 + vault_reader 的 CLASS_DIR。"""
    import config
    from routers import favorites

    assert favorites.XHS_DIR == config.FAVORITES_ROOT / "小红书收藏"
    assert favorites.DOUYIN_DIR == config.OBSIDIAN_VAULT / "抖音收藏"


def test_data_dir_single_source():
    import config
    import hub.openmaic as om
    import hub.router as r
    import hub.writer as wr
    import main

    assert main.DATA_DIR is config.DATA_DIR
    assert r.DATA_DIR is config.DATA_DIR
    assert wr.DATA_DIR is config.DATA_DIR
    assert om.DATA_DIR is config.DATA_DIR


def test_port_single_source():
    import config
    import hub.router as r
    import main

    assert main.SERVER_PORT == config.HUB_PORT
    assert r.HUB_PORT == config.HUB_PORT


def test_hermes_dir_single_source():
    """vault_reader 与 queue_reader 必须共用同一个 hermes 目录对象。"""
    import config
    import hub.queue_reader as qr
    import hub.vault_reader as vr

    assert vr.HERMES_SCRIPTS is config.HERMES_DIR
    assert qr.HERMES_SCRIPTS is config.HERMES_DIR


def test_deeptutor_paths_derive_from_config():
    """DeepTutor 的 db/log 路径必须由 config.HUB_DEEPTUTOR_DIR 派生。

    2026-10-20 起这两个常量随 docs 域搬到了 routers/docs.py，main.py 不再持有；
    这里改为验证最终落点，防止有人又写死一份路径。
    """
    import config
    from routers import docs

    assert docs.DEEPTUTOR_DB == config.DEEPTUTOR_DIR / "chat_history.db"
    assert docs.DEEPTUTOR_LOG == config.DEEPTUTOR_DIR / "logs" / "deeptutor.jsonl"


def test_diary_root_derives_from_vault():
    """日记根目录由 vault 派生（原 main.py 的 DIARY_ROOT，现归 docs 域）。"""
    import config
    from routers import docs

    assert docs.DIARY_ROOT == config.OBSIDIAN_VAULT / "日记"


def test_udp_port_from_config():
    import config
    import main
    import inspect

    src = inspect.getsource(main)
    assert "UDP_PORT" in src, "UDP 广播应使用 config.UDP_PORT，不该再写死 8638"
    assert "255.255.255.255\", 8638)" not in src
    assert config.UDP_PORT == 8638


# ---------------- 环境变量覆盖 ----------------

def test_env_overrides():
    got = _config_env({
        "HUB_HOST": "127.0.0.1",
        "HUB_PORT": "8641",
        "HUB_ROOT": r"D:\deploy\hub",
        "HUB_VAULT": r"D:\tmp\vault",
        "HUB_FAVORITES": r"D:\tmp\fav",
        "HUB_HERMES_DIR": r"D:\tmp\hermes",
        "HUB_DEEPTUTOR_DIR": r"D:\tmp\deeptutor",
        "HUB_DATA_DIR": r"D:\tmp\data",
        "HUB_UDP_PORT": "9999",
        "HUB_AUTH_TOKEN": "tok-from-env",
    })
    assert got["host"] == "127.0.0.1"
    assert got["port"] == 8641
    assert got["root"] == r"D:\deploy\hub"
    assert got["vault"] == r"D:\tmp\vault"
    assert got["fav"] == r"D:\tmp\fav"
    assert got["hermes"] == r"D:\tmp\hermes"
    assert got["deeptutor"] == r"D:\tmp\deeptutor"
    assert got["data"] == r"D:\tmp\data"
    assert got["udp"] == 9999
    assert got["token"] == "tok-from-env"


def test_blank_env_falls_back_to_default():
    """空串 / 纯空白视为未设置，不能把端口变成空串。"""
    got = _config_env({"HUB_PORT": "   ", "HUB_VAULT": "", "HUB_ROOT": " "})
    assert got["port"] == 8637
    assert got["vault"] == HARDCODED["vault"]
    assert got["root"] == HARDCODED["root"]


def test_hub_root_drives_data_dir_default():
    """VPS 场景：只设 HUB_ROOT，data 目录要跟着走（DATA_DIR 缺省值由 HUB_ROOT 派生）。"""
    got = _config_env({"HUB_ROOT": r"D:\deploy\hub"})
    assert got["root"] == r"D:\deploy\hub"
    assert got["data"] == r"D:\deploy\hub\server\data"


# ---------------- 打包运行时的 DATA_DIR 缺省值 ----------------
# 这一组是本轮踩出来的：HUB_ROOT 的缺省值曾是开发机路径，
# 它会被原样打进 exe。部署机上该路径不存在 → sqlite 报看不懂的错；
# 更糟的是若部署机上恰好有同名路径，账号会被悄悄写进去
# （实测：不带 HUB_DATA_DIR 跑 LearningHubManage.exe，账号写进了开发机
#  server/data/account.json）。
# 修法：frozen 下 DATA_DIR 缺省改成 <exe 所在目录>\data。
def _frozen_config_env(extra: dict) -> dict:
    """子进程里伪装成 PyInstaller frozen 运行，再看 DATA_DIR 落点。

    用环境变量把 exe 路径传进去，子进程里 setattr(sys, 'frozen', True)
    与 sys.executable 后再 import config。
    """
    code = (
        "import json,os,sys;"
        + "".join(f"os.environ[{k!r}]={v!r};" for k, v in extra.items())
        + "sys.frozen=True;"
        + f"sys.executable={extra.pop('_EXE_', r'C:\\Deploy\\LearningHub\\LearningHub.exe')!r};"
        + "import config;"
        "print(json.dumps({'data':str(config.DATA_DIR),"
        "'root':str(config.HUB_ROOT),'usage':str(config.USAGE_DB)}))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(SERVER_DIR), capture_output=True, encoding="utf-8", errors="replace",
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_frozen_data_dir_defaults_to_exe_sibling():
    r"""打包运行时：不设 HUB_DATA_DIR → <exe 目录>\data，而不是开发机路径。"""
    got = _frozen_config_env({"_EXE_": r"C:\Deploy\LearningHub\LearningHub.exe"})
    assert got["data"] == r"C:\Deploy\LearningHub\data"
    assert got["usage"] == r"C:\Deploy\LearningHub\data\usage.db"


def test_frozen_data_dir_still_honours_env():
    """设了 HUB_DATA_DIR 就听它的——缺省值改了，优先级没改。"""
    got = _frozen_config_env({
        "HUB_DATA_DIR": r"D:\LearningHub\data",
        "_EXE_": r"C:\Deploy\LearningHub\LearningHub.exe",
    })
    assert got["data"] == r"D:\LearningHub\data"


def test_frozen_data_dir_independent_of_hub_root():
    """打包时 HUB_ROOT 缺省变成 exe 目录，DATA_DIR 同样落在 exe 旁，二者不再指向开发机。"""
    got = _frozen_config_env({"_EXE_": r"C:\Deploy\LearningHub\LearningHub.exe"})
    assert got["root"] == r"C:\Deploy\LearningHub"     # 打包缺省根 = exe 所在目录
    assert "androd-app" not in got["data"]             # DATA_DIR 不跟历史开发机路径走
    assert got["data"] == r"C:\Deploy\LearningHub\data"


def test_bad_port_raises_instead_of_silently_defaulting():
    """端口写错必须炸，不能静默回落到 8637（否则"改端口没生效"极难排查）。"""
    with pytest.raises(subprocess.CalledProcessError):
        _config_env({"HUB_PORT": "not-a-number"})


# ---------------- 令牌来源链 ----------------

def test_auth_token_prefers_workbench_env(monkeypatch):
    """既有 WORKBENCH_AUTH_TOKEN 优先级不许被 HUB_AUTH_TOKEN 抢走。"""
    import main

    monkeypatch.setenv("WORKBENCH_AUTH_TOKEN", "from-workbench")
    monkeypatch.setattr(main, "HUB_AUTH_TOKEN", "from-hub")
    assert main.auth_token() == "from-workbench"


def test_auth_token_uses_hub_env_when_workbench_absent(monkeypatch):
    import main

    monkeypatch.delenv("WORKBENCH_AUTH_TOKEN", raising=False)
    monkeypatch.setattr(main, "HUB_AUTH_TOKEN", "from-hub")
    assert main.auth_token() == "from-hub"


def test_auth_token_generates_and_persists_when_no_env(monkeypatch):
    """两级 env 都空 → 读 settings.json → 没有再生成并写回（stub 掉写盘，不碰真实数据）。"""
    import main

    monkeypatch.delenv("WORKBENCH_AUTH_TOKEN", raising=False)
    monkeypatch.setattr(main, "HUB_AUTH_TOKEN", "")
    monkeypatch.setattr(main, "get_settings", lambda: {})
    written = {}
    monkeypatch.setattr(main, "save_settings", lambda patch: written.update(patch) or patch)

    tok = main.auth_token()
    assert tok, "缺省链路必须能生成令牌"
    assert written.get("auth_token") == tok, "生成的令牌必须走既有写回逻辑"

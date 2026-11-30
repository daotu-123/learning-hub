# -*- coding: utf-8 -*-
"""英语错词一键判卷（2026-11-30 主人要求）。

## 做什么

错词新卷那张表里，主人给每个词填了中文 → 点「一键判卷」→ 调 DeepSeek 批量判断
「这个中文对不对」→ 自动打 ✓/✗，写回 `word_practice.json`。

## 为什么不复用 `routers/ai.py:_ai_key()`

它读的是 `C:\\Users\\Administrator\\AppData\\Local\\hermes\\.env`（**这个文件不存在**），
所以一直返回空。这里自己按优先级找：

    1. `settings.json` 的 `ai.deepseek_key`（中枢设置页填的）
    2. `D:\\agent\\hermes\\.env`（hermes 的 key，本机实际在用这个）
    3. `.dsh\\.env`
    4. 环境变量 `DEEPSEEK_API_KEY`

## 判卷口径

一个请求判一批（默认 40 个词一起），让模型只回 JSON：

    {"wimp": true, "instinct": false, ...}

- 中文为空/占位「填中文…」的词**跳过**（没填就没法判）
- 模型回的东西如果解析不了，整批标记失败，不猜
- 判卷**只写 `word_practice.json` 的 `ok`**，不动 Obsidian
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

API_URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"
BATCH = 40
TIMEOUT = 120

SYSTEM = (
    "你是英语老师，判断学生给的中文释义是否正确，**判错时顺手给出正确释义**。"
    "只输出一个 JSON 对象，键是英文单词，值是：\n"
    "  正确 → true\n"
    "  错误 → {\"ok\": false, \"right\": \"正确的中文释义\"}\n"
    "释义只要**核心意思对**就算正确，不要求逐字对应；带括号补充说明的不扣分。"
    "right 要简短（不超过 20 字，多义用「；」分隔），不要输出任何解释、不要加 markdown 代码块。"
)


def _key() -> str:
    """按优先级找 DeepSeek key。"""
    # ① 中枢设置页
    try:
        from common import SETTINGS_JSON
        s = json.loads(SETTINGS_JSON.read_text(encoding="utf-8"))
        k = (s.get("ai") or {}).get("deepseek_key", "")
        if k:
            return k.strip()
    except Exception:  # noqa: BLE001
        pass
    # ② hermes / dsh 的 .env
    for env in (
        Path(r"D:\agent\hermes\.env"),
        Path(os.environ.get("USERPROFILE", "")) / ".dsh" / ".env",
        Path(os.environ.get("LOCALAPPDATA", "")) / "hermes" / ".env",
    ):
        try:
            if not env.is_file():
                continue
            for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if s.startswith("DEEPSEEK_API_KEY="):
                    v = s.split("=", 1)[1].strip().strip('"').strip("'")
                    if v:
                        return v
        except Exception:  # noqa: BLE001
            continue
    return os.environ.get("DEEPSEEK_API_KEY", "").strip()


def _ask(pairs: List[Dict]) -> Dict[str, bool]:
    """一次请求判一批。返回 `{word: ok}`。"""
    key = _key()
    if not key:
        raise RuntimeError("没有可用的 DeepSeek Key（设置页 / hermes .env / 环境变量都没找到）")

    payload = [{"word": p["word"], "cn": p["cn"]} for p in pairs]
    user = (
        "判断下列英文单词的中文释义是否正确：\n"
        + json.dumps(payload, ensure_ascii=False)
        + '\n\n只回 JSON：对的写 true，错的写 {"ok": false, "right": "正确释义"}'
    )
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user},
        ],
        "temperature": 0,
        "max_tokens": 1200,
    }
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "") or ""

    # 容错：模型偶尔会包一层 ```json
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.S)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise RuntimeError("模型没回 JSON：%s" % text[:120])
    try:
        raw = json.loads(m.group(0))
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("模型回的 JSON 解析不了：%s" % exc)

    out: Dict[str, Dict] = {}
    for k, v in raw.items():
        word = str(k).strip()
        if isinstance(v, bool):
            out[word] = {"ok": v, "right": ""}
        elif isinstance(v, dict):
            ok = v.get("ok")
            if isinstance(ok, str):
                ok = ok.strip().lower() in ("true", "1", "yes", "对", "正确")
            out[word] = {"ok": bool(ok), "right": str(v.get("right") or "").strip()[:40]}
        elif isinstance(v, str):
            out[word] = {"ok": v.strip().lower() in ("true", "1", "yes", "对", "正确"), "right": ""}
    return out


def grade(words: List[Dict]) -> Dict:
    """批量判卷。`words` = `[{word, cn}]`（cn 已由调用方从 practice 里取好）。"""
    from . import english_reader as en

    todo = []
    skipped = 0
    for w in words:
        cn = str(w.get("cn") or "").strip()
        word = str(w.get("word") or "").strip()
        if not word or not cn or cn.startswith("填中文"):
            skipped += 1
            continue
        todo.append({"word": word, "cn": cn})

    if not todo:
        return {"ok": False, "reason": "nothing_to_grade", "skipped": skipped,
                "detail": "没有填了中文的词可以判"}

    verdict: Dict[str, bool] = {}
    errors: List[str] = []
    for i in range(0, len(todo), BATCH):
        chunk = todo[i: i + BATCH]
        try:
            verdict.update(_ask(chunk))
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc)[:160])

    if not verdict:
        return {"ok": False, "reason": "api_failed", "errors": errors, "skipped": skipped}

    # 写回 practice：ok + 判错时的正确释义（原本填的中文一个字不动）
    for word, rec in verdict.items():
        try:
            en.practice_set("", word, None, rec.get("ok"), rec.get("right") or None)
        except Exception:  # noqa: BLE001
            pass

    good = sum(1 for v in verdict.values() if v.get("ok"))
    return {
        "ok": True,
        "graded": len(verdict),
        "correct": good,
        "wrong": len(verdict) - good,
        "skipped": skipped,
        "pending": len(todo) - len(verdict),
        "errors": errors,
    }

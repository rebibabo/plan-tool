"""JSON 数据文件的读写封装。

后端和 AI（Claude Code）读写同一份 JSON，把「读 / 写 / 加锁」集中在这里，
保证三方对齐同一套约定：文件位置、原子写、进程内锁。
"""

import json
import os
import threading
from pathlib import Path
from typing import Any

# 数据文件固定在工具目录根，与 backend/、frontend/ 同级。
DATA_PATH = Path(__file__).resolve().parent.parent / "data.json"

# 进程内锁：防止并发请求同时写文件把数据写花。
_lock = threading.Lock()

# 默认结构，用于文件不存在时兜底初始化。
_EMPTY = {"tasks": [], "weeklyGoal": None}


def _ensure_file() -> None:
    """文件不存在时初始化一个空结构，避免后续读到空文件报错。"""
    if not DATA_PATH.exists():
        write(_EMPTY)


def read() -> dict[str, Any]:
    """读取整个 JSON，返回 dict。文件缺失时返回空结构。"""
    with _lock:
        if not DATA_PATH.exists():
            return dict(_EMPTY)
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)


def write(data: dict[str, Any]) -> None:
    """原子写：先写临时文件，再 os.replace 替换，避免写到一半崩溃产生坏 JSON。"""
    with _lock:
        DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = DATA_PATH.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, DATA_PATH)

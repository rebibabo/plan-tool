"""JSON 数据文件的读写封装。

后端和 AI（Claude Code）读写同一份 JSON，把「读 / 写 / 加锁」集中在这里，
所有写入方用 serialized 保护从读取到替换的完整事务。
"""

import json
import os
import threading
import time
from functools import wraps
from pathlib import Path
from typing import Any

# 数据文件固定在工具目录根，与 backend/、frontend/ 同级。
DATA_PATH = Path(__file__).resolve().parent.parent / "data.json"

_lock = threading.RLock()

# 默认结构，用于文件不存在时兜底初始化。
def serialized(fn):
    """跨进程互斥。锁独立于被原子替换的 JSON，进程退出时由系统释放。"""
    @wraps(fn)
    def guarded(*args, **kwargs):
        DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _lock, DATA_PATH.with_suffix(".json.lock").open("a+b") as handle:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                deadline = time.monotonic() + 3
                while True:
                    try:
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise
                        time.sleep(0.025)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX)
            return fn(*args, **kwargs)
    return guarded


def read() -> dict[str, Any]:
    """读取整个 JSON，返回 dict。文件缺失时返回空结构。"""
    with _lock:
        if not DATA_PATH.exists():
            return {"tasks": [], "weeklyGoal": None}
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)


def write(data: dict[str, Any]) -> None:
    """原子写：先写临时文件，再 os.replace 替换，避免写到一半崩溃产生坏 JSON。"""
    with _lock:
        DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = DATA_PATH.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        # Windows may briefly deny replacement while another client reads the file.
        for attempt in range(10):
            try:
                os.replace(tmp, DATA_PATH)
                return
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.025)

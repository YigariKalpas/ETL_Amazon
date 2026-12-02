# -*- coding: utf-8 -*-
"""【KEY-117】阻止系统休眠（用户态，无需管理员权限）。

背景：实测 2026-11-11 出现 5.6 小时空白（14:09 -> 19:46），正是机器休眠导致爬虫停摆。
powercfg /change 需要管理员权限（实测被拒），改用 Win32 SetThreadExecutionState：
  ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED(可选)
进程退出后系统自动恢复原电源策略，不需要清理。

用法（作为库）：
    from keep_awake import keep_awake
    stop = keep_awake()      # 返回 stop() 用于恢复
非 Windows 平台为空操作。
"""
from __future__ import annotations

import sys
import threading
import time

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _set(state: int) -> bool:
    try:
        import ctypes
        return bool(ctypes.windll.kernel32.SetThreadExecutionState(state))
    except Exception:
        return False


def keep_awake(renew_seconds: float = 30.0, display: bool = False):
    """在后台线程里周期性续期"系统需要保持唤醒"标志，返回 stop()。"""
    if not sys.platform.startswith("win"):
        return lambda: None
    flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | (2 if display else 0)  # 2 = ES_DISPLAY_REQUIRED
    if not _set(flags):
        return lambda: None
    stop_evt = threading.Event()

    def loop():
        while not stop_evt.wait(renew_seconds):
            _set(flags)

    th = threading.Thread(target=loop, name="keep-awake", daemon=True)
    th.start()

    def stop():
        stop_evt.set()
        _set(ES_CONTINUOUS)

    return stop

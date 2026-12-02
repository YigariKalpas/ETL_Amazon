# -*- coding: utf-8 -*-
"""由 Windows 计划任务拉起的守卫进程：守护 duty_cycle，异常退出后自动重启。

用法（计划任务 / 手工均可）：
    python crawler/run_duty_supervised.py --clash-proxy http://127.0.0.1:7903

停止：写 data/staging/duty.stop，守卫会在本轮结束后退出。
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime

ROOT = r"E:\ETL_Amazon"
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
STOP = os.path.join(ROOT, "data", "staging", "duty.stop")
LOG = os.path.join(ROOT, "logs", "duty_supervisor.log")
TMP = os.path.join(ROOT, ".tmp", "sqltmp")


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write("[%s] %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))


def main():
    os.makedirs(TMP, exist_ok=True)
    env = dict(os.environ)
    env.update({"TEMP": TMP, "TMP": TMP, "SQLITE_TMPDIR": TMP, "PYTHONIOENCODING": "utf-8"})

    args = sys.argv[1:]
    if not args:
        # v3 突发窗口策略：4 出口并行、单轮 20 分钟、每轮换节点、OFF 30~60 分钟
        args = ["--ports", "7901,7902,7903,7904",
                "--on-min", "20", "--rotate-min", "7", "--concurrency", "4", "--rate", "1.5",
                "--cooldown", "300", "--threshold", "4", "--max-tries", "6",
                "--ingest-every", "2", "--tag-prefix", "b",
                "--prefer-nodes", "美国aw2,中转线路1-新加坡6,中转线路1-韩国4,中转线路1-日本2,中转线路1-香港HKT2"]

    restarts = 0
    while True:
        if os.path.isfile(STOP):
            log("stop file present before start; exit")
            return 0
        cmd = [PY, os.path.join(ROOT, "crawler", "duty_burst.py")] + args
        log("start duty (restart #%d): %s" % (restarts, " ".join(cmd[1:])))
        t0 = time.time()
        p = subprocess.Popen(cmd, cwd=ROOT, env=env,
                             stdout=open(os.path.join(ROOT, "logs", "duty_burst.log"), "ab"),
                             stderr=subprocess.STDOUT)
        rc = p.wait()
        dur = time.time() - t0
        log("duty exited rc=%s after %.0f s" % (rc, dur))
        if os.path.isfile(STOP):
            log("stop file present; supervisor exit")
            return 0
        if rc == 0 and dur > 3600:
            # 正常结束（例如 pending 清空）也重启一次，避免提前停工
            pass
        restarts += 1
        if restarts > 200:
            log("too many restarts; exit")
            return 1
        time.sleep(60)


if __name__ == "__main__":
    sys.exit(main())

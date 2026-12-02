# -*- coding: utf-8 -*-
"""【KEY-104】以实测限流预算为基准，估算全量采集所需时间（只读本地数据）。

实测依据（design/Stage0_采集结果与限流观察.md）：
  - 站点限额是**请求数预算**：3 s 间隔约 133 次、10 s 约 190 次后出现验证页；
  - 站点 30 分钟内可承受约 150-190 次请求（= 300-380 请求/小时）；
  - 每次成功平均消耗 1.42 次请求（含 not_found/parse_failed/重试/验证页）。

用法：
  python crawler/eta_plan.py
  python crawler/eta_plan.py --days 10
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sqlite3

ROOT = r"E:\ETL_Amazon"
LIST = os.path.join(ROOT, "data", "crawler", "product_list.csv")
DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
EFF = os.path.join(ROOT, "data", "staging", "efficiency.json")

# 实测预算（请求 / 30 分钟窗口）
BUDGET_PER_30MIN = 190
BUDGET_REQ_PER_HOUR = BUDGET_PER_30MIN * 2


def counts():
    total = 0
    with io.open(LIST, encoding="utf-8-sig", newline="") as fh:
        for _ in csv.DictReader(fh):
            total += 1
    st = {}
    if os.path.isfile(DB):
        conn = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
        try:
            for k, v in conn.execute("SELECT status, COUNT(*) FROM product_page GROUP BY 1"):
                st[k] = v
        finally:
            conn.close()
    done = sum(st.values())
    return total, st, max(0, total - done)


def req_per_success():
    if os.path.isfile(EFF):
        try:
            d = json.load(io.open(EFF, encoding="utf-8"))
            if d.get("requests_per_success"):
                return float(d["requests_per_success"])
        except (OSError, ValueError):
            pass
    return 1.42


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=10.0, help="目标天数")
    ap.add_argument("--budget", type=int, default=BUDGET_PER_30MIN)
    args = ap.parse_args()

    total, st, pending = counts()
    rps = req_per_success()
    rate = st.get("success", 0) / max(1, sum(st.values()))
    budget_h = args.budget * 2
    eff_delay = 3600.0 / budget_h

    print("产品总数            = %d" % total)
    print("已采集（任意终态）  = %d  %s" % (sum(st.values()), dict(sorted(st.items()))))
    print("待采集（pending）   = %d" % pending)
    print("阶段成功率          = %.1f%%" % (100.0 * rate))
    print("每次成功消耗请求    = %.2f" % rps)
    print("实测预算            = %d 次 / 30min  =>  %.0f 请求/小时  =>  有效间隔 %.1f s"
          % (args.budget, budget_h, eff_delay))
    print()
    print("%-10s %-12s %-14s %-12s %s" % ("间隔", "请求/小时", "成功/小时", "剩余耗时", "说明"))
    for d in (3, 5, 7, 10, 14, 20):
        req_h = min(3600.0 / d, budget_h)          # 受限流预算封顶
        suc_h = req_h / rps
        days = pending / suc_h / 24.0 if suc_h else float("inf")
        note = "未超预算" if 3600.0 / d <= budget_h else "超预算，被限流后实际更低"
        print("%-10s %-12.0f %-14.1f %-12s %s" % ("%ds" % d, req_h, suc_h, "%.1f 天" % days, note))
    print()

    need_suc_h = pending / max(0.1, args.days) / 24.0
    need_req_h = need_suc_h * rps
    need_delay = 3600.0 / need_req_h
    print("== 目标核对：%.0f 天完成剩余 %d 页 ==" % (args.days, pending))
    print("需要成功/小时 = %.0f，需要请求/小时 = %.0f，等效间隔 = %.2f s"
          % (need_suc_h, need_req_h, need_delay))
    print("实测预算上限  = %.0f 请求/小时" % budget_h)
    if need_req_h <= budget_h:
        print("结论：目标在实测预算内，可行。")
        return 0
    ratio = need_req_h / budget_h
    pages = int(budget_h * 24 * args.days / rps)
    print("结论：目标需要 %.1f 倍于站点实测预算，**合规限速下不可行**。" % ratio)
    print("      %.0f 天内在实测预算内可采集约 %d 页（%.1f%% 全量），达到全量约需 %.1f 天。"
          % (args.days, pages, 100.0 * pages / total, pending / (budget_h / rps) / 24.0))
    # 按评论数优先时的覆盖率
    prio = os.path.join(ROOT, "data", "crawler", "priority_list.csv")
    if os.path.isfile(prio):
        with io.open(prio, encoding="utf-8-sig", newline="") as fh:
            rc = [(r.get("review_count") or "0") for r in csv.DictReader(fh)]
        try:
            vals = [int(x) for x in rc]
        except ValueError:
            vals = []
        if vals:
            tot = sum(vals)
            cov = sum(vals[:pages])
            print("      若按评论数优先采集：%d 页可覆盖 **%.1f%%** 的评论（%d / %d）。"
                  % (pages, 100.0 * cov / max(1, tot), cov, tot))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

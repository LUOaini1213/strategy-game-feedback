"""「突然变多」的报警规则，和一个常见做法的对照。"""
from __future__ import annotations

import math

from .stats import fisher_more

DEFAULT = {"weeks_before": 8, "p_max": 0.01, "min_hits": 3, "min_ratio": 2.0, "min_now": 10, "min_before": 30}


def check(k_now: int, n_now: int, k_before: int, n_before: int, cfg: dict = DEFAULT) -> dict:
    """一个标签这一周要不要报警。返回结论和理由，理由直接写进周报。"""
    if n_now < cfg["min_now"] or n_before < cfg["min_before"]:
        return {"alert": False, "reason": "评论太少", "p": None, "ratio": None}
    p = fisher_more(k_now, n_now, k_before, n_before)
    share, base = k_now / n_now, k_before / n_before
    ratio = math.inf if base == 0 and k_now else (share / base if base else None)
    ok = k_now >= cfg["min_hits"] and p < cfg["p_max"] and ratio is not None and ratio >= cfg["min_ratio"]
    return {"alert": ok, "reason": "突然变多" if ok else "没有明显变化", "p": p, "ratio": ratio}


def two_sigma(shares_before: list[float], share_now: float) -> bool:
    """对照：超过前几周平均值加两倍标准差就报警。很多现成的监控就是这么做的。"""
    n = len(shares_before)
    if n < 2:
        return False
    mean = sum(shares_before) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in shares_before) / (n - 1))
    return share_now > mean + 2 * sd

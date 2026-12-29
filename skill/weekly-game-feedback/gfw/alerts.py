"""两种报警：某一类的占比突然变多，评论的总条数突然变多。另外有一个常见做法的对照。

占比报警要靠前几周攒够评论才能判断。评论本来就少的游戏，平时一周一两条，出了大事一天来五十条，
占比那条规则反而会说「评论太少」。所以另外看总条数。
"""
from __future__ import annotations

import math

from .stats import fisher_more

DEFAULT = {"weeks_before": 8, "p_max": 0.01, "min_hits": 3, "min_ratio": 2.0, "min_now": 10, "min_before": 30,
           "volume_min_now": 10, "volume_ratio": 3.0}


def check(k_now: int, n_now: int, k_before: int, n_before: int, cfg: dict = DEFAULT) -> dict:
    """一个标签这一周要不要报警。返回结论和理由，理由直接写进周报。"""
    if n_now < cfg["min_now"] or n_before < cfg["min_before"]:
        return {"alert": False, "reason": "评论太少", "p": None, "ratio": None}
    p = fisher_more(k_now, n_now, k_before, n_before)
    share, base = k_now / n_now, k_before / n_before
    ratio = math.inf if base == 0 and k_now else (share / base if base else None)
    ok = k_now >= cfg["min_hits"] and p < cfg["p_max"] and ratio is not None and ratio >= cfg["min_ratio"]
    return {"alert": ok, "reason": "突然变多" if ok else "没有明显变化", "p": p, "ratio": ratio}


def check_volume(n_now: int, n_weeks: list[int], complete: bool, cfg: dict = DEFAULT) -> dict:
    """评论总条数有没有突然变多。n_weeks 是前几周每周的条数，没有评论的周写 0。

    complete 表示前几周的评论都取到了。没取全就不判断，不然会把「没取到」当成「本来就少」。
    """
    usual = sum(n_weeks) / len(n_weeks) if n_weeks else 0.0
    if not complete:
        return {"alert": False, "usual": usual, "reason": "前几周没有取全，或者游戏刚上架，不判断"}
    ok = n_now >= cfg["volume_min_now"] and n_now >= cfg["volume_ratio"] * usual
    return {"alert": ok, "usual": usual, "reason": "评论总数突然变多" if ok else "评论总数没有明显变化"}


def two_sigma(shares_before: list[float], share_now: float) -> bool:
    """对照：超过前几周平均值加两倍标准差就报警。很多现成的监控就是这么做的。"""
    n = len(shares_before)
    if n < 2:
        return False
    mean = sum(shares_before) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in shares_before) / (n - 1))
    return share_now > mean + 2 * sd

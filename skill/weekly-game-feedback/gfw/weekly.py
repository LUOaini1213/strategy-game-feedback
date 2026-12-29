"""把一条条带标签的评论汇总成每周的数。所有数字都在这里由程序算，模型不参与。"""
from __future__ import annotations

import datetime as dt

from . import alerts
from .stats import wilson


def monday(date: str) -> str:
    """这一天所在那一周的周一。"""
    d = dt.date.fromisoformat(date)
    return (d - dt.timedelta(days=d.weekday())).isoformat()


def shift(week: str, weeks: int) -> str:
    return (dt.date.fromisoformat(week) + dt.timedelta(weeks=weeks)).isoformat()


def by_week(rows: list[dict], labels: list[str]) -> dict[str, dict]:
    """{周一: {n, 各标签条数}}。rows 每条要有 date 和 labels（标签列表）。"""
    out: dict[str, dict] = {}
    for r in rows:
        w = out.setdefault(monday(r["date"]), {"n": 0, **{x: 0 for x in labels}})
        w["n"] += 1
        for x in set(r["labels"]):
            w[x] += 1
    return out


def before(table: dict, week: str, label: str, weeks_before: int) -> tuple[int, int, list[float]]:
    """前几周合计：这类几条、一共几条、每周占比（没有评论的周跳过）。"""
    k = n = 0
    shares = []
    for i in range(1, weeks_before + 1):
        w = table.get(shift(week, -i))
        if w and w["n"]:
            k, n = k + w[label], n + w["n"]
            shares.append(w[label] / w["n"])
    return k, n, shares


def summarise(rows: list[dict], week: str, labels: list[str], cfg: dict = alerts.DEFAULT) -> dict:
    """一个游戏一周的全部数字：每类占比、区间、和前几周比、要不要报警。"""
    table = by_week(rows, labels)
    now = table.get(week, {"n": 0, **{x: 0 for x in labels}})
    this = [r for r in rows if monday(r["date"]) == week]
    items = []
    for x in labels:
        k0, n0, _ = before(table, week, x, cfg["weeks_before"])
        lo, hi = wilson(now[x], now["n"])
        items.append({"label": x, "k": now[x], "share": now[x] / now["n"] if now["n"] else None, "low": lo, "high": hi,
                      "k_before": k0, "n_before": n0, "share_before": k0 / n0 if n0 else None,
                      **alerts.check(now[x], now["n"], k0, n0, cfg)})
    items.sort(key=lambda d: (-d["k"], labels.index(d["label"])))
    stars = [r["stars"] for r in this]
    return {"week": week, "end": (dt.date.fromisoformat(week) + dt.timedelta(days=6)).isoformat(),
            "n": now["n"], "mean_stars": sum(stars) / len(stars) if stars else None,
            "low_star_share": sum(s <= 2 for s in stars) / len(stars) if stars else None,
            "no_problem": sum(not r["labels"] for r in this), "items": items,
            "versions": sorted({r.get("version") or "未知" for r in this})}

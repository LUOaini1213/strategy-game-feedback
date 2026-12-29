"""把算好的数字填进周报模板。数字全部来自 weekly.summarise，这里不再计算。"""
from __future__ import annotations

import math

METHOD_NAME = {"rules": "关键词规则分类", "model": "本机小模型分类，每个标签都核对过原文依据", "hybrid": "关键词规则加本机小模型分类"}


def pct(x: float | None, digits: int = 0) -> str:
    return "没有数据" if x is None else f"{x * 100:.{digits}f}%"


def chance(p: float) -> str:
    return "小于 0.1%" if p < 0.001 else pct(p, 1)


def times(ratio: float | None) -> str:
    if ratio is None:
        return ""
    return "之前没有出现过" if math.isinf(ratio) else f"是之前的 {ratio:.1f} 倍"


def table(s: dict, names: dict, weak: set[str]) -> str:
    rows = ["| 问题 | 条数 | 占比 | 可能的范围 | 前几周占比 | 变化 |", "|---|---|---|---|---|---|"]
    for it in s["items"]:
        mark = "（要人看过再用）" if it["label"] in weak else ""
        now = "**突然变多**" if it["alert"] else it["reason"]
        rows.append(f"| {names[it['label']]}{mark} | {it['k']} | {pct(it['share'])} | {pct(it['low'])} 到 {pct(it['high'])} "
                    f"| {pct(it['share_before'])} | {now} |")
    return "\n".join(rows)


def headline(s: dict, names: dict) -> str:
    if not s["n"]:
        return "这一周没有抓到评论。"
    top = [it for it in s["items"] if it["k"] > 0][:1]
    if not top:
        return f"{s['n']} 条评论里没有人提到具体问题。"
    t = top[0]
    text = (f"{s['n']} 条评论里，提到最多的是「{names[t['label']]}」，{t['k']} 条，占 {pct(t['share'])}"
            f"（可能的范围 {pct(t['low'])} 到 {pct(t['high'])}）。")
    if s["volume"]["alert"]:
        text = f"**评论总数突然变多：这一周 {s['n']} 条，平时一周约 {s['volume']['usual']:.0f} 条。**" + text
    up = [names[it["label"]] for it in s["items"] if it["alert"]]
    if up:
        return text + "突然变多的有：" + "、".join(f"「{x}」" for x in up) + "。"
    if all(it["reason"] == "评论太少" for it in s["items"]):
        return text + "评论太少，不判断有没有突然变多。"
    return text + "没有哪一类突然变多。"


def actions(s: dict, names: dict, checks: dict) -> str:
    up = [it for it in s["items"] if it["alert"]]
    v = s["volume"]
    first = [f"- **评论总数突然变多**：这一周 {s['n']} 条，前几周平均每周 {v['usual']:.1f} 条。多半出了一件大家都在说的事，"
             "今天先把这一周的原文全部读一遍，再看下面哪几类最多。"] if v["alert"] else []
    if not up and not first and all(it["reason"] == "评论太少" for it in s["items"]):
        return f"评论太少，看不出有没有突然变多，**这不等于没有问题**。这一周只有 {s['n']} 条，直接把原文读一遍最快。"
    if not up and not first:
        return "没有报警。按平时的节奏处理，不用因为这份报告临时加人。"
    return "\n".join(first + [f"- **{names[it['label']]}**：这一周 {it['k']} 条，占 {pct(it['share'])}，{times(it['ratio'])}"
                     f"（碰巧这么多的机会 {chance(it['p'])}）。先查：{checks.get(it['label'], '翻一翻这几条评论的原文')}。"
                     for it in up])


def examples(items: list[dict], names: dict, note: str) -> str:
    if not items:
        return "这一周没有可用的例子。"
    rows = [note, ""]
    rows += [f"- {e['date']}，{e['stars']} 星，{'、'.join(names[x] for x in e['labels']) or '没有打上标签'}：{e['text']}" for e in items]
    return "\n".join(rows)


def missing_note(gaps, first_week: str, end: str) -> list[str]:
    """这一周和用来比较的前几周里，如果有没取到的页，在报告里说清楚。"""
    hit = [(a, b) for a, b in gaps if a <= end and b >= first_week]
    text = "、".join(f"{a} 到 {'现在' if b.startswith('9999') else b}" for a, b in hit)
    return [f"评论没有取全：{text} 之间缺了一部分，这几周的条数偏少，占比也可能不准。先补齐再下结论。"] if hit else []


def render(template: str, s: dict, *, game: str, labels: dict, cfg: dict, method: str, weak=(), examples_md: str = "",
           caveats: list[str] = ()) -> str:
    names = {k: v["name"] for k, v in labels.items()}
    checks = {k: v["check"] for k, v in labels.items() if v.get("check")}
    fill = {"game": game, "week": s["week"], "end": s["end"], "n": s["n"],
            "mean_stars": "没有数据" if s["mean_stars"] is None else f"{s['mean_stars']:.1f}",
            "low_star": pct(s["low_star_share"]), "no_problem": s["no_problem"],
            "headline": headline(s, names), "actions": actions(s, names, checks), "table": table(s, names, set(weak)),
            "examples": examples_md, "caveats": "\n".join(f"- {c}" for c in caveats), "method": method,
            "weeks_before": cfg["weeks_before"], "p_max": pct(cfg["p_max"]), "min_hits": cfg["min_hits"],
            "min_ratio": f"{cfg['min_ratio']:g}", "min_now": cfg["min_now"], "min_before": cfg["min_before"],
            "volume_min_now": cfg["volume_min_now"], "volume_ratio": f"{cfg['volume_ratio']:g}", "volume_note": s["volume"]["reason"]}
    out = template
    for k, v in fill.items():
        out = out.replace("{{" + k + "}}", str(v))
    if "{{" in out:
        raise ValueError("模板里有没填上的空：" + out[out.index("{{"):][:40])
    return out

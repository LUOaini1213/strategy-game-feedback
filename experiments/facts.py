"""把 results/ 和 data/ 里的结果变成说明文字要用的数和表。说明、周报样例和网页里的数都从这里来。"""
from __future__ import annotations

import csv

import yaml
from common import DATA, RESULTS, SKILL, load_json

from gfw import alerts, llm, report, weekly

LABELS = llm.load_labels(SKILL / "config")
NAMES = {k: v["name"] for k, v in LABELS.items()}
GAMES = {**yaml.safe_load((SKILL / "config" / "games.yaml").read_text(encoding="utf-8"))["games"],
         **yaml.safe_load((DATA / "newgame.yaml").read_text(encoding="utf-8"))["games"]}
MODEL_NAME = {"qwen3.5-4b": "qwen3.5:4b", "gemma3-4b": "gemma3:4b", "phi4-mini-3.8b": "phi4-mini:3.8b", "qwen2.5-3b": "qwen2.5:3b"}
WAY = {"fallback": "关键词命中就用关键词，没命中才问模型", "union": "两边任一边说有就算有", "both": "两边都说有才算",
       "per_label": "每一类用调试段上更好的那一边"}
MIN_GOLD = 10

pct = report.pct


def f2(x) -> str:
    return "算不了" if x is None else f"{x:.2f}"


def ci2(c) -> str:
    return f"{c[0]:.2f} 到 {c[1]:.2f}"


def signed(x) -> str:
    return "0.00" if round(abs(x), 2) == 0 else f"{'+' if x > 0 else '−'}{abs(x):.2f}"


def md(head: list[str], rows: list[list]) -> str:
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def labeled() -> list[dict]:
    with open(DATA / "labeled.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [{**r, "stars": int(r["stars"]), "labels": r["labels"].split()} for r in rows if r["labels"] != "?"]


def examples(rows: list[dict], para: dict) -> list[dict]:
    """转述的例子：日期、星级和标签从标签表里按编号取，不手写。"""
    by = {r["key"][:6]: r for r in rows if r["game"] == para["game"]}
    return [{"date": by[e["key"]]["date"], "stars": by[e["key"]]["stars"], "labels": by[e["key"]]["labels"], "text": e["text"]}
            for e in para["examples"]]


def load() -> dict:
    names = {"dev": "eval_dev", "test": "eval_test", "new": "eval_newgame", "choice": "choice_dev", "agree": "agreement",
             "alerts": "alerts", "basics": "llm_basics", "mut": "mutation", "all": "health_all", "rerun": "rerun_check", "relabel": "relabel60", "trained": "trained"}
    out = {k: load_json(RESULTS / f"{v}.json") for k, v in names.items()}
    out["pick"], out["pull"] = load_json(DATA / "choices.json"), load_json(DATA / "pull_summary.json")
    out["real"] = load_json(DATA / "alert_review.json")
    out["author"] = load_json(RESULTS / "author.json") if (RESULTS / "author.json").exists() else None
    return out


def three(d: dict, split: str) -> list[tuple[str, str, dict]]:
    """检验段上的三种做法：(编号, 显示名, 成绩)。"""
    m, c = d[split]["methods"], d["pick"]
    return [("rules", "关键词规则", m[f"rules_{c['rules']}"]), ("model", "本机小模型", m[c["model"]]),
            ("hybrid", "规则加小模型", m[f"hybrid_{c['hybrid']}"])]


def used(d: dict) -> tuple[str, str, dict]:
    """周报实际用的做法：检验段上按事先定的门槛推荐的那一种。"""
    return next(x for x in three(d, "test") if x[0] == d["test"]["recommended"])


def weak(d: dict) -> list[str]:
    """周报用的做法在检验段上查全或查准低于 0.6 的类，和标准答案太少、说不准的类。"""
    s = used(d)[2]["labels"]
    return [x for x in LABELS if s[x]["n_gold"] < MIN_GOLD or (s[x]["recall"] or 0) < 0.6 or (s[x]["precision"] or 0) < 0.6]


def label_table(d: dict, split: str) -> str:
    cols = three(d, split)
    rows = []
    for x in LABELS:
        n = d[split]["gold_counts"][x]
        rows.append([NAMES[x] + ("（太少）" if n < MIN_GOLD else ""), n]
                    + [f"{pct(s['labels'][x]['recall'])} / {pct(s['labels'][x]['precision'])}" for _, _, s in cols])
    return md(["问题", "标准答案条数"] + [f"{n}：查全 / 查准" for _, n, _ in cols], rows)


def overall_table(d: dict, split: str) -> str:
    rows = [[n, f"{f2(s['macro_f1'])}（{ci2(s['macro_ci'])}）", f"{f2(s['micro_f1'])}（{ci2(s['micro_ci'])}）", pct(s["false_alarm_on_clean"])]
            for _, n, s in three(d, split)]
    return md(["做法", "宏平均 F1（95% 区间）", "微平均 F1（95% 区间）", "没有问题的评论被打了标签"], rows)


def prompt_rows(d: dict) -> list[list[str]]:
    rows = []
    base = d["pick"]["model"].split("__")[0]
    for v in ("v1", "v2", "v3", "v4"):
        p, s, h = llm.load_prompt(SKILL / "prompts" / f"{v}.md"), d["dev"]["methods"][f"{base}__{v}"], d["dev"]["health"][f"{base}__{v}"]
        rows.append([f"第 {v[1]} 版", p["change"], p["why"], f2(s["macro_f1"]), f2(s["micro_f1"]), pct(s["false_alarm_on_clean"]),
                     f"{h['made_up']} / {h['quotes']}", f"{h['seconds_median']:.1f} 秒"])
    return rows


PROMPT_HEAD = ["版本", "改了什么", "为什么", "宏平均 F1", "微平均 F1", "没问题的被打标签", "没过关的依据", "每条用时"]


def in_gap(start: str, end: str, gaps: list) -> bool:
    """这段日期里有没有没取到的页。"""
    return any(a <= end and b >= start for a, b in gaps)


def weeks_for_page(rows: list[dict], cfg: dict, pull: dict) -> list[dict]:
    """每个游戏所有够条数的周，算好占比、区间和报警。"""
    out = []
    for g in dict.fromkeys(r["game"] for r in rows):
        sub = [r for r in rows if r["game"] == g]
        table, ws = weekly.by_week(sub, list(LABELS)), []
        for w in sorted(table):
            before = sum(table[weekly.shift(w, -i)]["n"] for i in range(1, cfg["weeks_before"] + 1) if weekly.shift(w, -i) in table)
            s = weekly.summarise(sub, w, list(LABELS), cfg, pull[g]["gaps"])
            if table[w]["n"] < cfg["min_now"] or (before < cfg["min_before"] and not s["volume"]["alert"]):
                continue
            ws.append({"w": w, "end": s["end"], "n": s["n"], "gap": in_gap(w, s["end"], pull[g]["gaps"]), "headline": report.headline(s, NAMES).replace("**", ""),
                       "volume": round(s["volume"]["usual"], 1) if s["volume"]["alert"] else None,
                       "items": [{"id": i["label"], "k": i["k"], "share": round(i["share"], 4), "lo": round(i["low"], 4),
                                  "hi": round(i["high"], 4), "base": None if i["share_before"] is None else round(i["share_before"], 4), "alert": i["alert"],
                                  "reason": i["reason"]} for i in s["items"]]})
        if ws:
            out.append({"id": g, "name": GAMES[g]["name"], "weeks": ws})
    return out


def volume(d: dict, per_week: int, base: float, which: str = "volume") -> float:
    return next(r["found"] for r in d["alerts"][which] if r["per_week"] == per_week and r["usual_share"] == base)


def false_alarms(d: dict, key: str) -> tuple[float, float, float]:
    """各游戏的误报率：按模拟份数加权的平均、最低、最高。key 写成 by_day/ours 这样，就取「整天打乱」那一组。"""
    g = [v for v in d["alerts"]["games"].values() if "reports_simulated" in v]
    n = sum(v["reports_simulated"] for v in g)
    vals = [v["by_day"][key.split("/")[1]] if "/" in key else v[key] for v in g]
    return sum(x * v["reports_simulated"] for x, v in zip(vals, g)) / n, min(vals), max(vals)


CFG = alerts.DEFAULT

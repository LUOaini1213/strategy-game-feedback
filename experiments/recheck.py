"""另写一遍算法，把主要数字再算一次，和 results/ 里的比。不引用技能包里的统计代码，只用标准库。

    python experiments/recheck.py        # 有一个对不上就报错退出
"""
import csv
import datetime as dt
import json
from fractions import Fraction
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA, RESULTS = ROOT / "data", ROOT / "results"


def table(name):
    with open(DATA / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def js(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def f1_scores(gold: dict, pred: dict, labels) -> dict:
    out = {}
    for x in labels:
        tp = sum(x in gold[k] and x in pred[k] for k in gold)
        wrong = sum((x in gold[k]) != (x in pred[k]) for k in gold)
        out[x] = Fraction(2 * tp, 2 * tp + wrong) if tp or wrong else None
    return out


def fisher(k, n, k0, n0) -> Fraction:
    """整数算的精确检验，不用对数，没有舍入误差。"""
    hits, total = k + k0, n + n0
    good = sum(comb(hits, i) * comb(total - hits, n - i) for i in range(k, min(hits, n) + 1))
    return Fraction(good, comb(total, n))


def close(a, b, what, problems):
    if abs(float(a) - float(b)) > 1e-9:
        problems.append(f"{what}：{float(a)} 和 {float(b)}")


def main():
    problems, checked = [], 0
    pick = json.loads((DATA / "choices.json").read_text(encoding="utf-8"))
    labels = list(pick["per_label"])
    rule = {d["key"]: set(d["labels"].split()) for d in table(f"rules_{pick['rules']}.csv")}
    for split in ("dev", "test", "newgame"):
        gold = {d["key"]: set(d["labels"].split()) for d in table("gold.csv") if d["split"] == split}
        rows = [json.loads(x) for x in (DATA / "llm" / split / f"{pick['model']}.jsonl").read_text(encoding="utf-8").splitlines()]
        model = {r["key"]: set(r["final"]) for r in rows}
        both = {}
        for k in gold:
            r, m, how = rule[k], model[k], pick["hybrid"]
            both[k] = {"fallback": r if r else m, "union": r | m, "both": r & m,
                       "per_label": {x for x in r if pick["per_label"][x] == "rules"} | {x for x in m if pick["per_label"][x] == "model"}}[how]
        saved = js(f"eval_{split}.json")["methods"]
        for name, pred in ((f"rules_{pick['rules']}", rule), (pick["model"], model), (f"hybrid_{pick['hybrid']}", both)):
            each = f1_scores(gold, pred, labels)
            have = [v for v in each.values() if v is not None]
            close(sum(have) / len(have), saved[name]["macro_f1"], f"{split} {name} 宏平均 F1", problems)
            for x in labels:
                old = saved[name]["labels"][x]["f1"]
                if (each[x] is None) != (old is None):
                    problems.append(f"{split} {name} {x}：一边算得出，一边算不出")
                elif old is not None:
                    close(each[x], old, f"{split} {name} {x}", problems)
                checked += 1
        made = sum(q["check"] == "made_up" for r in rows for q in r["quotes"] if q["turn"] == 1)
        if made != js(f"eval_{split}.json")["health"][pick["model"]]["made_up"]:
            problems.append(f"{split} 编造条数对不上")
    # 报警：从标签表重新数每周条数，用整数算概率
    cfg = js("alerts.json")["config"]
    alerts = {(g, a["week"], a["label"]) for g, v in js("alerts.json")["games"].items() for a in v["real_alerts"]}
    mine, week = set(), dt.timedelta(days=7)
    gaps = {g: v["gaps"] for g, v in json.loads((DATA / "pull_summary.json").read_text(encoding="utf-8"))["games"].items()}
    jumps = {(g, a["week"], a["n"]) for g, v in js("alerts.json")["games"].items() for a in v["volume"]["alerts"]}
    my_jumps = set()
    rows = table("labeled.csv")
    for g in {r["game"] for r in rows}:
        labeled = all(r["labels"] != "?" for r in rows if r["game"] == g)
        cell = {}
        for r in rows:
            if r["game"] == g:
                d = dt.date.fromisoformat(r["date"])
                cell.setdefault(d - dt.timedelta(days=d.isoweekday() - 1), []).append(set(r["labels"].split()))
        first = min(dt.date.fromisoformat(r["date"]) for r in rows if r["game"] == g)
        for w, now in cell.items():
            start = w - cfg["weeks_before"] * week
            covered = first < start and not any(a <= w.isoformat() and b >= start.isoformat() for a, b in gaps[g])
            seen = sum(len(cell.get(w - i * week, [])) for i in range(1, cfg["weeks_before"] + 1))
            if covered and len(now) >= cfg["volume_min_now"] and len(now) * cfg["weeks_before"] >= cfg["volume_ratio"] * seen:
                my_jumps.add((g, w.isoformat(), len(now)))
            old = [x for i in range(1, cfg["weeks_before"] + 1) for x in cell.get(w - i * week, [])]
            if not labeled or len(now) < cfg["min_now"] or len(old) < cfg["min_before"]:
                continue
            for x in labels:
                k, k0 = sum(x in t for t in now), sum(x in t for t in old)
                if k >= cfg["min_hits"] and k * len(old) >= cfg["min_ratio"] * k0 * len(now) and fisher(k, len(now), k0, len(old)) < cfg["p_max"]:
                    mine.add((g, w.isoformat(), x))
                checked += 1
    if my_jumps != jumps:
        problems.append(f"总数报警对不上：{sorted(my_jumps ^ jumps)}")
    if mine != alerts:
        problems.append(f"报警对不上：{sorted(mine ^ alerts)}")
    print(f"另算一遍，核对 {checked} 个数，占比报警 {len(mine)} 次，总数报警 {len(my_jumps)} 次；对不上 {len(problems)} 处")
    for p in problems:
        print("  ", p)
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()

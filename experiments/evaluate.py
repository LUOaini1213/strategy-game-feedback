"""把各种做法和标准答案比。只用仓库里的文件，不需要评论原文，也不需要模型。

    python experiments/evaluate.py [dev] [test] [newgame]      # 不写就三段都算，写 results/eval_*.json
"""
import csv
import sys

import numpy as np
from common import DATA, RESULTS, SKILL, load_json, save_json, store

from gfw import classify, llm, stats

LABELS = list(llm.load_labels(SKILL / "config"))
CHOICE = DATA / "choices.json"
GAP = 0.05          # 看结果之前定的：更复杂的做法要高出这么多，而且区间不包含 0，才推荐它


def read_csv(path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def matrix(keys, by_key) -> np.ndarray:
    return np.array([[x in by_key[k] for x in LABELS] for k in keys], bool).reshape(len(keys), len(LABELS))


def split_labels(cell: str) -> set:
    return set(cell.split()) if cell else set()


def gold(split: str) -> dict[str, set]:
    return {d["key"]: split_labels(d["labels"]) for d in read_csv(DATA / "gold.csv") if d["split"] == split}


def rules(name: str) -> dict[str, set]:
    return {d["key"]: split_labels(d["labels"]) for d in read_csv(DATA / f"rules_{name}.csv")}


def model(split: str, name: str, checked: bool = True) -> dict[str, set] | None:
    p = DATA / "llm" / split / f"{name}.jsonl"
    if not p.exists():
        return None
    return {r["key"]: set(r["final"] if checked else (r["first"] or [])) for r in store.read_jsonl(p)}


def combine(way: str, rule: dict, mod: dict, keys, per_label: dict | None = None) -> dict[str, set]:
    """规则加小模型，用的是技能包里同一个合并函数。"""
    return {k: classify.merge(rule[k], mod[k], way, per_label) for k in keys}


def score(keys, g: dict, p: dict) -> dict:
    G, P = matrix(keys, g), matrix(keys, p)
    n = len(keys)
    return {"n": n, "macro_f1": stats.macro_f1(G, P), "macro_ci": stats.boot(lambda i: stats.macro_f1(G[i], P[i]), n),
            "micro_f1": stats.micro_f1(G, P), "micro_ci": stats.boot(lambda i: stats.micro_f1(G[i], P[i]), n),
            "exact": float((G == P).all(1).mean()), "false_alarm_on_clean": clean_rate(G, P),
            "labels": {x: stats.prf(G[:, j], P[:, j]) for j, x in enumerate(LABELS)}}


def clean_rate(G, P) -> float | None:
    """标准答案里没有任何问题的评论，被打上标签的比例。"""
    clean = ~G.any(1)
    return float(P[clean].any(1).mean()) if clean.any() else None


def diff(keys, g, a, b) -> dict:
    """b 比 a 高多少（宏平均 F1），同一批评论一起重抽样。"""
    G, A, B = matrix(keys, g), matrix(keys, a), matrix(keys, b)
    f = lambda i: stats.macro_f1(G[i], B[i]) - stats.macro_f1(G[i], A[i])       # noqa: E731
    return {"diff": f(np.arange(len(keys))), "ci": stats.boot(f, len(keys))}


def pick_per_label(keys, g, r, m) -> dict[str, str]:
    G, R, M = matrix(keys, g), matrix(keys, r), matrix(keys, m)
    f = lambda P, j: stats.prf(G[:, j], P[:, j])["f1"] or 0.0                   # noqa: E731
    return {x: "rules" if f(R, j) >= f(M, j) else "model" for j, x in enumerate(LABELS)}


def recommend(vs_rules: dict) -> str:
    """默认推荐关键词规则。小模型、规则加小模型达到门槛才换；两个都达到，选高出更多的。"""
    ok = {k: v["diff"] for k, v in vs_rules.items() if v["diff"] > GAP and v["ci"][0] > 0}
    return max(ok, key=ok.get) if ok else "rules"


def model_health(split: str, name: str) -> dict:
    """编造、格式错误、超时、重问的次数和比例。"""
    rows = store.read_jsonl(DATA / "llm" / split / f"{name}.jsonl")
    q1 = [q for r in rows for q in r["quotes"] if q["turn"] == 1]
    made = sum(q["check"] == "made_up" for q in q1)
    asked = [r for r in rows if r["requoted"]]
    sec = np.array([r["seconds"] for r in rows])
    return {"n": len(rows), "quotes": len(q1), "exact": sum(q["check"] == "exact" for q in q1),
            "loose": sum(q["check"] == "loose" for q in q1), "made_up": made,
            "why": {w: sum(q.get("why") == w for q in q1) for w in ("spliced", "script", "reworded", "from_prompt", "absent")},
            "made_up_rate": made / len(q1) if q1 else None, "made_up_ci": stats.wilson(made, len(q1)),
            "reviews_with_made_up": len(asked), "asked_again": len(asked),
            "labels_lost_after_check": sum(len(set(r["first"] or []) - set(r["final"])) for r in rows),
            "bad_format": sum(r["bad_format"] for r in rows), "calls": sum(r["calls"] for r in rows),
            "timeouts": sum(r["timeouts"] for r in rows), "errors": sum(r["errors"] for r in rows),
            "no_result": sum(r["status"] == "no_result" for r in rows),
            "seconds_median": float(np.median(sec)), "seconds_p95": float(np.percentile(sec, 95))}


def main():
    choice = load_json(CHOICE) if CHOICE.exists() else {}
    if choice and (DATA / "llm" / "all" / f"{choice['model']}.jsonl").exists():
        save_json(RESULTS / "health_all.json", model_health("all", choice["model"]))
    for split in sys.argv[1:] or ("dev", "test", "newgame"):
        g = gold(split)
        if not g:
            continue
        keys = sorted(g)
        out = {"split": split, "n": len(keys), "gold_counts": {x: sum(x in g[k] for k in keys) for x in LABELS},
               "gold_none": sum(not g[k] for k in keys), "methods": {}, "health": {}}
        names = ["v1", "v2"] if split == "dev" else [choice["rules"]] if choice else []
        for v in names:
            if (DATA / f"rules_{v}.csv").exists():
                out["methods"][f"rules_{v}"] = score(keys, g, rules(v))
        for p in sorted((DATA / "llm" / split).glob("*.jsonl")) if (DATA / "llm" / split).exists() else []:
            m = model(split, p.stem)
            ks = [k for k in keys if k in m]
            if len(ks) < len(keys):         # 只跑了前 80 条的，是初选，单独放在 choice_dev.json
                out["health"][p.stem] = model_health(split, p.stem)
                continue
            out["methods"][p.stem] = score(ks, g, m)
            out["methods"][p.stem + "__unchecked"] = score(ks, g, model(split, p.stem, checked=False))
            out["health"][p.stem] = model_health(split, p.stem)
        if choice and model(split, choice["model"]):
            r, m = rules(choice["rules"]), model(split, choice["model"])
            if set(keys) <= set(m):
                ways = ("fallback", "union", "both", "per_label") if split == "dev" else (choice["hybrid"],)
                for w in ways:
                    out["methods"][f"hybrid_{w}"] = score(keys, g, combine(w, r, m, keys, choice["per_label"]))
                if split != "dev":          # 事后看一眼别的组合会怎样，只作参考，没有拿来改选择
                    out["other_ways_afterwards"] = {w: score(keys, g, combine(w, r, m, keys, choice["per_label"]))["macro_f1"]
                                                    for w in ("fallback", "union", "both", "per_label")}
                    out["rules_v1_afterwards"] = score(keys, g, rules("v1"))["macro_f1"]
                h = combine(choice["hybrid"], r, m, keys, choice["per_label"])
                out["vs_rules"] = {"model": diff(keys, g, r, m), "hybrid": diff(keys, g, r, h)}
                if split == "test":
                    out["recommended"] = recommend(out["vs_rules"])
        save_json(RESULTS / f"eval_{split}.json", out)
        print(split, {k: round(v["macro_f1"], 3) for k, v in out["methods"].items() if "unchecked" not in k})


if __name__ == "__main__":
    main()

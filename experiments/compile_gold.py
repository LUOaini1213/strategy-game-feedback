"""把两遍标注合成标准答案，算一致率。两遍不同的，必须在裁定表里有结论和理由，否则报错。

    python experiments/compile_gold.py

读 data/labeling/pass1_*.txt、pass2_*.txt（每行：编号前 6 位 空格 标签字母）和 data/labeling/decisions.csv。
写 data/gold.csv、results/agreement.json。标注者是 AI 助手，不是人。
"""
import csv

from common import DATA, RESULTS, SKILL, save_json

from gfw import llm, stats

LABELS = list(llm.load_labels(SKILL / "config"))
CODE = dict(P="pay_balance", S="stability", A="account", B="purchase", K="support", M="matchmaking", C="content",
            O="onboarding_ui", T="translation", X="cheating_env")
DIR = DATA / "labeling"


def read_pass(name: str, splits) -> dict[str, frozenset]:
    out = {}
    for s in splits:
        path = DIR / f"{name}_{s}.txt"
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            key, codes = line.split()
            if key in out:
                raise ValueError(f"{path.name} 第 {i} 行重复：{key}")
            out[key] = frozenset() if codes == "-" else frozenset(CODE[c] for c in codes)
    return out


def merge(one: dict, two: dict, decided: dict) -> dict[str, frozenset]:
    """两遍一样就用它；不一样就用裁定；没有裁定就报错。"""
    if set(one) != set(two):
        raise ValueError(f"两遍标的不是同一批：{sorted(set(one) ^ set(two))[:5]}")
    missing = [k for k in one if one[k] != two[k] and k not in decided]
    if missing:
        raise ValueError(f"有 {len(missing)} 条两遍不同但没有裁定：{missing[:10]}")
    extra = [k for k in decided if k not in one or one[k] == two[k]]
    if extra:
        raise ValueError(f"裁定表里有不需要裁定的：{extra[:10]}")
    return {k: decided.get(k, one[k]) for k in one}


def agreement(one: dict, two: dict) -> dict:
    keys = sorted(one)
    per = {}
    for x in LABELS:
        a, b = [x in one[k] for k in keys], [x in two[k] for k in keys]
        per[x] = {"first": sum(a), "second": sum(b), "both": sum(p and q for p, q in zip(a, b)),
                  "agree": sum(p == q for p, q in zip(a, b)) / len(keys), "kappa": stats.kappa(a, b)}
    same = sum(one[k] == two[k] for k in keys)
    return {"n": len(keys), "same_all": same, "same_all_share": same / len(keys), "labels": per}


def main():
    with open(DATA / "sample.csv", encoding="utf-8") as f:
        sample = {d["key"][:6]: d for d in csv.DictReader(f)}
    ready = {p.stem.split("_")[1] for p in DIR.glob("pass2_*.txt")}      # 两遍都标完的段
    sample = {k: d for k, d in sample.items() if d["split"] in ready}
    splits = sorted(ready)
    one, two = read_pass("pass1", splits), read_pass("pass2", splits)
    if set(one) != set(sample):
        raise ValueError(f"标注和抽样对不上：{sorted(set(one) ^ set(sample))[:10]}")
    with open(DIR / "decisions.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    decided = {d["key"]: frozenset() if d["final"] == "-" else frozenset(CODE[c] for c in d["final"]) for d in rows}
    gold = merge(one, two, decided)
    with open(DATA / "gold.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["key", "game", "split", "labels"])
        for k, d in sorted(sample.items(), key=lambda t: (t[1]["split"], t[1]["key"])):
            w.writerow([d["key"], d["game"], d["split"], " ".join(x for x in LABELS if x in gold[k])])
    by = {s: [k for k, d in sample.items() if d["split"] == s] for s in splits}
    out = {"who": "AI 助手标两遍，每遍顺序不同；第二遍不看第一遍", "all": agreement(one, two),
           "splits": {s: agreement({k: one[k] for k in ks}, {k: two[k] for k in ks}) for s, ks in by.items()},
           "decided": len(decided), "decided_as_first": sum(gold[k] == one[k] for k in decided),
           "decided_as_second": sum(gold[k] == two[k] for k in decided),
           "reasons": {r: sum(d["reason"] == r for d in rows) for r in sorted({d["reason"] for d in rows})}}
    save_json(RESULTS / "agreement.json", out)
    print(f"{out['all']['n']} 条，两遍完全一样 {out['all']['same_all_share']:.1%}")
    for x, d in out["all"]["labels"].items():
        print(f"  {x:14s} {d['first']:3d} {d['second']:3d}  kappa {'-' if d['kappa'] is None else format(d['kappa'], '.2f')}")


if __name__ == "__main__":
    main()

"""作者标完以后，一条命令算出和标准答案的一致率。

    python experiments/score_author.py author_labels.json

写出 data/author_labels.csv（只有编号哈希和标签）和 results/author.json。
"""
import csv
import json
import sys

import numpy as np
from common import DATA, RESULTS, load_json, save_json
from evaluate import LABELS, gold, matrix

from gfw import stats


def agreement(author: dict[str, list], g: dict[str, set]) -> dict:
    """逐类一致率、kappa，以及整条完全一样的比例。没标的不算。"""
    keys = sorted(k for k, v in author.items() if v and k in g)
    unknown = {x for v in author.values() for x in v} - set(LABELS) - {"none"}
    if unknown:
        raise ValueError(f"不认识的标签：{unknown}")
    A = matrix(keys, {k: set(author[k]) - {"none"} for k in keys})
    G = matrix(keys, g)
    same = (A == G).all(1)
    return {"n": len(keys), "same_all": float(same.mean()), "same_all_ci": stats.wilson(int(same.sum()), len(keys)),
            "macro_f1_author_vs_gold": stats.macro_f1(G, A),
            "labels": {x: {"author": int(A[:, j].sum()), "gold": int(G[:, j].sum()),
                           "agree": float((A[:, j] == G[:, j]).mean()), "kappa": stats.kappa(A[:, j], G[:, j])}
                       for j, x in enumerate(LABELS)},
            "different": [k for k, s in zip(keys, np.asarray(same)) if not s]}


def main():
    author = json.loads(open(sys.argv[1], encoding="utf-8").read())
    want = load_json(DATA / "author_sample.json")
    author = {k: v for k, v in author.items() if k in want}
    r = agreement(author, gold("test"))
    r["asked"] = len(want)
    save_json(RESULTS / "author.json", r)
    with open(DATA / "author_labels.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["key", "labels"])
        w.writerows([k, " ".join(sorted(author[k]))] for k in sorted(author) if author[k])
    print(f"标了 {r['n']} 条（共 {r['asked']} 条）。整条完全一样 {r['same_all']:.0%}，"
          f"可能的范围 {r['same_all_ci'][0]:.0%} 到 {r['same_all_ci'][1]:.0%}")
    for x, d in r["labels"].items():
        print(f"  {x:14s} 作者 {d['author']:3d}，标准答案 {d['gold']:3d}，一致 {d['agree']:.0%}，"
              f"kappa {'算不了' if d['kappa'] is None else format(d['kappa'], '.2f')}")
    print("不一样的：", " ".join(k[:6] for k in r["different"]))


if __name__ == "__main__":
    main()

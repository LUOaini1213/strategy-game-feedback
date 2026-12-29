"""按时间切两段并随机抽样，生成标注用的文字清单（只在本机）。

    python experiments/make_sample.py

写出 data/sample.csv（编号哈希、游戏、段）和 local/labeling/passA_*.txt、passB_*.txt（两种打乱的顺序）。
每个游戏按日期从早到晚，前 cut 比例是调试段来源，后面是检验段来源。随机抽，不看关键词、不看星级。
"""
import csv
import hashlib
import random

from common import DATA, LOCAL, load_json, raw_reviews

CFG = load_json(DATA / "sample_config.json")


def short(key: str) -> str:
    return key[:6]


def pick(rows, n, seed):
    rows = sorted(rows, key=lambda r: r["key"])
    random.Random(seed).shuffle(rows)
    return rows[:n]


def main():
    reviews = [r for r in raw_reviews().values() if r["date"] <= CFG["last_date"]]
    out = []
    for g, spec in CFG["games"].items():
        rows = sorted((r for r in reviews if r["game"] == g), key=lambda r: (r["date"], r["key"]))
        if spec.get("holdout"):
            parts = {"newgame": rows}
        else:
            cut_date = rows[int(len(rows) * CFG["cut"])]["date"]
            parts = {"dev": [r for r in rows if r["date"] < cut_date], "test": [r for r in rows if r["date"] >= cut_date]}
        for name, part in parts.items():
            for r in pick(part, spec[name], CFG["seed"]):
                out.append({"key": r["key"], "game": g, "split": name, "date": r["date"]})
    out.sort(key=lambda d: (d["split"], d["key"]))
    with open(DATA / "sample.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["key", "game", "split", "date"], lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    by_key = {r["key"]: r for r in reviews}
    assert len({short(d["key"]) for d in out}) == len(out)
    for p, name in enumerate("AB"):
        for split in ("dev", "test", "newgame"):
            todo = [d for d in out if d["split"] == split]
            random.Random(CFG["seed"] + 100 + p).shuffle(todo)
            path = LOCAL / "labeling" / f"pass{name}_{split}.txt"
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                for d in todo:
                    r = by_key[d["key"]]
                    body = " ".join(r["text"].split())
                    f.write(f"[{short(d['key'])}] {r['title']} || {body}\n")
    for s in ("dev", "test", "newgame"):
        print(s, sum(d["split"] == s for d in out))
    print("sha256", hashlib.sha256((DATA / "sample.csv").read_bytes()).hexdigest()[:16])


if __name__ == "__main__":
    main()

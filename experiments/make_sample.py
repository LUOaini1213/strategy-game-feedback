"""按时间切两段并随机抽样，生成标注用的文字清单（只在本机）。

    python experiments/make_sample.py dev        # 也可以是 test、newgame

在 data/sample.csv 里加上这一段（编号哈希、游戏、段、日期），并写出 local/labeling/passA_*.txt、passB_*.txt，
两份是同一批评论，顺序各自打乱。切分日期和条数写在 data/sample_config.json，看原文之前就定好。
随机抽，不看关键词、不看星级。已经抽过的段不会再抽第二次。
"""
import csv
import random
import sys

from common import DATA, LOCAL, load_json, raw_reviews

CFG = load_json(DATA / "sample_config.json")
ORDER = {"dev": 0, "test": 1, "newgame": 2}


def pool(rows: list[dict], split: str, cut: str | None) -> list[dict]:
    """这一段可以抽的评论。检验段全部不早于切分日期，调试段全部早于它。"""
    if split == "newgame":
        return list(rows)
    return [r for r in rows if (r["date"] < cut) == (split == "dev")]


def pick(rows: list[dict], n: int, seed: int) -> list[dict]:
    rows = sorted(rows, key=lambda r: r["key"])
    random.Random(seed).shuffle(rows)
    return rows[:n]


def main():
    split = sys.argv[1]
    path = DATA / "sample.csv"
    old = []
    if path.exists():
        with open(path, encoding="utf-8") as f:
            old = list(csv.DictReader(f))
    if any(d["split"] == split for d in old):
        raise SystemExit(f"{split} 已经抽过了，不能重抽")
    raw, new = raw_reviews(), []
    for g, spec in CFG["games"].items():
        if split not in spec:
            continue
        rows = pool([r for r in raw.values() if r["game"] == g], split, spec.get("cut"))
        got = pick(rows, spec[split], CFG["seed"])
        print(f"{g} {split}: 可抽 {len(rows)} 条，抽了 {len(got)} 条")
        new += [{"key": r["key"], "game": g, "split": split, "date": r["date"]} for r in got]
    rows = sorted(old + new, key=lambda d: (ORDER[d["split"]], d["key"]))
    assert len({d["key"][:6] for d in rows}) == len(rows), "编号前 6 位有重复"
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["key", "game", "split", "date"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for p, name in enumerate("AB"):
        todo = [d["key"] for d in new]
        random.Random(CFG["seed"] + 100 + p).shuffle(todo)
        out = LOCAL / "labeling" / f"pass{name}_{split}.txt"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("".join(f"[{k[:6]}] {raw[k]['title']} || {' '.join(raw[k]['text'].split())}\n" for k in todo),
                       encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

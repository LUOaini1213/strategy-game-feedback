"""把全部评论的日期、星级、版本和标签放进一张表 data/labeled.csv。没有原文、标题和昵称。需要本机原文。

标签来自检验段上推荐的做法（results/eval_test.json 的 recommended）。推荐小模型时，要先用 run_llm.py --split all 跑评论。
一个游戏没有全部跑完，它的标签列写「?」，不参加占比和报警的计算，只参加总条数的计算。报警研究、网页和周报样例都从这张表算。
"""
import csv
import hashlib
import json

from common import DATA, RAW, RESULTS, load_json, raw_reviews, save_json
from evaluate import LABELS, combine, model, rules

from gfw import fetch


def main():
    choice, reviews = load_json(DATA / "choices.json"), raw_reviews()
    how = load_json(RESULTS / "eval_test.json")["recommended"]
    by_rule, by_model = rules(choice["rules"]), model("all", choice["model"]) or {}
    unfinished = {r["game"] for k, r in reviews.items() if how != "rules" and k not in by_model}
    ready = [k for k, r in reviews.items() if r["game"] not in unfinished]
    tags = {"rules": by_rule, "model": by_model}.get(how) or combine(choice["hybrid"], by_rule, by_model, ready, choice["per_label"])
    with open(DATA / "labeled.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["key", "game", "date", "stars", "version", "chars", "labels"])
        for k, r in sorted(reviews.items(), key=lambda t: (t[1]["game"], t[1]["date"], t[0])):
            w.writerow([k, r["game"], r["date"], r["stars"], r["version"], len(r["title"]) + len(r["text"]),
                        "?" if r["game"] in unfinished else " ".join(x for x in LABELS if x in tags[k])])
    pages = json.loads((RAW.parent / "pages_done.json").read_text(encoding="utf-8"))
    log = [json.loads(x) for x in (RAW.parent / "pull_log.jsonl").read_text(encoding="utf-8").splitlines()]
    games = {}
    for r in reviews.values():
        g = games.setdefault(r["game"], {"n": 0, "first": "9999", "last": ""})
        g["n"], g["first"], g["last"] = g["n"] + 1, min(g["first"], r["date"]), max(g["last"], r["date"])
    for g, d in games.items():
        last = pages.get("_last", {}).get(g, fetch.MAX_PAGES)
        d["labeled"] = g not in unfinished
        d["pages_missing"] = [p for p in range(1, last + 1) if p not in pages.get(g, [])]
        d["gaps"] = fetch.gaps({int(k): tuple(v) for k, v in pages["_dates"][g].items()}, last)
        d["raw_sha256"] = hashlib.sha256((RAW / f"{g}.jsonl").read_bytes()).hexdigest()
    save_json(DATA / "pull_summary.json", {"labels_from": how, "source": "苹果应用商店公开评论订阅源", "runs": len(log), "first_run": log[0]["started"],
                                           "last_run": log[-1]["started"], "requests": sum(x["requests"] for x in log),
                                           "requests_with_data": sum(x["pages_with_data"] for x in log),
                                           "games": dict(sorted(games.items()))})
    print(len(reviews), {g: d["n"] for g, d in sorted(games.items())}, "没有标完的游戏：", sorted(unfinished) or "无")


if __name__ == "__main__":
    main()

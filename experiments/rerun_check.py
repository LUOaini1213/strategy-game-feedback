"""打标签跑到一半，模型的运行设置变过：前面是 34 层里 15 层放显卡，后面是 34 层全放显卡，所以快了。
提示词、模型文件、温度和随机种子都没有变。这里随机抽一批后面做的评论，用前面的设置重做，看标签会不会不一样。

    python experiments/rerun_check.py [--minutes 9]     # 需要本机原文和 Ollama，写 results/rerun_check.json

准确率是在前面的设置下测的，所以要确认两种设置给出的标签基本一样，周报里的标签才能用那个准确率来说明。
"""
import argparse
import random
import time

from common import DATA, LOCAL, RESULTS, SKILL, load_json, raw_reviews, save_json, store

from gfw import llm, stats

N, SEED = 120, 1229
FAST_FROM = 1163        # 本机结果文件里，从第几条开始是后面的设置（每条用时从约 3 秒掉到约 1 秒；服务日志也记了 15 层变成 34 层）


def compare(old: dict[str, set], new: dict[str, set]) -> dict:
    """同一批评论两次的标签比一比。"""
    same = sum(old[k] == new[k] for k in new)
    return {"n": len(new), "same_all": same, "same_all_ci": stats.wilson(same, len(new)),
            "labels_first": sum(len(old[k]) for k in new), "labels_again": sum(len(new[k]) for k in new),
            "only_first": sum(len(old[k] - new[k]) for k in new), "only_again": sum(len(new[k] - old[k]) for k in new)}


def pick_later(rows: list[dict], start: int = FAST_FROM, n: int = N) -> list[str]:
    """只从后面的设置做的那些评论里随机抽。"""
    return random.Random(SEED).sample(sorted(r["key"] for r in rows[start:]), n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=9.0)
    a = ap.parse_args()
    name = load_json(DATA / "choices.json")["model"]
    rows = store.read_jsonl(LOCAL / "llm" / "all" / f"{name}.jsonl")
    later, pick = rows[FAST_FROM:], pick_later(rows)
    path = LOCAL / "llm" / "rerun" / f"{name}.jsonl"
    done = {r["key"] for r in store.read_jsonl(path)}
    reviews, labels = raw_reviews(), llm.load_labels(SKILL / "config")
    prompt, end = llm.load_prompt(SKILL / "prompts" / f"{name.split('__')[1]}.md"), time.time() + a.minutes * 60
    for k in pick:
        if k in done:
            continue
        if time.time() > end:
            raise SystemExit("时间到，再运行一次会接着跑")
        store.append_jsonl(path, llm.classify(reviews[k], rows[0]["model"], prompt, labels))
    old = {r["key"]: set(r["final"]) for r in rows}
    new = {r["key"]: set(r["final"]) for r in store.read_jsonl(path)}
    out = {"model": rows[0]["model"], "earlier": len(rows[:FAST_FROM]), "later": len(later), **compare(old, new),
           "seconds_earlier": sorted(r["seconds"] for r in rows[:FAST_FROM])[FAST_FROM // 2],
           "seconds_later": sorted(r["seconds"] for r in rows[FAST_FROM:])[len(later) // 2]}
    save_json(RESULTS / "rerun_check.json", out)
    print(out)


if __name__ == "__main__":
    main()

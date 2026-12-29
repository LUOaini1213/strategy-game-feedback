"""用本机小模型给一批评论打标签。每条结果立刻落盘，断了接着跑，已经做过的不重做。

    python experiments/run_llm.py --split dev --model qwen3.5:4b --prompt v2 [--limit 60] [--minutes 9]

带依据原文的结果写进 local/llm/（不进仓库），去掉原文的写进 data/llm/（进仓库，能重算全部准确率）。
--split all 表示给取到的全部评论打标签（周报用），调试段、检验段、新游戏段已经跑过的直接拿来用，不再重跑。
开始前看一眼显卡有没有别的模型在跑，有就不抢。
"""
import argparse
import csv
import json
import time
import urllib.request

from common import DATA, LOCAL, SKILL, raw_reviews, store

from gfw import evidence, llm
from gfw.text import full_text


ORDER = ("hongtu_tw", "rok_us", "sgz_tw", "rok_tw", "wos_us", "zhanqi_hk", "sgz_hk", "wos_tw")      # 跑全部评论时的先后


def someone_else_is_using(model: str) -> list[str]:
    with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=10) as r:
        return [m["name"] for m in json.loads(r.read()).get("models", []) if m["name"] != model]


def public(rec: dict, source: str, prompt: str = "") -> dict:
    """去掉依据原文，只留每条依据属于哪个标签、核对结果和字数；没过关的再写明是哪一种。"""
    out = []
    for q in rec["quotes"]:
        row = {"turn": q["turn"], "label": q["label"], "check": q["check"], "chars": len(q["quote"])}
        if q["check"] == "made_up":
            row["why"] = evidence.why_not(q["quote"], source, prompt)
        out.append(row)
    return {**rec, "quotes": out}


def name_of(model: str, prompt: str) -> str:
    return f"{model.replace(':', '-')}__{prompt}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--minutes", type=float, default=9.0)
    ap.add_argument("--publish-only", action="store_true", help="不问模型，只把本机已有的结果重新整理一遍写进 data/llm")
    a = ap.parse_args()
    busy = [] if a.publish_only else someone_else_is_using(a.model)
    if busy:
        raise SystemExit(f"显卡上有别的模型在跑：{busy}，稍后再来")
    reviews, labels = raw_reviews(), llm.load_labels(SKILL / "config")
    with open(DATA / "sample.csv", encoding="utf-8") as f:
        sample = list(csv.DictReader(f))
    keys = sorted(reviews, key=lambda k: (ORDER.index(reviews[k]["game"]), k)) if a.split == "all" else [d["key"] for d in sample if d["split"] == a.split]
    keys = keys[:a.limit] if a.limit else keys
    prompt = llm.load_prompt(SKILL / "prompts" / f"{a.prompt}.md")
    path = LOCAL / "llm" / a.split / f"{name_of(a.model, a.prompt)}.jsonl"
    if a.split == "all" and not path.exists():
        for part in ("dev", "test", "newgame"):
            for r in store.read_jsonl(LOCAL / "llm" / part / path.name):
                store.append_jsonl(path, r)
    done = {r["key"] for r in store.read_jsonl(path)}
    end, n = time.time() + a.minutes * 60, 0
    for k in keys:
        if k in done:
            continue
        if a.publish_only or time.time() > end:
            break
        store.append_jsonl(path, llm.classify(reviews[k], a.model, prompt, labels))
        n += 1
    rows = {r["key"]: r for r in store.read_jsonl(path)}
    system = llm.build_messages(prompt, labels, {"title": "", "text": "", "stars": 1})[0]["content"]
    store.write_jsonl(DATA / "llm" / a.split / path.name, [public(rows[k], full_text(reviews[k])[:llm.MAX_CHARS], system)
                                                      for k in keys if k in rows])
    left = sum(k not in rows for k in keys)
    print(f"{a.split} {a.model} {a.prompt}: 这次 {n} 条，还剩 {left} 条", flush=True)
    raise SystemExit(3 if left else 0)


if __name__ == "__main__":
    main()

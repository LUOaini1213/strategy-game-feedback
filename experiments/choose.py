"""只看调试段，按事先写好的办法选：哪个模型、哪版提示词、哪种组合。结果写进 data/choices.json。

    python experiments/choose.py

选的标准都是调试段的宏平均 F1，差距不到 0.01 时选更简单、更早的那个。检验段在这一步之后才打开。
"""
from common import DATA, RESULTS, save_json
from evaluate import LABELS, combine, diff, gold, model, pick_per_label, read_csv, rules, score

SCREEN = 80
MODELS = ("qwen3.5-4b", "gemma3-4b", "phi4-mini-3.8b", "qwen2.5-3b")
PROMPTS = ("v1", "v2", "v3", "v4")
WAYS = ("fallback", "union", "both", "per_label")


def best(scores: dict[str, float], slack: float = 0.01) -> str:
    """分数最高的；如果排在前面的（更简单的）只差不到 slack，就选前面的。"""
    top = max(scores.values())
    return next(k for k, v in scores.items() if v >= top - slack)


def main():
    g = gold("dev")
    order = [d["key"] for d in read_csv(DATA / "sample.csv") if d["split"] == "dev"]
    first = sorted(order[:SCREEN])
    screen = {m: score(first, g, model("dev", f"{m}__v2")) for m in MODELS}
    m = best({k: v["macro_f1"] for k, v in screen.items()})
    keys = sorted(order)
    prompts = {p: score(keys, g, model("dev", f"{m}__{p}"))["macro_f1"] for p in PROMPTS}
    steps = {f"{a}_{b}": diff(keys, g, model("dev", f"{m}__{a}"), model("dev", f"{m}__{b}")) for a, b in zip(PROMPTS, PROMPTS[1:])}
    p = best(prompts)
    first_to_chosen = diff(keys, g, model("dev", f"{m}__v1"), model("dev", f"{m}__{p}"))
    rule = {v: score(keys, g, rules(v))["macro_f1"] for v in ("v1", "v2")}
    r = best(rule)
    R, M = rules(r), model("dev", f"{m}__{p}")
    per = pick_per_label(keys, g, R, M)
    ways = {w: score(keys, g, combine(w, R, M, keys, per))["macro_f1"] for w in WAYS}
    w = best(ways)
    save_json(DATA / "choices.json", {"chosen_on": "调试段", "rules": r, "model": f"{m}__{p}", "hybrid": w, "per_label": per,
                                      "weekly_labels_from": "rules"})
    save_json(RESULTS / "choice_dev.json", {"screen_n": SCREEN, "screen": {k: {x: v[x] for x in ("macro_f1", "micro_f1", "false_alarm_on_clean")}
                                                                          for k, v in screen.items()},
                                            "prompts": prompts, "prompt_steps": steps, "first_to_chosen": first_to_chosen, "rules": rule, "ways": ways, "labels": LABELS,
                                            "chosen": {"model": m, "prompt": p, "rules": r, "hybrid": w}})
    print(screen.keys(), {k: round(v["macro_f1"], 3) for k, v in screen.items()})
    print(prompts, rule, ways, per, m, p, r, w, sep="\n")


if __name__ == "__main__":
    main()

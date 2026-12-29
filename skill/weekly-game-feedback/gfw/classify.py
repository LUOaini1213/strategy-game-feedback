"""给一批评论打标签。三种做法共用一个入口：rules（关键词）、model（小模型）、hybrid（两者合用）。"""
from __future__ import annotations

from . import llm


def merge(rule: set, model: set, way: str, per_label: dict | None = None) -> set:
    """两边结果的合并方式。
    fallback：关键词命中就用关键词，没命中才看模型；union：任一边说有就算有；
    both：两边都说有才算；per_label：每一类指定听谁的。
    """
    if way == "fallback":
        return set(rule or model)
    if way == "union":
        return rule | model
    if way == "both":
        return rule & model
    if way == "per_label":
        return {x for x in rule | model if x in (rule if per_label[x] == "rules" else model)}
    raise ValueError(f"不认识的合并方式：{way}")


def run(reviews: list[dict], cfg: dict, rules, labels: dict, prompt: dict | None = None, *, done: dict | None = None,
        ask=llm.ollama, on_record=None) -> dict[str, list[str]]:
    """返回 {评论编号: 标签列表}。done 里已经有的模型结果不再重复问。"""
    done, out = dict(done or {}), {}
    for r in reviews:
        by_rule = set(rules.classify(r))
        if cfg["method"] == "rules" or (cfg["method"] == "hybrid" and cfg["merge"] == "fallback" and by_rule):
            out[r["key"]] = sorted(by_rule)
            continue
        if r["key"] not in done:
            rec = llm.classify(r, cfg["model"], prompt, labels, ask=ask)
            done[r["key"]] = rec
            if on_record:
                on_record(rec)
        by_model = set(done[r["key"]]["final"])
        out[r["key"]] = sorted(by_model if cfg["method"] == "model"
                               else merge(by_rule, by_model, cfg["merge"], cfg.get("per_label")))
    return out

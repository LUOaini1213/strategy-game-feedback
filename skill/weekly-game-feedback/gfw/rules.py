"""关键词规则：词表在 config/keywords.yaml，这里只负责匹配。"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from .text import full_text, normalise


class KeywordRules:
    """每一类有几组词：zh 直接找（re: 开头的是正则，要写简体），en 按整词找，skip 是「看着像、其实不是」的说法，先从原文里挖掉。

    max_stars：星级高于它的评论，zh 和 en 不算数（五星评论里提到花钱，多半是在夸）。
    strong 是不管几星都算数的说法，比如「闪退」「客服不理」。
    """

    def __init__(self, path):
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        self.praise = [normalise(x) for x in raw.get("skip_all", [])]
        self.default_max_stars = raw.get("max_stars", 5)
        self.labels = {}
        for name, spec in raw["labels"].items():
            zh = [re.compile(x[3:] if x.startswith("re:") else re.escape(normalise(x))) for x in spec.get("zh", [])]
            en = [re.compile(rf"(?<![a-z]){x}(?![a-z])") for x in spec.get("en", [])]
            strong = [re.compile(x) for x in spec.get("strong", [])]
            self.labels[name] = {"find": zh + en, "strong": strong, "skip": [normalise(x) for x in spec.get("skip", [])],
                                 "max_stars": spec.get("max_stars", self.default_max_stars)}

    def classify(self, review: dict) -> dict[str, str]:
        """返回 {标签: 命中的词}。"""
        text = normalise(full_text(review))
        for s in self.praise:
            text = text.replace(s, " ")
        out = {}
        for name, spec in self.labels.items():
            low = review.get("stars", 1) <= spec["max_stars"]
            t = text
            for s in spec["skip"]:
                t = t.replace(s, " ")
            for pat in spec["strong"] + (spec["find"] if low else []):
                m = pat.search(t)
                if m:
                    out[name] = m.group(0)
                    break
        return out

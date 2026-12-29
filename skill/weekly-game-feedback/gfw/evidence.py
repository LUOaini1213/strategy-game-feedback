"""防编造：模型说「评论里有这句话」，程序去原文里找。找不到就是编的。"""
from __future__ import annotations

import re

from .text import normalise, squeeze

MIN_CHARS = 2       # 少于两个字的依据什么也说明不了，不算数


def check(quote: str, source: str) -> str:
    """返回 exact（一字不差）、loose（只差空格标点大小写）、made_up（原文里没有）。"""
    q = (quote or "").strip()
    if len(squeeze(q)) < MIN_CHARS:
        return "made_up"
    if q in source:
        return "exact"
    if squeeze(q) in squeeze(source):
        return "loose"
    return "made_up"


def why_not(quote: str, source: str, prompt: str = "") -> str:
    """没过关的依据，再分清是怎么回事。分类只用来统计，不改变「没过关」的结论。

    too_short：只抄了一个字。字可能真在评论里，但说明不了什么，不算依据；
    spliced：用省略号把几段原话拼在一起，每一段都是真的；
    script：只是把繁体写成简体，或者反过来；
    from_prompt：评论里没有，是从提示词的例子或标签定义里抄来的；
    reworded：大部分字对得上，但改了、漏了或换了次序；
    absent：原文和提示词里都没有。
    """
    if len(squeeze(quote or "")) < MIN_CHARS:
        return "too_short"
    parts = [p for p in re.split(r"\.{2,}|…+", quote or "") if squeeze(p)]
    src = squeeze(source)
    if len(parts) > 1 and all(squeeze(p) in src for p in parts):
        return "spliced"
    if squeeze(normalise(quote or "")) and squeeze(normalise(quote)) in squeeze(normalise(source)):
        return "script"
    q, s, p = (squeeze(normalise(x or "")) for x in (quote, source, prompt))
    pairs = [q[i:i + 2] for i in range(len(q) - 1)]
    if not pairs:
        return "absent"
    in_source, in_prompt = (sum(x in t for x in pairs) / len(pairs) for t in (s, p))      # 相邻两个字，有多少对得上
    if len(q) >= 4 and in_prompt >= 0.8 and in_prompt > in_source:
        return "from_prompt"
    return "reworded" if in_source >= 0.6 else "absent"

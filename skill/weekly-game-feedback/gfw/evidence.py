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


def why_not(quote: str, source: str) -> str:
    """没过关的依据，再分清是怎么回事。分类只用来统计，不改变「没过关」的结论。

    spliced：用省略号把几段原话拼在一起，每一段都是真的；
    script：只是把繁体写成简体，或者反过来；
    reworded：大部分字对得上，但改了、漏了或换了次序；
    absent：原文里没有这个意思的话，是真的编造。
    """
    parts = [p for p in re.split(r"\.{2,}|…+", quote or "") if squeeze(p)]
    src = squeeze(source)
    if len(parts) > 1 and all(squeeze(p) in src for p in parts):
        return "spliced"
    if squeeze(normalise(quote or "")) and squeeze(normalise(quote)) in squeeze(normalise(source)):
        return "script"
    q, s = squeeze(normalise(quote or "")), squeeze(normalise(source))
    pairs = [q[i:i + 2] for i in range(len(q) - 1)]
    if pairs and sum(p in s for p in pairs) / len(pairs) >= 0.6:
        return "reworded"
    return "absent"

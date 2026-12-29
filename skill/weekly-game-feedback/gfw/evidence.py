"""防编造：模型说「评论里有这句话」，程序去原文里找。找不到就是编的。"""
from __future__ import annotations

from .text import squeeze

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

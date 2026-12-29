"""统一文字写法：全角变半角、大写变小写、繁体变简体。规则匹配和核对依据都靠它。"""
from __future__ import annotations

import functools
import re
import unicodedata


@functools.lru_cache(maxsize=1)
def _t2s():
    from opencc import OpenCC
    return OpenCC("t2s")


def full_text(review: dict) -> str:
    """标题和正文合在一起，分类和核对都看这一整段。"""
    title, body = (review.get("title") or "").strip(), (review.get("text") or "").strip()
    return f"{title}\n{body}" if title else body


def normalise(s: str) -> str:
    """给关键词匹配用：同一个意思的不同写法变成同一串字。"""
    s = unicodedata.normalize("NFKC", s).lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", _t2s().convert(s)).strip()


def squeeze(s: str) -> str:
    """给核对依据用：再去掉空格、标点和表情，只剩文字和数字。繁体简体不互换，换了字就不算原话。"""
    s = unicodedata.normalize("NFKC", s).lower()
    return "".join(c for c in s if unicodedata.category(c)[0] in "LN")

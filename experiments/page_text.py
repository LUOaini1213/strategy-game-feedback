"""网页上的文字。数从 texts.values 来，这里只管怎么说。"""
from __future__ import annotations

SOURCE = "昨天更新完，一打開就閃退，試了3次都一樣。客服只會回罐頭訊息！！"
CASES = [
    {"what": "一字不差", "quote": "一打開就閃退", "want": "exact"},
    {"what": "多了空格", "quote": "試了 3 次都一樣", "want": "loose"},
    {"what": "用省略号拼接", "quote": "昨天更新完...只會回罐頭訊息", "want": "made_up"},
    {"what": "繁体写成简体", "quote": "客服只会回罐头讯息", "want": "made_up"},
    {"what": "意思对，字不对", "quote": "更新之後遊戲打不開", "want": "made_up"},
    {"what": "完全没说过", "quote": "儲值的錢沒有到帳", "want": "made_up"},
]


def paragraphs(v: dict) -> dict[str, list[str]]:
    from page_words import WORDS
    return {k: [s.format(**v).replace("**", "") for s in lines] for k, lines in WORDS.items()}

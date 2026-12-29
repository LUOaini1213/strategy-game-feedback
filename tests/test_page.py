"""网页：例子的判断结果要和 Python 一致；网页里没有外部链接资源；能不联网打开。"""
import re

import page_text
import pytest
from conftest import ROOT
from gfw import evidence

PAGE = ROOT / "docs" / "index.html"


@pytest.mark.parametrize("case", page_text.CASES, ids=lambda c: c["what"])
def test_page_examples_agree_with_the_real_checker(case):
    assert evidence.check(case["quote"], page_text.SOURCE) == case["want"]


@pytest.mark.skipif(not PAGE.exists(), reason="网页还没生成")
def test_page_needs_no_network():
    text = PAGE.read_text(encoding="utf-8")
    assert not re.search(r"""(src|href)=["']?(https?:)?//""", text) and "@import" not in text and "fetch(" not in text
    assert "__DATA__" not in text

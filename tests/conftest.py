import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skill" / "weekly-game-feedback"
sys.path.insert(0, str(SKILL))
sys.path.insert(0, str(ROOT / "experiments"))


@pytest.fixture
def labels():
    from gfw import llm
    return llm.load_labels(SKILL / "config")


@pytest.fixture
def review():
    """自己编的评论，不是真人写的。"""
    return {"key": "k1", "game": "g", "date": "2026-12-01", "stars": 1, "version": "1.0",
            "title": "更新後一直閃退", "text": "昨天更新完，一打開就閃退。客服只會回罐頭訊息！！ I want a refund."}

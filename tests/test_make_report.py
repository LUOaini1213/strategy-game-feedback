"""把出报告的脚本当真的跑一遍：用关键词分类，不联网、不用模型。评论都是编的。"""
import datetime as dt
import shutil
import sys

import pytest
import yaml
from conftest import SKILL
from gfw import store

sys.path.insert(0, str(SKILL / "scripts"))
import make_report  # noqa: E402

LAG, CRASH = "這是編的評論，今天更新以後一直閃退，完全沒有辦法玩。", "這是編的評論，遊戲太貴了，一直逼人課金，不課金打不贏別人。"


@pytest.fixture
def go(tmp_path, monkeypatch):
    conf = tmp_path / "conf"
    shutil.copytree(SKILL / "config", conf)
    settings = yaml.safe_load((conf / "settings.yaml").read_text(encoding="utf-8")) | {"method": "rules"}
    (conf / "settings.yaml").write_text(yaml.safe_dump(settings, allow_unicode=True), encoding="utf-8")
    (conf / "games.yaml").write_text('games:\n  g: {name: 測試遊戲, app_id: "1", country: tw}\n', encoding="utf-8")
    rows = [{"date": "2026-12-22", "text": LAG if i < 6 else CRASH} for i in range(14)]                  # 这一周：6 条闪退，8 条嫌贵
    rows += [{"date": "2026-12-08", "text": CRASH} for _ in range(40)]                                   # 前几周：全是嫌贵
    rows += [{"date": "2026-12-29", "text": LAG} for _ in range(3)] + [{"date": "2026-01-01", "text": CRASH}]
    store.write_jsonl(tmp_path / "d" / "raw" / "g.jsonl",
                      [{"key": f"k{i:02d}", "game": "g", "stars": 1, "version": "1", "title": "", **r} for i, r in enumerate(rows)])

    class Today(dt.date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 30)                         # 周三，上一个完整的周从 12-21 开始

    monkeypatch.setattr(make_report.dt, "date", Today)

    def run(*extra):
        monkeypatch.setattr(sys, "argv", ["x", "--data", str(tmp_path / "d"), "--game", "g", "--config", str(conf), *extra])
        make_report.main()
        out = sorted((tmp_path / "d" / "reports").glob("*.md"))
        return out[-1].name, out[-1].read_text(encoding="utf-8")
    return run


def test_default_is_the_last_complete_week_with_every_review_counted(go):
    name, text = go()
    assert name == "g_2026-12-21.md" and "一共 14 条评论" in text and "2026-12-21 到 2026-12-27" in text
    assert "突然变多的有：「卡顿、闪退与程序错误」" in text and "| 6 | 43% |" in text and "| 8 | 57% |" in text


def test_examples_start_with_the_alerting_type(go):
    _, text = go()
    first = next(x for x in text.splitlines() if x.startswith("- 2026-12-22"))
    assert "閃退" in first and "只供内部查看" in text


def test_no_quotes_leaves_every_review_out(go):
    _, text = go("--no-quotes")
    assert "這是編的評論" not in text and "不附评论原文" in text


def test_a_week_that_does_not_start_on_monday_is_refused(go):
    with pytest.raises(SystemExit, match="2026-12-21"):
        go("--week", "2026-12-23")

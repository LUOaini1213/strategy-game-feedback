import json

import pytest
from conftest import SKILL
from gfw import classify, llm, report, weekly


class Rules:
    def classify(self, r):
        return {x: x for x in r["rule"]}


def ask_model(model, messages, fmt):
    return {"content": json.dumps({"problems": [{"label": "support", "quote": "客服"}]}), "in": 1, "out": 1}


REVIEWS = [{"key": "a", "title": "", "text": "客服不理人", "stars": 1, "rule": ["stability"]},
           {"key": "b", "title": "", "text": "客服不理人", "stars": 1, "rule": []}]


@pytest.mark.parametrize("cfg,want,asked", [
    ({"method": "rules"}, {"a": ["stability"], "b": []}, 0),
    ({"method": "model", "model": "m"}, {"a": ["support"], "b": ["support"]}, 2),
    ({"method": "hybrid", "merge": "fallback", "model": "m"}, {"a": ["stability"], "b": ["support"]}, 1),
    ({"method": "hybrid", "merge": "union", "model": "m"}, {"a": ["stability", "support"], "b": ["support"]}, 2),
])
def test_three_methods_share_one_entry(labels, cfg, want, asked):
    n = []
    prompt = llm.load_prompt(SKILL / "prompts" / "v2.md")
    got = classify.run(REVIEWS, cfg, Rules(), labels, prompt, ask=ask_model, on_record=n.append)
    assert got == want and len(n) == asked


def test_finished_reviews_are_not_asked_again(labels):
    prompt = llm.load_prompt(SKILL / "prompts" / "v2.md")
    done = {"a": {"final": ["account"]}, "b": {"final": []}}
    assert classify.run(REVIEWS, {"method": "model", "model": "m"}, Rules(), labels, prompt, done=done,
                        ask=lambda *a: 1 / 0) == {"a": ["account"], "b": []}


def test_merge_ways():
    r, m = {"a", "b"}, {"b", "c"}
    assert classify.merge(r, m, "both") == {"b"} and classify.merge(r, m, "union") == {"a", "b", "c"}
    assert classify.merge(r, m, "fallback") == r and classify.merge(set(), m, "fallback") == m
    assert classify.merge(r, m, "per_label", {"a": "model", "b": "rules", "c": "model"}) == {"b", "c"}
    with pytest.raises(ValueError):
        classify.merge(r, m, "x")


def week_rows(now_bad, now_n, before_bad, before_n):
    out = [{"date": "2026-12-22", "stars": 1, "labels": ["stability"] if i < now_bad else [], "version": "2"}
           for i in range(now_n)]
    return out + [{"date": "2026-12-02", "stars": 4, "labels": ["stability"] if i < before_bad else [], "version": "1"}
                  for i in range(before_n)]


def render(rows, labels, **kw):
    s = weekly.summarise(rows, "2026-12-21", list(labels))
    text = (SKILL / "templates" / "weekly_report.md").read_text(encoding="utf-8")
    from gfw import alerts
    return report.render(text, s, game="測試遊戲", labels=labels, cfg=alerts.DEFAULT, method="x", **kw)


def test_report_with_alert_says_what_and_how_much(labels):
    t = render(week_rows(8, 20, 5, 100), labels, weak=["stability"], caveats=["只是少数人"], examples_md="例子在此")
    assert "突然变多的有：「卡顿、闪退与程序错误」" in t and "是之前的 8.0 倍" in t and "占 40%" in t
    assert "（要人看过再用）" in t and "- 只是少数人" in t and "例子在此" in t and "{{" not in t
    assert "| 8 | 40% | 22% 到 61% | 5% | **突然变多** |" in t


def test_report_without_alert_or_without_reviews(labels):
    assert "没有哪一类突然变多" in render(week_rows(2, 20, 10, 100), labels)
    few = render(week_rows(2, 5, 1, 100), labels)
    assert "评论太少，不判断" in few and "这不等于没有问题" in few and "没有报警。" not in few
    assert "这一周没有抓到评论" in render(week_rows(0, 0, 1, 100), labels)


def test_report_says_when_the_total_jumps_even_if_shares_cannot_be_judged(labels):
    few = [{"date": "2026-10-01", "stars": 3, "labels": [], "version": "1"}] + week_rows(5, 15, 0, 2)
    t = render(few, labels)
    assert "评论总数突然变多：这一周 15 条，平时一周约 0 条" in t and "前几周平均每周 0.2 条" in t and "评论太少，不判断" in t
    assert "没有报警。" not in t


def test_report_for_a_problem_never_seen_before(labels):
    assert "之前没有出现过" in render(week_rows(8, 20, 0, 100), labels)


def test_missing_placeholder_is_an_error(labels):
    s = weekly.summarise([], "2026-12-21", list(labels))
    from gfw import alerts
    with pytest.raises(ValueError):
        report.render("{{typo}}", s, game="g", labels=labels, cfg=alerts.DEFAULT, method="x")


def test_missing_pages_are_mentioned_only_when_they_touch_these_weeks():
    gaps = [("2026-11-01", "2026-11-10"), ("2026-12-26", "9999-12-31")]
    t = report.missing_note(gaps, "2026-10-26", "2026-12-27")
    assert "2026-11-01 到 2026-11-10" in t[0] and "2026-12-26 到 现在" in t[0]
    assert report.missing_note(gaps, "2026-11-11", "2026-12-20") == [] and report.missing_note([], "2026-01-01", "2026-12-31") == []

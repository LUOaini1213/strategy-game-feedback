"""实验脚本里的计算。数据都是手编的小例子。"""
import numpy as np
import pytest

import alert_study
import choose
import compile_gold
import evaluate
import make_sample
import rerun_check
import run_llm
import score_author
from gfw import alerts

F = frozenset


def test_gold_needs_a_decision_exactly_where_the_two_passes_differ():
    one, two = {"a": F({"x"}), "b": F()}, {"a": F({"x"}), "b": F({"y"})}
    assert compile_gold.merge(one, two, {"b": F({"y"})}) == {"a": F({"x"}), "b": F({"y"})}
    with pytest.raises(ValueError, match="没有裁定"):
        compile_gold.merge(one, two, {})
    with pytest.raises(ValueError, match="不需要裁定"):
        compile_gold.merge(one, two, {"a": F(), "b": F()})
    with pytest.raises(ValueError, match="同一批"):
        compile_gold.merge(one, {"a": F()}, {})


def test_agreement_counts():
    one = {"a": F({"support"}), "b": F({"support"}), "c": F(), "d": F()}
    two = {"a": F({"support"}), "b": F(), "c": F(), "d": F()}
    r = compile_gold.agreement(one, two)
    assert r["same_all"] == 3 and r["labels"]["support"]["both"] == 1
    assert r["labels"]["support"]["kappa"] == pytest.approx((0.75 - 0.5) / 0.5)


KEYS = ["1", "2", "3", "4"]
GOLD = {"1": {"stability"}, "2": {"support"}, "3": set(), "4": set()}


def test_score_by_hand():
    pred = {"1": {"stability"}, "2": set(), "3": {"support"}, "4": set()}
    s = evaluate.score(KEYS, GOLD, pred)
    assert s["macro_f1"] == pytest.approx(0.5) and s["micro_f1"] == pytest.approx(0.5)      # 一类全对，一类全错
    assert s["false_alarm_on_clean"] == 0.5 and s["exact"] == 0.5
    assert s["labels"]["support"]["recall"] == 0 and s["labels"]["account"]["f1"] is None


def test_false_labels_are_counted_on_clean_reviews_only():
    G = np.array([[1, 0], [0, 1], [0, 0], [0, 0]], bool)
    P = np.array([[1, 0], [1, 1], [1, 0], [0, 0]], bool)
    assert evaluate.clean_rate(G, P) == 0.5 and evaluate.clean_rate(G[:2], P[:2]) is None


def test_difference_is_second_minus_first():
    worse, better = {k: set() for k in KEYS}, GOLD
    d = evaluate.diff(KEYS, GOLD, worse, better)
    assert d["diff"] == pytest.approx(1.0) and d["ci"][1] == pytest.approx(1.0)


def test_more_complex_method_is_recommended_only_past_the_bar():
    d = lambda x, lo: {"diff": x, "ci": [lo, 1.0]}                                      # noqa: E731
    assert evaluate.recommend({"model": d(0.20, 0.1), "hybrid": d(0.06, 0.01)}) == "model"
    assert evaluate.recommend({"model": d(0.04, 0.01), "hybrid": d(0.30, -0.01)}) == "rules"
    assert evaluate.recommend({"model": d(-0.1, -0.2), "hybrid": d(0.06, 0.01)}) == "hybrid"


def test_per_label_choice_takes_the_better_side():
    r = {"1": {"stability"}, "2": set(), "3": set(), "4": set()}
    m = {"1": set(), "2": {"support"}, "3": set(), "4": set()}
    pick = evaluate.pick_per_label(KEYS, GOLD, r, m)
    assert pick["stability"] == "rules" and pick["support"] == "model"
    assert evaluate.combine("per_label", r, m, KEYS, pick) == GOLD


def test_choice_prefers_the_simpler_one_when_close():
    assert choose.best({"v1": 0.695, "v2": 0.70, "v3": 0.60}) == "v1"
    assert choose.best({"v1": 0.60, "v2": 0.70, "v3": 0.705}) == "v2"


def test_split_puts_every_later_review_in_the_test_part():
    rows = [{"key": str(i), "date": d} for i, d in enumerate(["2025-12-31", "2026-01-01", "2026-01-02"])]
    dev, test = make_sample.pool(rows, "dev", "2026-01-01"), make_sample.pool(rows, "test", "2026-01-01")
    assert [r["key"] for r in dev] == ["0"] and [r["key"] for r in test] == ["1", "2"]
    assert make_sample.pick(rows, 2, 1) == make_sample.pick(list(reversed(rows)), 2, 1)      # 和读入顺序无关


def test_quotes_are_stripped_before_going_into_the_repository():
    rec = {"key": "k", "quotes": [{"turn": 1, "label": "support", "quote": "客服不理人", "check": "exact"}]}
    assert run_llm.public(rec, "客服不理人")["quotes"] == [{"turn": 1, "label": "support", "check": "exact", "chars": 5}]
    rec["quotes"][0] |= {"check": "made_up", "quote": "客服打我"}
    out = run_llm.public(rec, "客服不理人")["quotes"][0]
    assert out["why"] == "absent" and "quote" not in out
    assert run_llm.public(rec, "客服不理人", "例子：客服打我")["quotes"][0]["why"] == "from_prompt"


def test_rerun_comparison_counts_each_side():
    old = {"1": {"stability"}, "2": {"support", "account"}, "3": set(), "9": {"content"}}
    r = rerun_check.compare(old, {"1": {"stability"}, "2": {"support"}, "3": {"content"}})
    assert (r["n"], r["same_all"], r["only_first"], r["only_again"]) == (3, 1, 1, 1)


def test_author_agreement():
    r = score_author.agreement({"1": ["stability"], "2": ["none"], "3": ["none"], "4": []}, GOLD)
    assert r["n"] == 3 and r["same_all"] == pytest.approx(2 / 3) and r["different"] == ["2"]
    with pytest.raises(ValueError, match="不认识"):
        score_author.agreement({"1": ["typo"]}, GOLD)


def test_weekly_counts_and_baseline_window_in_the_alert_study():
    idx = np.array([0, 0, 1, 9])
    L = np.zeros((4, len(alert_study.LABELS)), int)
    L[[0, 2, 3], 1] = 1
    n, K = alert_study.counts(idx, L, 10)
    assert list(n) == [2, 1, 0, 0, 0, 0, 0, 0, 0, 1] and list(K[:, 1]) == [1, 1, 0, 0, 0, 0, 0, 0, 0, 1]
    cfg = {**alerts.DEFAULT, "min_now": 1, "min_before": 1}
    assert alert_study.usable_weeks(n, cfg) == [1, 9]           # 第 9 周往前数 8 周，只剩第 1 周
    assert alert_study.usable_weeks(n, {**cfg, "min_before": 2}) == [1]


def test_the_judge_only_looks_eight_weeks_back():
    n, K = np.full(12, 20), np.zeros((12, len(alert_study.LABELS)), int)
    K[1, 0] = 20                                                # 十周前爆发过一次，不该算进比较
    K[11, 0] = 5
    ours, _ = alert_study.judge(n, K, 11, alerts.DEFAULT, alert_study.Memo(alerts.DEFAULT))
    assert ours[0] and not ours[1:].any()


def test_volume_alerts_count_empty_weeks_too():
    rows = [{"date": "2026-01-05", "labels": "a"}] + [{"date": "2026-03-23", "labels": ""}] * 12
    r = alert_study.volume_alerts(rows, [], alerts.DEFAULT)
    assert [a["week"] for a in r["alerts"]] == ["2026-03-23"] and r["usable_weeks"] == 3   # 3-9、3-16、3-23 三周往前都够 8 周


def test_shuffled_dates_rarely_alarm_and_a_real_jump_does():
    rng = np.random.default_rng(1)
    dates = [f"2026-{m:02d}-{d:02d}" for m in (1, 2, 3, 4) for d in range(1, 29) for _ in range(6)]
    L = np.zeros((len(dates), len(alert_study.LABELS)), int)
    L[:, 0] = rng.random(len(dates)) < 0.15
    late = np.array([d >= "2026-04-20" for d in dates])
    L[late, 2] = rng.random(late.sum()) < 0.6
    old, alert_study.REPS = alert_study.REPS, 40
    try:
        r = alert_study.study(dates, L, alerts.DEFAULT, rng)
    finally:
        alert_study.REPS = old
    assert {a["label"] for a in r["real_alerts"]} == {alert_study.LABELS[2]}
    assert r["false_alarm_per_report"] < 0.1 < r["two_sigma_false_alarm_per_report"]
    assert r["power"]["2x"]["mean"] < r["power"]["5x"]["mean"] > 0.6

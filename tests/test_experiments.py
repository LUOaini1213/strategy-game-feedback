"""实验脚本里的计算。数据都是手编的小例子。"""
import numpy as np
import pytest

import alert_study
import build_docs
import choose
import compile_gold
import evaluate
import make_sample
import recheck
import relabel_check
import rerun_check
import run_llm
import score_author
import train_small
from gfw import alerts, store, weekly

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
    ours = alert_study.judge(n, K, 11, alerts.DEFAULT, alert_study.Memo(alerts.DEFAULT))["ours"]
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


def test_the_judge_agrees_with_the_weekly_report_on_random_weeks():
    """报警研究为了快，另写了一份数条数的代码。这里确认它和周报用的是同一条规则。"""
    rng, labels = np.random.default_rng(4), alert_study.LABELS
    dates = [weekly.shift("2026-01-05", int(w)) for w in rng.integers(0, 12, 700)]
    L = (rng.random((700, len(labels))) < 0.03).astype(int)
    L[np.array(dates) == "2026-03-16", 2:4] |= rng.random((sum(d == "2026-03-16" for d in dates), 2)) < 0.15
    rows = [{"date": d, "stars": 1, "labels": [x for x, y in zip(labels, r) if y]} for d, r in zip(dates, L)]
    n, K = alert_study.counts(np.array([alert_study.weekly.dt.date.fromisoformat(d).toordinal() for d in dates]) // 7
                              - alert_study.weekly.dt.date(2026, 1, 5).toordinal() // 7, L, 12)
    hits = 0
    for w in alert_study.usable_weeks(n, alerts.DEFAULT):
        ours = alert_study.judge(n, K, w, alerts.DEFAULT, alert_study.Memo(alerts.DEFAULT))["ours"]
        real = {i["label"]: i for i in weekly.summarise(rows, weekly.shift("2026-01-05", w), labels)["items"]}
        lo = max(0, w - 8)
        for j, x in enumerate(labels):
            assert bool(ours[j]) == real[x]["alert"]
            assert (int(K[lo:w, j].sum()), int(n[lo:w].sum())) == (real[x]["k_before"], real[x]["n_before"])
        hits += int(ours.sum())
    assert hits >= 1


def test_the_study_passes_the_four_numbers_on_unchanged():
    n, K, seen = np.array([30, 20]), np.zeros((2, len(alert_study.LABELS)), int), []
    K[0, 0], K[1, 0] = 4, 7
    alert_study.judge(n, K, 1, alerts.DEFAULT, lambda *a: seen.append(a) or False)
    assert seen[0] == (7, 20, 4, 30)


def test_fair_control_adds_the_same_count_and_ratio():
    n, K = np.full(9, 20), np.zeros((9, len(alert_study.LABELS)), int)
    K[8, 0], K[8, 1], K[:8, 1] = 1, 5, 1                      # 第一类只来 1 条；第二类从每周 1 条变成 5 条
    K[:8, 2], K[8, 2] = 4, 7                                  # 第三类每周都是 4 条，这周 7 条，不到 2 倍
    said = alert_study.judge(n, K, 8, alerts.DEFAULT, alert_study.Memo(alerts.DEFAULT))
    assert list(said["two_sigma"][:3]) == [True, True, True] and list(said["two_sigma_guarded"][:3]) == [False, True, False]


def test_day_shuffle_keeps_each_day_together():
    days = np.array(["d1"] * 3 + ["d2"] * 2 + ["d3"] * 4)
    orders = set()
    for seed in range(20):
        got = alert_study.shuffle_days(days, np.random.default_rng(seed))
        assert sorted(got) == list(range(9))
        order = [d for i, d in enumerate(days[got]) if i == 0 or days[got][i - 1] != d]
        assert len(order) == 3                               # 每一天都是连着的一整块
        orders.add(tuple(order))
    assert len(orders) > 3


def test_made_up_rate_counts_first_answers_only(tmp_path, monkeypatch):
    q = lambda turn, check, why=None: {"turn": turn, "label": "support", "check": check, "chars": 3, **({"why": why} if why else {})}   # noqa: E731
    base = {"timeouts": 0, "errors": 0, "status": "ok", "seconds": 2.0}
    rows = [{**base, "key": "a", "quotes": [q(1, "exact"), q(1, "made_up", "from_prompt"), q(2, "made_up", "absent")], "requoted": True,
             "first": ["support", "account"], "final": ["support"], "bad_format": 1, "calls": 3},
            {**base, "key": "b", "quotes": [q(1, "loose"), q(1, "exact")], "requoted": False, "first": ["support"], "final": ["support"],
             "bad_format": 0, "calls": 1}]
    store.write_jsonl(tmp_path / "llm" / "test" / "m.jsonl", rows)
    monkeypatch.setattr(evaluate, "DATA", tmp_path)
    h = evaluate.model_health("test", "m")
    assert (h["quotes"], h["exact"], h["loose"], h["made_up"], h["made_up_rate"]) == (4, 2, 1, 1, 0.25)
    assert h["why"]["from_prompt"] == 1 and h["why"]["absent"] == 0 and h["labels_lost_after_check"] == 1
    assert (h["bad_format"], h["calls"], h["asked_again"]) == (1, 4, 1)


def test_methods_are_scored_against_the_author_not_the_reference():
    r = evaluate.rules("v2")
    keys = sorted(evaluate.gold("test"))[:60]
    got = score_author.methods_against_author({k: sorted(r[k]) or ["none"] for k in keys})       # 假装作者的答案和关键词一模一样
    assert got["rules_vs_author"] == pytest.approx(1.0) and got["rules_vs_gold_same_60"] < 0.9


def test_rerun_sample_comes_only_from_the_later_part():
    rows = [{"key": f"{i:03d}"} for i in range(50)]
    got = rerun_check.pick_later(rows, 30, 10)
    assert len(set(got)) == 10 and min(got) >= "030"


def test_sampling_is_random_not_the_first_few():
    rows = [{"key": f"{i:03d}"} for i in range(200)]
    got = [r["key"] for r in make_sample.pick(rows, 40, 7)]
    assert len(set(got)) == 40 and got != sorted(got) and max(got) > "120"


def test_unknown_placeholder_in_a_document_is_an_error():
    assert build_docs.fill("{{a}} 条", {"a": 3}) == "3 条"
    with pytest.raises(KeyError):
        build_docs.fill("{{typo}}", {"a": 3})


def test_the_second_calculation_complains_when_a_saved_number_is_wrong(monkeypatch):
    with pytest.raises(SystemExit) as e:
        recheck.main()
    assert e.value.code == 0
    real = recheck.js

    def wrong(name):
        d = real(name)
        if name == "eval_test.json":
            next(iter(d["methods"].values()))["macro_f1"] += 0.001
        return d
    monkeypatch.setattr(recheck, "js", wrong)
    with pytest.raises(SystemExit) as e:
        recheck.main()
    assert e.value.code == 1


def test_relabelled_sixty_are_compared_with_both_answers(tmp_path):
    p = tmp_path / "r.txt"
    p.write_text("1 S\n2 -\n", encoding="utf-8")
    again = relabel_check.read(p, {"1": "1", "2": "2"})
    assert again == {"1": {"stability"}, "2": set()}
    r = relabel_check.compare(again, GOLD, {"1": set(), "2": {"support"}}, {"1": {"stability"}, "2": set()})
    assert (r["n"], r["same_all"]) == (2, 1) and r["against_again"]["model"] == 1 and r["against_again"]["rules"] == 0
    assert r["against_gold"]["rules"] == pytest.approx(0.5)
    p.write_text("1 S\n1 -\n", encoding="utf-8")
    with pytest.raises(ValueError, match="重复"):
        relabel_check.read(p, {"1": "1"})


def test_extra_controls_match_a_second_calculation(monkeypatch):
    monkeypatch.setattr(evaluate.stats, "boot", lambda f, n, **k: (0.0, 0.0))                  # 只核对点数，不等重抽样
    monkeypatch.setattr(evaluate.stats, "boot_groups", lambda f, groups, **k: (0.0, 0.0))
    g, r, m = evaluate.gold("test"), evaluate.rules("v2"), evaluate.model("test", "qwen3.5-4b__v3")
    x, v1 = evaluate.extra_checks("test", sorted(g), g, r, m), evaluate.rules("v1")

    def average(pred, labels=evaluate.LABELS):
        have = [float(v) for v in recheck.f1_scores(g, pred, labels).values() if v is not None]
        return sum(have) / len(have)

    big = [t for t in evaluate.LABELS if sum(t in v for v in g.values()) >= 10]
    union = {k: v1[k] | r[k] for k in g}
    assert x["more_rules"]["macro_f1"] == pytest.approx(average(union))
    assert x["model_vs_more_rules"]["diff"] == pytest.approx(average(m) - average(union))
    assert x["big_labels"]["n"] == len(big) == 6 and x["big_labels"]["model"] == pytest.approx(average(m, big))
    assert x["big_labels"]["diff"] == pytest.approx(average(m, big) - average(r, big))
    assert x["by_week"]["diff"] == pytest.approx(average(m) - average(r)) and x["by_week"]["groups"] == 136


def test_small_trained_classifier_learns_an_easy_case():
    yes, no = ["一直閃退", "又閃退了", "閃退不能玩", "打開就閃退"], ["很好玩", "畫面好看", "很喜歡", "推薦給朋友", "好玩推薦"]
    bags = [train_small.pieces(x) for x in yes + no]
    Y = np.array([[i < len(yes), False] for i in range(len(bags))])
    s = train_small.scores(bags, Y, [train_small.pieces(x) for x in ("今天閃退", "推薦好玩")], 3.0)
    assert s[0, 0] > 0 > s[1, 0] and (s[:, 1] == -np.inf).all()
    assert set(train_small.pieces("Pay to WIN")) == {"w:pay", "w:to", "w:win", "w:pay to", "w:to win"}

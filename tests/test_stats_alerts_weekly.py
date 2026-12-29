import itertools
import math

import numpy as np
import pytest
from gfw import alerts, stats, weekly


def test_wilson_known_values():
    lo, hi = stats.wilson(3, 20)                    # 手算：0.0524 到 0.3604
    assert (round(lo, 4), round(hi, 4)) == (0.0524, 0.3604)
    assert stats.wilson(0, 10)[0] == 0 and stats.wilson(10, 10)[1] == 1 and stats.wilson(0, 0) == (0, 1)


def test_fisher_matches_hand_example_and_full_enumeration():
    assert stats.fisher_more(3, 5, 1, 10) == pytest.approx(231 / 3003)
    marks = [1] * 3 + [0] * 6                        # 9 条里 3 条是这类，任取 4 条，全部列一遍
    draws = [sum(c) for c in itertools.combinations(marks, 4)]
    for k in range(4):
        assert stats.fisher_more(k, 4, 3 - k, 5) == pytest.approx(sum(d >= k for d in draws) / len(draws))
    assert stats.fisher_more(0, 5, 0, 10) == 1.0


def test_prf_and_averages_by_hand():
    g, p = np.array([1, 1, 1, 0, 0]), np.array([1, 1, 0, 1, 0])
    r = stats.prf(g, p)
    assert (r["precision"], r["recall"], r["f1"]) == pytest.approx((2 / 3, 2 / 3, 2 / 3))
    assert stats.prf([0, 0], [0, 0])["recall"] is None and stats.prf([1, 0], [0, 0])["precision"] is None
    G = np.array([[1, 0, 0], [1, 1, 0], [0, 0, 0]], bool)
    P = np.array([[1, 0, 0], [0, 1, 0], [0, 1, 0]], bool)
    assert stats.macro_f1(G, P) == pytest.approx((2 / 3 + 2 / 3) / 2)      # 第三类两边都没有，不参加平均
    assert stats.micro_f1(G, P) == pytest.approx(4 / 6)


def test_kappa_by_hand():
    a, b = [1] * 5 + [0] * 5, [1] * 4 + [0] + [0] * 4 + [1]
    assert stats.kappa(a, b) == pytest.approx((0.8 - 0.5) / 0.5)
    assert stats.kappa([0, 0], [0, 0]) is None


def test_boot_covers_the_mean_and_repeats():
    x = np.arange(100)
    f = lambda i: x[i].mean()                       # noqa: E731
    lo, hi = stats.boot(f, 100, 500)
    assert lo < x.mean() < hi and (lo, hi) == stats.boot(f, 100, 500)


def test_the_interval_really_is_95_percent():
    x = np.arange(1000)
    lo, hi = stats.boot(lambda i: x[i].mean(), 1000)
    assert (hi - lo) / 2 == pytest.approx(1.96 * x.std() / math.sqrt(1000), rel=0.06)       # 90% 区间会窄 16%


def test_recall_and_precision_are_not_mixed_up():
    r = stats.prf([1, 1, 1, 0], [1, 0, 0, 0])
    assert r["recall"] == pytest.approx(1 / 3) and r["precision"] == 1


def test_group_resampling_takes_whole_groups():
    seen, groups = set(), ["a", "a", "a", "b", "b"]
    stats.boot_groups(lambda i: seen.add(tuple(sorted(i))) or 0.0, groups, 200)
    assert seen == {(0, 0, 1, 1, 2, 2), (3, 3, 4, 4), (0, 1, 2, 3, 4)}
    x = np.repeat([0.0, 1.0] * 10, 10)                       # 一组里的 10 条全一样，等于只有 20 条
    one, whole = stats.boot(lambda i: x[i].mean(), 200), stats.boot_groups(lambda i: x[i].mean(), np.repeat(np.arange(20), 10))
    assert whole[1] - whole[0] > 2.5 * (one[1] - one[0])


def test_alert_needs_all_three_conditions_and_enough_reviews():
    assert alerts.check(8, 20, 8, 160)["alert"]
    assert alerts.check(8, 9, 8, 160)["reason"] == "评论太少"
    assert alerts.check(8, 20, 5, 29)["reason"] == "评论太少"
    assert not alerts.check(2, 20, 0, 1000)["alert"]                       # 只有两条
    big = alerts.check(150, 1000, 1000, 10000)                             # 很准，但只多了一半
    assert big["p"] < 0.01 and not big["alert"]
    weak = alerts.check(3, 20, 11, 160)                                    # 有两倍多，但碰巧的机会不小
    assert weak["ratio"] > 2 and weak["p"] > 0.01 and not weak["alert"]
    new = alerts.check(4, 20, 0, 160)
    assert new["alert"] and math.isinf(new["ratio"])
    assert alerts.check(0, 20, 0, 160)["ratio"] is None


def test_volume_alert_for_games_with_few_reviews():
    quiet = [2, 1, 3, 2, 2, 2, 1, 3]                                       # 平时一周两条
    v = alerts.check_volume(19, quiet, True)
    assert v["alert"] and v["usual"] == 2
    assert not alerts.check_volume(9, quiet, True)["alert"]                # 不到 10 条
    assert not alerts.check_volume(50, [20] * 8, True)["alert"]            # 只到两倍半
    assert alerts.check_volume(60, [20] * 8, True)["alert"]
    assert not alerts.check_volume(50, [0] * 8, False)["alert"]            # 前几周没取全，不能当成本来就少


def test_history_must_reach_back_and_have_no_holes():
    old = rows([("2026-10-01", 1, []), ("2026-12-22", 1, [])])
    ok = lambda r, gaps=(): weekly.history_complete(r, "2026-12-21", 8, gaps)      # noqa: E731 前 8 周从 10-26 开始
    assert ok(old) and not ok(rows([("2026-10-26", 1, [])])) and not ok([])
    assert not ok(old, [("2026-11-01", "2026-11-10")]) and ok(old, [("2026-09-01", "2026-10-25")])
    s = weekly.summarise(old + rows([("2026-12-23", 1, [])] * 11), "2026-12-21", ["a"])
    assert s["volume"]["alert"] and s["n"] == 12 and s["volume"]["usual"] == 0
    s = weekly.summarise(old + rows([("2026-12-23", 1, [])] * 11), "2026-12-21", ["a"], gaps=[("2026-11-01", "2026-11-10")])
    assert not s["volume"]["alert"]


def test_two_sigma_rule():
    assert alerts.two_sigma([0.1, 0.2, 0.1, 0.2], 0.4) and not alerts.two_sigma([0.1, 0.2, 0.1, 0.2], 0.25)
    assert not alerts.two_sigma([0.1], 0.9)
    # 0.1、0.2、0.3：平均 0.2，标准差（除以 3 减 1）是 0.1，界线 0.4；要是除以 3，界线会变成 0.363
    assert not alerts.two_sigma([0.1, 0.2, 0.3], 0.38) and alerts.two_sigma([0.1, 0.2, 0.3], 0.41)


def rows(spec):
    return [{"date": d, "stars": s, "labels": x, "version": "1"} for d, s, x in spec]


def test_weeks_start_on_monday():
    assert weekly.monday("2026-12-27") == "2026-12-21" and weekly.monday("2026-12-28") == "2026-12-28"


def test_summary_counts_shares_and_baseline():
    data = rows([("2026-12-21", 1, ["a", "a"]), ("2026-12-27", 5, []), ("2026-12-22", 2, ["a", "b"]),
                 ("2026-12-14", 3, ["b"]), ("2026-12-15", 3, []),
                 ("2026-10-26", 1, ["b"]), ("2026-10-25", 1, ["b"])])     # 前 8 周到 10-26 为止，10-25 不算
    s = weekly.summarise(data, "2026-12-21", ["a", "b"])
    assert s["n"] == 3 and s["end"] == "2026-12-27" and s["no_problem"] == 1
    assert s["mean_stars"] == pytest.approx(8 / 3) and s["low_star_share"] == pytest.approx(2 / 3)
    a, b = s["items"]
    assert (a["label"], a["k"], a["k_before"], a["n_before"]) == ("a", 2, 0, 3)
    assert (b["k"], b["k_before"], b["n_before"]) == (1, 2, 3)
    assert a["share"] == pytest.approx(2 / 3) and a["low"] < a["share"] < a["high"]

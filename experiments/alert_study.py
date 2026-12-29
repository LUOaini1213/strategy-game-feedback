"""报警规则准不准：先看误报，再看漏报。只用日期和标签，不需要原文。

    python experiments/alert_study.py

误报：把一个游戏里评论的日期打乱，标签跟着评论走，每周条数不变。打乱之后不存在真的变多，报出来的都是误报。
打乱有两种。一条一条打乱，等于假设每条评论互不相干，算出来偏低；同一天的评论常在说同一件事，所以再做一种：
同一天的评论绑在一起，整天整天地打乱。真出过事的那几天也会被整块搬到别的周，所以这个数偏高。实际情况在两者之间。
对照有两个：平均值加两倍标准差；同一条规则再加上本项目也有的两个条件（至少 3 条、至少 2 倍），这样比才公平。
漏报：在打乱的数据里，把某一类在某一周人为变多到原来的几倍，看能不能报出来。
"""
import csv

import numpy as np
from common import DATA, RESULTS, SKILL, load_json, save_json

from gfw import alerts, llm, weekly

LABELS = list(llm.load_labels(SKILL / "config"))
REPS, SEED = 1000, 20261229


def counts(week_idx: np.ndarray, L: np.ndarray, weeks: int) -> tuple[np.ndarray, np.ndarray]:
    """每周条数 n[w] 和每周每类条数 K[w, label]。"""
    n = np.bincount(week_idx, minlength=weeks)
    K = np.stack([np.bincount(week_idx, weights=L[:, j], minlength=weeks) for j in range(L.shape[1])], 1)
    return n, K.astype(int)


class Memo:
    """同样的四个数只算一次，打乱一千次才不会太慢。"""

    def __init__(self, cfg):
        self.cfg, self.seen = cfg, {}

    def __call__(self, *a) -> bool:
        if a not in self.seen:
            self.seen[a] = alerts.check(*a, self.cfg)["alert"]
        return self.seen[a]


RULES = ("ours", "two_sigma", "two_sigma_guarded")


def judge(n, K, w: int, cfg, memo) -> dict[str, np.ndarray]:
    """第 w 周每类要不要报警：本项目的规则、平均值加两倍标准差、后者再加「至少几条、至少几倍」。"""
    lo = max(0, w - cfg["weeks_before"])
    n0, K0 = int(n[lo:w].sum()), K[lo:w].sum(0)
    ours = np.array([memo(int(K[w, j]), int(n[w]), int(K0[j]), n0) for j in range(K.shape[1])])
    ok = n[lo:w] > 0
    shares = K[lo:w][ok] / n[lo:w][ok][:, None]
    now = K[w] / n[w]
    sig = np.array([K[w, j] > 0 and alerts.two_sigma(list(shares[:, j]), now[j]) for j in range(K.shape[1])])
    enough = (K[w] >= cfg["min_hits"]) & (K[w] * n0 >= cfg["min_ratio"] * K0 * n[w])
    return {"ours": ours, "two_sigma": sig, "two_sigma_guarded": sig & enough}


def shuffle_days(days: np.ndarray, rng) -> np.ndarray:
    """整天整天地打乱：同一天的评论仍然挨在一起，一天一天换次序，再按时间先后填回去。返回每个位置换成原来的第几条。"""
    names, which = np.unique(days, return_inverse=True)
    mixed = np.concatenate([np.flatnonzero(which == d) for d in rng.permutation(len(names))])
    out = np.empty(len(days), int)
    out[np.argsort(which, kind="stable")] = mixed
    return out


def usable_weeks(n, cfg) -> list[int]:
    """条数够、可以判断的周。"""
    return [w for w in range(len(n)) if n[w] >= cfg["min_now"]
            and n[max(0, w - cfg["weeks_before"]):w].sum() >= cfg["min_before"]]


def volume_alerts(rows: list[dict], gaps, cfg) -> dict:
    """评论总条数报警在真实数据上：哪些周能判断，哪些周报了。没有评论的周也算能判断的周。"""
    n = {w: t["n"] for w, t in weekly.by_week([{**r, "labels": []} for r in rows], []).items()}
    week, last, can, hit = min(n), max(n), 0, []
    while week <= last:
        ok = weekly.history_complete(rows, week, cfg["weeks_before"], gaps)
        before = [n.get(weekly.shift(week, -i), 0) for i in range(1, cfg["weeks_before"] + 1)]
        v = alerts.check_volume(n.get(week, 0), before, ok, cfg)
        can += ok
        if v["alert"]:
            hit.append({"week": week, "n": n[week], "usual": v["usual"]})
        week = weekly.shift(week, 1)
    return {"usable_weeks": can, "alerts": hit}


def study(dates, L, cfg, rng) -> dict:
    mondays = [weekly.monday(d) for d in dates]
    first = min(mondays)
    order = {weekly.shift(first, i): i for i in range(2000)}
    idx = np.array([order[m] for m in mondays])
    weeks = int(idx.max()) + 1
    n, K = counts(idx, L, weeks)
    use, memo = usable_weeks(n, cfg), Memo(cfg)
    names = [weekly.shift(first, i) for i in range(weeks)]
    real, real_weeks = [], dict.fromkeys(RULES, 0)
    for w in use:
        said = judge(n, K, w, cfg, memo)
        ours = said["ours"]
        real_weeks = {x: real_weeks[x] + int(said[x].any()) for x in RULES}
        real += [{"week": names[w], "label": LABELS[j], "k": int(K[w, j]), "n": int(n[w])} for j in np.flatnonzero(ours)]
    out = {"reviews": len(dates), "weeks": weeks, "usable_weeks": len(use), "median_per_week": float(np.median(n[n > 0])),
           "real_alerts": real, "real_weeks_with_alert": len({r["week"] for r in real}), "real_weeks_by_rule": real_weeks}
    if not use:
        return out
    fa, fa_days = dict.fromkeys(RULES, 0), dict.fromkeys(RULES, 0)
    days, rng2 = np.array(dates), np.random.default_rng([SEED, len(dates)])
    fa_by_label = np.zeros(len(LABELS))
    reports = 0
    for _ in range(REPS):
        n2, K2 = counts(idx, L[rng.permutation(len(idx))], weeks)
        for w in use:
            said = judge(n2, K2, w, cfg, memo)
            fa = {x: fa[x] + bool(said[x].any()) for x in RULES}
            fa_by_label += said["ours"]
            reports += 1
        n3, K3 = counts(idx, L[shuffle_days(days, rng2)], weeks)
        for w in use:
            said = judge(n3, K3, w, cfg, memo)
            fa_days = {x: fa_days[x] + bool(said[x].any()) for x in RULES}
    out |= {"reports_simulated": reports, "false_alarm_per_report": fa["ours"] / reports,
            "two_sigma_false_alarm_per_report": fa["two_sigma"] / reports,
            "two_sigma_guarded_false_alarm_per_report": fa["two_sigma_guarded"] / reports,
            "by_day": {x: fa_days[x] / reports for x in RULES},
            "false_alarm_by_label": {x: v / reports for x, v in zip(LABELS, fa_by_label)}}
    out["power"] = {f"{m}x": power(idx, L, n, use, weeks, m, cfg, memo, rng) for m in (2, 3, 5)}
    return out


def power(idx, L, n, use, weeks, times, cfg, memo, rng, reps: int = 300) -> dict:
    """随机挑一周、一类，把这一周里这类的占比变成原来的 times 倍（最多到 90%），看报不报。"""
    base = L.mean(0)
    hit = {}
    for j in np.flatnonzero(L.sum(0) >= 10):        # 太少见的类没有「几倍」可谈
        target, ok = min(0.9, base[j] * times), 0
        extra = (target - base[j]) / (1 - base[j])  # 原来没有这个标签的，按这个机会补上
        for _ in range(reps):
            L2 = L[rng.permutation(len(idx))].copy()
            w = use[rng.integers(len(use))]
            m = np.flatnonzero((idx == w) & (L2[:, j] == 0))
            L2[m[rng.random(len(m)) < extra], j] = 1
            _, K2 = counts(idx, L2, weeks)
            lo = max(0, w - cfg["weeks_before"])
            ok += memo(int(K2[w, j]), int(n[w]), int(K2[lo:w, j].sum()), int(n[lo:w].sum()))
        hit[LABELS[j]] = ok / reps
    return {"by_label": hit, "mean": float(np.mean(list(hit.values()))) if hit else None}


def volume_table(cfg, rng, reps: int = 4000) -> list[dict]:
    """每周要多少条评论，才看得出一类问题变成 3 倍。平时占 5%、10%、20% 三种情况。"""
    memo, out = Memo(cfg), []
    for per_week in (10, 20, 40, 80, 150):
        for base in (0.05, 0.10, 0.20):
            k = rng.binomial(per_week, min(0.9, 3 * base), reps)
            k0 = rng.binomial(per_week * cfg["weeks_before"], base, reps)
            z = rng.binomial(per_week, base, reps)
            n0 = per_week * cfg["weeks_before"]
            out.append({"per_week": per_week, "usual_share": base,
                        "found": float(np.mean([memo(int(a), per_week, int(b), n0) for a, b in zip(k, k0)])),
                        "false_alarm_one_label": float(np.mean([memo(int(a), per_week, int(b), n0) for a, b in zip(z, k0)]))})
    return out


def guarded_table(cfg, rng, reps: int = 4000) -> list[dict]:
    """「两倍标准差加两个条件」在同样的假设下能报出来多少，和 volume_table 对着看。"""
    out, weeks = [], cfg["weeks_before"]
    for per_week in (10, 20, 40, 80, 150):
        for base in (0.05, 0.10, 0.20):
            before = rng.binomial(per_week, base, (reps, weeks))
            limit = (before / per_week).mean(1) + 2 * (before / per_week).std(1, ddof=1)
            row = {"per_week": per_week, "usual_share": base}
            for name, share in (("found", min(0.9, 3 * base)), ("false_alarm_one_label", base)):
                k = rng.binomial(per_week, share, reps)
                row[name] = float(np.mean((k / per_week > limit) & (k >= cfg["min_hits"]) & (k * weeks >= cfg["min_ratio"] * before.sum(1))))
            out.append(row)
    return out


def main():
    with open(DATA / "labeled.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    games = sorted({r["game"] for r in rows})
    cfg, rng = alerts.DEFAULT, np.random.default_rng(SEED)
    out = {"config": cfg, "reps": REPS, "labels_from": load_json(DATA / "pull_summary.json")["labels_from"],
           "games": {}}
    for g in games:
        sub = [r for r in rows if r["game"] == g]
        if all(r["labels"] != "?" for r in sub):
            L = np.array([[int(x in r["labels"].split()) for x in LABELS] for r in sub])
            out["games"][g] = study([r["date"] for r in sub], L, cfg, rng)
        else:                               # 没有用小模型标完的游戏，只看总条数
            per_week = weekly.by_week([{**r, "labels": []} for r in sub], [])
            out["games"][g] = {"reviews": len(sub), "median_per_week": float(np.median([w["n"] for w in per_week.values()])),
                               "real_alerts": []}
        out["games"][g]["volume"] = volume_alerts(sub, load_json(DATA / "pull_summary.json")["games"][g]["gaps"], cfg)
        print(g, {k: v for k, v in out["games"][g].items() if k not in ("real_alerts", "power", "false_alarm_by_label", "volume")}, flush=True)
    out["volume"] = volume_table(cfg, rng)
    out["volume_guarded"] = guarded_table(cfg, np.random.default_rng([SEED, 2]))
    save_json(RESULTS / "alerts.json", out)


if __name__ == "__main__":
    main()

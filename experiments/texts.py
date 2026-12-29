"""说明和网页里要填的数、句子和表。句子里的数都是算出来的，判断好坏的话按事先定的门槛自动写。"""
from __future__ import annotations

import facts as F
from facts import NAMES, ci2, f2, md, pct, signed

GAP = 0.05          # 事先定的：更复杂的做法要多出这么多，才值得换


def verdict(x: dict) -> str:
    """复杂做法和关键词规则比，按事先定的规则说结论。"""
    lo, hi = x["ci"]
    word = "高" if x["diff"] >= 0 else "低"
    s = f"{word} {abs(x['diff']):.2f}（95% 区间 {signed(lo)} 到 {signed(hi)}）"
    if x["diff"] > GAP and lo > 0:
        return s + "，达到了事先定的门槛，值得换"
    if hi < 0:
        return s + "，明显更差"
    return s + "，没有达到事先定的门槛"


def name_list(xs) -> str:
    return "、".join(f"「{NAMES[x]}」" for x in xs) if xs else "没有"


def games_table(d: dict) -> str:
    rows = []
    for g, v in d["pull"]["games"].items():
        a = d["alerts"]["games"].get(g, {})
        rows.append([F.GAMES[g]["name"], v["n"], f"{v['first']} 到 {v['last']}", f"{a.get('median_per_week', 0):.0f}",
                     a.get("usable_weeks", 0)])
    return md(["游戏", "抓到的评论", "日期", "有评论的周里，一周的中位数", "够条数、能判断的周"], rows)


def health_row(h: dict) -> str:
    return (f"{h['quotes']} 条依据里 {h['made_up']} 条在原文里找不到（{pct(h['made_up_rate'], 1)}，"
            f"95% 区间 {pct(h['made_up_ci'][0], 1)} 到 {pct(h['made_up_ci'][1], 1)}）")


def health_table(d: dict) -> str:
    rows = []
    for split, name in (("dev", "调试段"), ("test", "检验段"), ("new", "新游戏")):
        for key, h in d[split]["health"].items():
            m, p = key.split("__")
            w = h["why"]
            rows.append([name, F.MODEL_NAME[m], "第 " + p[1] + " 版", h["n"], h["quotes"], f"{h['made_up']}（{pct(h['made_up_rate'], 1)}）",
                         w["spliced"], w["script"] + w["reworded"], w["absent"], h["bad_format"], h["timeouts"], h["no_result"],
                         f"{h['seconds_median']:.1f}"])
    return md(["在哪一段", "模型", "提示词", "评论", "依据", "找不到原话", "其中：用省略号拼接", "其中：改了字", "其中：原文没有这个意思",
               "格式错误", "超时", "没有结果", "每条用时（秒，中位数）"], rows)


def alert_rows(d: dict) -> str:
    real = {(r["game"], r["week"], r["label"]): r for r in d["real"]["alerts"]}
    rows = []
    for g, v in d["alerts"]["games"].items():
        for a in v["real_alerts"]:
            r = real[(g, a["week"], a["label"])]
            rows.append([F.GAMES[g]["name"], a["week"], NAMES[a["label"]], f"{a['k']} / {a['n']}", "是" if r["same_event"] else "不是", r["what"]])
    return md(["游戏", "那一周的周一", "哪一类", "条数 / 当周评论", "读原文：说的是同一件事吗", "发生了什么"], rows)


def jump_rows(d: dict) -> str:
    real = {(r["game"], r["week"]): r for r in d["real"]["volume"]}
    rows = []
    for g, v in d["alerts"]["games"].items():
        for a in v["volume"]["alerts"]:
            r = real[(g, a["week"])]
            rows.append([F.GAMES[g]["name"], a["week"], a["n"], f"{a['usual']:.1f}", "是" if r["same_event"] else "不是", r["what"]])
    return md(["游戏", "那一周的周一", "这一周条数", "前 8 周平均", "读原文：说的是同一件事吗", "发生了什么"], rows)


def volume_table(d: dict) -> str:
    vs = d["alerts"]["volume"]
    return md(["每周评论条数"] + [f"平时占 {pct(b)}" for b in (0.05, 0.1, 0.2)],
              [[n] + [pct(F.volume(d, n, b)) for b in (0.05, 0.1, 0.2)] for n in sorted({r["per_week"] for r in vs})])


def values(d: dict, rows: list[dict]) -> dict:
    t, n, dev = d["test"], d["new"], d["dev"]
    R, M, H = (x[2] for x in F.three(d, "test"))
    Rn, Mn, Hn = (x[2] for x in F.three(d, "new"))
    c, ch = d["pick"], d["choice"]
    base, ver = c["model"].split("__")
    ours, sig = F.false_alarms(d, "false_alarm_per_report"), F.false_alarms(d, "two_sigma_false_alarm_per_report")
    h = t["health"][c["model"]]
    al = d["alerts"]["games"]
    weak = F.weak(d)
    few = [x for x in F.LABELS if t["gold_counts"][x] < F.MIN_GOLD]
    author = d["author"]
    un = t["methods"][c["model"] + "__unchecked"]
    v = {
        "n_reviews": f"{sum(g['n'] for g in d['pull']['games'].values()):,}", "n_games": len(d["pull"]["games"]),
        "requests": f"{d['pull']['requests']:,}", "requests_ok": d["pull"]["requests_with_data"],
        "pull_day": d["pull"]["first_run"][:10], "games_table": games_table(d),
        "n_gold": d["agree"]["all"]["n"], "n_dev": dev["n"], "n_test": t["n"], "n_new": n["n"],
        "same_share": pct(d["agree"]["all"]["same_all_share"], 1), "same_n": d["agree"]["all"]["same_all"], "decided": d["agree"]["decided"],
        "kappa_table": md(["问题", "第一遍", "第二遍", "一致率", "kappa"],
                          [[NAMES[x], k["first"], k["second"], pct(k["agree"], 1), f2(k["kappa"])] for x, k in d["agree"]["all"]["labels"].items()]),
        "author": ("作者尚未核对" if author is None else
                   f"作者盲标了 {author['n']} 条，整条完全一样的占 {pct(author['same_all'])}（95% 区间 {pct(author['same_all_ci'][0])} 到 {pct(author['same_all_ci'][1])}）"),
        "rules_macro": f2(R["macro_f1"]), "rules_ci": ci2(R["macro_ci"]), "rules_micro": f2(R["micro_f1"]),
        "model_macro": f2(M["macro_f1"]), "model_ci": ci2(M["macro_ci"]), "model_micro": f2(M["micro_f1"]),
        "hybrid_macro": f2(H["macro_f1"]), "hybrid_ci": ci2(H["macro_ci"]), "hybrid_micro": f2(H["micro_f1"]),
        "model_vs": verdict(t["vs_rules"]["model"]), "hybrid_vs": verdict(t["vs_rules"]["hybrid"]), "hybrid_way": F.WAY[c["hybrid"]],
        "overall_test": F.overall_table(d, "test"), "labels_test": F.label_table(d, "test"),
        "overall_dev": F.overall_table(d, "dev"), "labels_dev": F.label_table(d, "dev"),
        "overall_new": F.overall_table(d, "new"), "labels_new": F.label_table(d, "new"),
        "rules_dev": f2(dev["methods"][f"rules_{c['rules']}"]["macro_f1"]), "rules1_dev": f2(dev["methods"]["rules_v1"]["macro_f1"]),
        "model_dev": f2(dev["methods"][c["model"]]["macro_f1"]),
        "rules_drop": f"{dev['methods'][f'rules_' + c['rules']]['macro_f1'] - R['macro_f1']:.2f}",
        "model_drop": f"{dev['methods'][c['model']]['macro_f1'] - M['macro_f1']:.2f}",
        "clean_rules": pct(R["false_alarm_on_clean"]), "clean_model": pct(M["false_alarm_on_clean"]), "n_clean": t["gold_none"],
        "weak": name_list(weak), "few": name_list(few), "good": name_list([x for x in F.LABELS if x not in weak]),
        "model_name": F.MODEL_NAME[base], "prompt_no": ver[1],
        "prompt_table": md(F.PROMPT_HEAD, F.prompt_rows(d)),
        "screen_n": ch["screen_n"],
        "screen_table": md(["模型", "宏平均 F1", "微平均 F1", "没问题的被打标签"],
                           [[F.MODEL_NAME[k], f2(s["macro_f1"]), f2(s["micro_f1"]), pct(s["false_alarm_on_clean"])] for k, s in ch["screen"].items()]),
        "ways_table": md(["组合方式", "调试段宏平均 F1"], [[F.WAY[k], f2(s)] for k, s in ch["ways"].items()]),
        "after_ways": "、".join(f"「{F.WAY[k]}」{f2(x)}" for k, x in t["other_ways_afterwards"].items()),
        "first_to_chosen": f"{signed(ch['first_to_chosen']['diff'])}（95% 区间 {signed(ch['first_to_chosen']['ci'][0])} 到 {signed(ch['first_to_chosen']['ci'][1])}）",
        **{f"q_{k}": dev["health"][f"{base}__{k}"]["quotes"] for k in ("v1", "v2", "v3", "v4")},
        **{f"macro_{k}": f2(dev["methods"][f"{base}__{k}"]["macro_f1"]) for k in ("v1", "v2", "v3", "v4")},
        **{f"micro_{k}": f2(dev["methods"][f"{base}__{k}"]["micro_f1"]) for k in ("v1", "v2", "v3", "v4")},
        **{f"clean_{k}": pct(dev["methods"][f"{base}__{k}"]["false_alarm_on_clean"]) for k in ("v1", "v2", "v3", "v4")},
        "per_label": "；".join(f"{NAMES[k]}听{'关键词' if s == 'rules' else '模型'}的" for k, s in c["per_label"].items()),
        "health": health_row(h), "health_table": health_table(d), "made_up": h["made_up"], "quotes": h["quotes"],
        "loose": h["loose"], "absent": h["why"]["absent"], "spliced": h["why"]["spliced"], "changed": h["why"]["script"] + h["why"]["reworded"],
        "bad_format": h["bad_format"], "timeouts": h["timeouts"], "no_result": h["no_result"], "calls": h["calls"],
        "sec": f"{h['seconds_median']:.1f}", "sec95": f"{h['seconds_p95']:.1f}", "lost": h["labels_lost_after_check"],
        "unchecked_macro": f2(un["macro_f1"]), "asked_again": h["asked_again"],
        "fmt_free": d["basics"]["format"]["bad_without_schema"], "fmt_schema": d["basics"]["format"]["bad_with_schema"],
        "fmt_n": d["basics"]["format"]["asked"],
        "fa": pct(ours[0], 1), "fa_lo": pct(ours[1], 1), "fa_hi": pct(ours[2], 1), "sig": pct(sig[0]), "sig_hi": pct(sig[2]),
        "fa_table": md(["游戏", "能判断的周", "一份周报误报的机会：本规则", "平均值加两倍标准差", "真实数据里报警的周"],
                       [[F.GAMES[g]["name"], a["usable_weeks"], pct(a["false_alarm_per_report"], 1), pct(a["two_sigma_false_alarm_per_report"]),
                         a["real_weeks_with_alert"]] for g, a in al.items() if "reports_simulated" in a]),
        "alert_table": alert_rows(d), "n_alerts": len(d["real"]["alerts"]), "n_true": sum(r["same_event"] for r in d["real"]["alerts"]),
        "n_alert_weeks": len({(r["game"], r["week"]) for r in d["real"]["alerts"]}),
        "jump_table": jump_rows(d), "n_jumps": sum(len(a["volume"]["alerts"]) for a in al.values()),
        "jump_weeks": sum(a["volume"]["usable_weeks"] for a in al.values()), "n_jumps_true": sum(r["same_event"] for r in d["real"]["volume"]),
        "volume_table": volume_table(d), "v20": pct(F.volume(d, 20, 0.1)), "v40": pct(F.volume(d, 40, 0.1)), "v80": pct(F.volume(d, 80, 0.1)),
        "usable": sum(a["usable_weeks"] for a in al.values()), "sgz_week": f"{al['sgz_tw']['median_per_week']:.0f}",
        "new_rules": f2(Rn["macro_f1"]), "new_rules_ci": ci2(Rn["macro_ci"]), "new_model": f2(Mn["macro_f1"]), "new_model_ci": ci2(Mn["macro_ci"]),
        "new_rules_micro": f2(Rn["micro_f1"]), "new_model_micro": f2(Mn["micro_f1"]), "new_hybrid": f2(Hn["macro_f1"]),
        "new_drop": f"{R['macro_f1'] - Rn['macro_f1']:.2f}", "new_model_drop": f"{M['macro_f1'] - Mn['macro_f1']:.2f}",
        "new_content": pct(n["gold_counts"]["content"] / n["n"]), "new_content_recall": pct(Rn["labels"]["content"]["recall"]),
        "new_content_precision": pct(Rn["labels"]["content"]["precision"]),
        "planted": d["mut"]["planted"], "caught": d["mut"]["caught"],
    }
    return v


def page_data(d: dict, rows: list[dict]) -> dict:
    v = values(d, rows)
    games = F.weeks_for_page(rows, F.CFG, d["pull"]["games"])
    from common import DATA, load_json
    para = load_json(DATA / "paraphrases.json")
    start = {"game": 0, "week": 0}
    for i, g in enumerate(games):
        for j, w in enumerate(g["weeks"]):
            for p in para.values():
                if p["game"] == g["id"] and p["week"] == w["w"]:
                    w["examples"] = [f"{e['date']}，{e['stars']} 星：{e['text']}" for e in p["examples"]]
            if g["id"] == para["alert"]["game"] and w["w"] == para["alert"]["week"]:
                start = {"game": i, "week": j}
    three = F.three(d, "test")
    vol = d["alerts"]["volume"]
    from page_text import CASES, SOURCE, paragraphs
    return {"labels": [{"id": k, "name": x["name"], "def": x["def"], "check": x["check"]} for k, x in F.LABELS.items()],
            "games": games, "start": start,
            "compare": {"n": d["test"]["gold_counts"], "methods": [{"id": i, "name": n, "labels": {
                k: {m: s["labels"][k][m] for m in ("recall", "precision", "f1")} for k in F.LABELS}} for i, n, s in three]},
            "check": {"source": SOURCE, "cases": CASES},
            "prompts": {"head": [[h, 1 if i > 2 else 0] for i, h in enumerate(F.PROMPT_HEAD)], "rows": F.prompt_rows(d)},
            "alarm": {"tiles": [{"v": v["fa"], "k": "本规则：一份周报出现误报的机会"}, {"v": v["sig"], "k": "常见做法（平均值加两倍标准差）的误报机会"},
                                {"v": f"{v['n_true']} / {v['n_alerts']}", "k": "真实数据里的报警，读原文后确认说的是同一件事"}],
                      "volume": {"per_week": sorted({r["per_week"] for r in vol}), "lines": [
                          {"name": f"平时占 {pct(b)}", "v": [round(r["found"], 3) for r in vol if r["usual_share"] == b]} for b in (0.05, 0.1, 0.2)]}},
            "text": paragraphs(v)}

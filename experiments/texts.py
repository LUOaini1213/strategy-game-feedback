"""说明和网页里要填的数、句子和表。句子里的数都是算出来的，判断好坏的话按事先定的门槛自动写。"""
from __future__ import annotations

import facts as F
from facts import NAMES, ci2, f2, md, pct, signed

from gfw import stats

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
                     a["usable_weeks"] if "usable_weeks" in a else "没有跑小模型"])
    return md(["游戏", "抓到的评论", "日期", "有评论的周里，一周的中位数", "够条数、能判断的周"], rows)


def health_row(h: dict) -> str:
    return (f"{h['quotes']} 条依据里 {h['made_up']} 条在原文里找不到（{pct(h['made_up_rate'], 1)}，"
            f"95% 区间 {pct(h['made_up_ci'][0], 1)} 到 {pct(h['made_up_ci'][1], 1)}）")


def health_table(d: dict) -> str:
    rows = []
    for name, group in (("调试段", d["dev"]["health"]), ("检验段", d["test"]["health"]), ("新游戏", d["new"]["health"]),
                        ("全部评论", {d["pick"]["model"]: d["all"]})):
        for key, h in group.items():
            m, p = key.split("__")
            w = h["why"]
            rows.append([name, F.MODEL_NAME[m], "第 " + p[1] + " 版", h["n"], h["quotes"], f"{h['made_up']}（{pct(h['made_up_rate'], 1)}）",
                         w["too_short"], w["spliced"], w["script"] + w["reworded"], w["from_prompt"], w["absent"], h["bad_format"], h["timeouts"], h["no_result"],
                         f"{h['seconds_median']:.1f}"])
    return md(["在哪一段", "模型", "提示词", "评论", "依据", "没过关", "其中：只抄了一个字", "其中：用省略号拼接", "其中：改了字", "其中：抄了提示词", "其中：别的",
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


def control_table(d: dict) -> str:
    """三种报警规则放在一起比：误报（两种打乱办法）、漏报、真实数据里报了几周。"""
    al = [a for a in d["alerts"]["games"].values() if "reports_simulated" in a]
    names = (("ours", "false_alarm_per_report", "本项目的规则"), ("two_sigma", "two_sigma_false_alarm_per_report", "平均值加两倍标准差"),
             ("two_sigma_guarded", "two_sigma_guarded_false_alarm_per_report", "平均值加两倍标准差，再要求至少 3 条、至少 2 倍"))
    found = {"ours": pct(F.volume(d, 20, 0.1)), "two_sigma": "没有算", "two_sigma_guarded": pct(F.volume(d, 20, 0.1, "volume_guarded"))}
    return md(["规则", "误报：一条一条打乱", "误报：整天整天打乱", "每周 20 条、平时占 10% 的问题翻到 3 倍，报得出来", "真实数据里报警的周"],
              [[n, pct(F.false_alarms(d, k)[0], 1), pct(F.false_alarms(d, f"by_day/{r}")[0], 1), found[r], sum(a["real_weeks_by_rule"][r] for a in al)]
               for r, k, n in names])


def volume_table(d: dict) -> str:
    vs = d["alerts"]["volume"]
    return md(["每周评论条数"] + [f"平时占 {pct(b)}" for b in (0.05, 0.1, 0.2)],
              [[n] + [pct(F.volume(d, n, b)) for b in (0.05, 0.1, 0.2)] for n in sorted({r["per_week"] for r in vs})])


PROMPT_STORY = (
    "四版的宏平均 F1 依次是 {macro_v1}、{macro_v2}、{macro_v3}、{macro_v4}，看着一路往上，但 {n_dev} 条评论太少，每一步的差都在误差范围里。"
    "从第一版到选中的第 {prompt_no} 版，差是 {first_to_chosen}。**所以不能说「改提示词明显提高了准确率」。**\n\n"
    "学到的是另一件事：第四版让模型先抄句子、再选标签，它就每句都抄，依据从 {q_v3} 条变成 {q_v4} 条，再给每句硬安一个标签。"
    "没有问题的评论被误打标签从 {clean_v3} 升到 {clean_v4}，微平均 F1 从 {micro_v3} 降到 {micro_v4}。"
    "按事先定的规则（宏平均差不到 0.01 就选更早的），用第 {prompt_no} 版。")
NEW_STORY = (
    "这个游戏的评论和之前的很不一样：{new_content} 的评论属于「玩法内容与时间投入」，多半在说实际玩法和广告不一样，别的 9 类都不到 10 条，所以宏平均 F1 晃得很厉害，更要看微平均。\n\n"
    "- 小模型：宏平均 {new_model}（95% 区间 {new_model_ci}），微平均 {new_model_micro}。检验段上是 {model_macro} 和 {model_micro}。{new_model_say}\n"
    "{new_ones}- 关键词规则：宏平均 {new_rules}（95% 区间 {new_rules_ci}），微平均 {new_rules_micro}。检验段上是 {rules_macro} 和 {rules_micro}。小模型比它{new_vs}。\n"
    "- 评论最多的「玩法内容与时间投入」，小模型查全率 {new_content_recall}，查准率 {new_content_precision}。\n"
    "- 复核时补算：两版关键词合起来用，微平均是 {more_new_micro}，小模型是 {new_model_micro}。所以在这个游戏上，没有证据说小模型比关键词好。\n"
    "- 出报告不用改代码，只改一个配置文件。但准确率要自己抽样核对，不能照搬原来的数。")


def values(d: dict, rows: list[dict]) -> dict:
    t, n, dev = d["test"], d["new"], d["dev"]
    R, M, H = (x[2] for x in F.three(d, "test"))
    Rn, Mn, Hn = (x[2] for x in F.three(d, "new"))
    c, ch = d["pick"], d["choice"]
    base, ver = c["model"].split("__")
    ours, sig = F.false_alarms(d, "false_alarm_per_report"), F.false_alarms(d, "two_sigma_false_alarm_per_report")
    by_day, guard = F.false_alarms(d, "by_day/ours"), F.false_alarms(d, "two_sigma_guarded_false_alarm_per_report")
    h, ex, exn, again = t["health"][c["model"]], t["extra"], n["extra"], d["relabel"]
    wrong_weeks = {(r["game"], r["week"]) for r in d["real"]["alerts"]} - {(r["game"], r["week"]) for r in d["real"]["alerts"] if r["same_event"]}
    al = d["alerts"]["games"]
    weak = F.weak(d)
    few = [x for x in F.LABELS if t["gold_counts"][x] < F.MIN_GOLD]
    author = d["author"]
    un = t["methods"][c["model"] + "__unchecked"]
    drop = {k: dev["methods"][m]["macro_f1"] - x["macro_f1"] for k, m, x in (("rules", f"rules_{c['rules']}", R), ("model", c["model"], M))}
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
        "rules_drop": f"{drop['rules']:.2f}", "model_move": f"{'降到' if drop['model'] > 0 else '升到'} {f2(M['macro_f1'])}",
        "rules1_test": f2(t["rules_v1_afterwards"]), "few_line": F.MIN_GOLD,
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
        "loose": h["loose"], "all_n": f"{d['all']['n']:,}", "all_quotes": f"{d['all']['quotes']:,}", "all_made_up": d["all"]["made_up"],
        "all_short": d["all"]["why"]["too_short"], "all_not_there": d["all"]["made_up"] - d["all"]["why"]["too_short"],
        "all_rate": pct(d["all"]["made_up_rate"], 1), "all_prompt": d["all"]["why"]["from_prompt"], "all_noresult": d["all"]["no_result"],
        "all_bad": d["all"]["bad_format"], "all_timeouts": d["all"]["timeouts"],
        "rr_n": d["rerun"]["n"], "rr_same": d["rerun"]["same_all"], "rr_ci": f"{pct(d['rerun']['same_all_ci'][0])} 到 {pct(d['rerun']['same_all_ci'][1])}",
        "rr_first": d["rerun"]["only_first"], "rr_again": d["rerun"]["only_again"], "rr_earlier": f"{d['rerun']['earlier']:,}",
        "rr_later": f"{d['rerun']['later']:,}", "rr_sec1": f"{d['rerun']['seconds_earlier']:.1f}", "rr_sec2": f"{d['rerun']['seconds_later']:.1f}",
        "absent": h["why"]["absent"], "from_prompt": h["why"]["from_prompt"], "spliced": h["why"]["spliced"], "changed": h["why"]["script"] + h["why"]["reworded"],
        "bad_format": h["bad_format"], "timeouts": h["timeouts"], "no_result": h["no_result"], "calls": h["calls"],
        "sec": f"{h['seconds_median']:.1f}", "sec95": f"{h['seconds_p95']:.1f}", "lost": h["labels_lost_after_check"],
        "unchecked_macro": f2(un["macro_f1"]), "asked_again": h["asked_again"],
        "fmt_free": d["basics"]["format"]["bad_without_schema"], "fmt_schema": d["basics"]["format"]["bad_with_schema"],
        "fmt_n": d["basics"]["format"]["asked"], "fmt_unwrapped": d["basics"]["format"]["bad_after_unwrapping"],
        "fa": pct(ours[0], 1), "fa_lo": pct(ours[1], 1), "fa_hi": pct(ours[2], 1), "sig": pct(sig[0]), "sig_hi": pct(sig[2]),
        "fa_day": pct(by_day[0], 1), "fa_day_hi": pct(by_day[2]), "guard": pct(guard[0]), "g20": pct(F.volume(d, 20, 0.1, "volume_guarded")),
        "control_table": control_table(d), "n_events": len({r["event"] for k in ("alerts", "volume") for r in d["real"][k] if r["same_event"]}),
        "n_events_share": len({r["event"] for r in d["real"]["alerts"] if r["same_event"]}),
        "wrong_weeks": len(wrong_weeks), "wrong_share": pct(len(wrong_weeks) / sum(a.get("usable_weeks", 0) for a in al.values()), 1),
        "wrong_ci": "{} 到 {}".format(*(pct(x) for x in stats.wilson(len(wrong_weeks), sum(a.get("usable_weeks", 0) for a in al.values())))),
        "more_diff": f"{ex['model_vs_more_rules']['diff']:.2f}", "model_diff": f"{t['vs_rules']['model']['diff']:.2f}",
        "fa_day_over": sum(a["by_day"]["ours"] > 0.10 for a in al.values() if "by_day" in a),
        "more_macro": f2(ex["more_rules"]["macro_f1"]), "more_vs": verdict(ex["model_vs_more_rules"]), "more_clean": pct(ex["more_rules"]["false_alarm_on_clean"]),
        "more_gap": f"{ex['model_vs_more_rules']['diff']:.2f}（95% 区间 {signed(ex['model_vs_more_rules']['ci'][0])} 到 {signed(ex['model_vs_more_rules']['ci'][1])}）",
        "trained_macro": f2(ex["trained"]["macro_f1"]), "trained_cv": f2(d["trained"]["dev_cv_macro_f1"]), "more_new_micro": f2(exn["more_rules"]["micro_f1"]),
        "big_n": ex["big_labels"]["n"], "big_rules": f2(ex["big_labels"]["rules"]), "big_model": f2(ex["big_labels"]["model"]),
        "big_gap": f"{ex['big_labels']['diff']:.2f}（95% 区间 {signed(ex['big_labels']['ci'][0])} 到 {signed(ex['big_labels']['ci'][1])}）",
        "week_groups": ex["by_week"]["groups"], "week_ci": f"{signed(ex['by_week']['ci'][0])} 到 {signed(ex['by_week']['ci'][1])}",
        "again_n": again["n"], "again_same": again["same_all"], "again_share": pct(again["same_all"] / again["n"]),
        "again_ci": f"{pct(again['same_all_ci'][0])} 到 {pct(again['same_all_ci'][1])}", "again_kappa": f2(again["kappa_pooled"]),
        "again_rules": f2(again["against_again"]["rules"]), "again_model": f2(again["against_again"]["model"]),
        "again_gold_rules": f2(again["against_gold"]["rules"]), "again_gold_model": f2(again["against_gold"]["model"]),
        "fa_table": md(["游戏", "能判断的周", "一份周报误报的机会：本规则", "平均值加两倍标准差", "真实数据里报警的周"],
                       [[F.GAMES[g]["name"], a["usable_weeks"], pct(a["false_alarm_per_report"], 1), pct(a["two_sigma_false_alarm_per_report"]),
                         a["real_weeks_with_alert"]] for g, a in al.items() if "reports_simulated" in a]),
        "alert_table": alert_rows(d), "n_alerts": len(d["real"]["alerts"]), "n_true": sum(r["same_event"] for r in d["real"]["alerts"]),
        "n_alert_weeks": len({(r["game"], r["week"]) for r in d["real"]["alerts"]}),
        "jump_table": jump_rows(d), "n_jumps": sum(len(a["volume"]["alerts"]) for a in al.values()),
        "jump_weeks": sum(a["volume"]["usable_weeks"] for a in al.values()), "n_jumps_true": sum(r["same_event"] for r in d["real"]["volume"]),
        "n_true_all": sum(r["same_event"] for k in ("alerts", "volume") for r in d["real"][k]),
        "volume_table": volume_table(d), "v20": pct(F.volume(d, 20, 0.1)), "v40": pct(F.volume(d, 40, 0.1)), "v80": pct(F.volume(d, 80, 0.1)),
        "usable": sum(a.get("usable_weeks", 0) for a in al.values()),
        "usable_note": (lambda some: f"周报用小模型的标签，{len(some)} 个「游戏加地区」共 {sum(d['pull']['games'][g]['n'] for g in some):,} 条评论都跑过一遍，"
                        f"其中够条数、能按占比判断的一共 {sum(al[g].get('usable_weeks', 0) for g in some)} 周。"
                        + ("" if len(some) == len(al) else "其余的没有跑，只参加总条数的计算：" + "、".join(F.GAMES[g]["name"] for g in al if g not in some) + "。"))(
            [g for g in al if d["pull"]["games"][g]["labeled"]]), "sgz_week": f"{al['sgz_tw']['median_per_week']:.0f}",
        "new_rules": f2(Rn["macro_f1"]), "new_rules_ci": ci2(Rn["macro_ci"]), "new_model": f2(Mn["macro_f1"]), "new_model_ci": ci2(Mn["macro_ci"]),
        "new_rules_micro": f2(Rn["micro_f1"]), "new_model_micro": f2(Mn["micro_f1"]), "new_hybrid": f2(Hn["macro_f1"]),
        "new_drop": f"{R['macro_f1'] - Rn['macro_f1']:.2f}", "new_model_drop": f"{M['macro_f1'] - Mn['macro_f1']:.2f}",
        "new_content": pct(n["gold_counts"]["content"] / n["n"]), "new_content_recall": pct(Mn["labels"]["content"]["recall"]),
        "new_content_precision": pct(Mn["labels"]["content"]["precision"]),
        "new_ones": (lambda x: f"- 掉分主要来自小类：{name_list(x)}在标准答案里各只有 1 条，小模型一条没认出来，这一类就是 0 分。\n" if x else "")(
            [k for k in F.LABELS if n["gold_counts"][k] == 1 and Mn["labels"][k]["f1"] == 0]),
        "new_vs": f"{'高' if n['vs_rules']['model']['diff'] >= 0 else '低'} {abs(n['vs_rules']['model']['diff']):.2f}（95% 区间 {signed(n['vs_rules']['model']['ci'][0])} 到 {signed(n['vs_rules']['model']['ci'][1])}）",
        "new_model_say": (f"宏平均掉了 {M['macro_f1'] - Mn['macro_f1']:.2f}，" + ("超过了事先定的 0.10，**不能说换个游戏直接能用**。"
                          if M["macro_f1"] - Mn["macro_f1"] >= 0.10 else "没有超过事先定的 0.10。")),
        "planted": d["mut"]["planted"], "caught": d["mut"]["caught"],
    }
    b = d["basics"]
    for k, name in (("trad", "繁体"), ("simp", "简体"), ("en", "英文")):
        v[f"tok_{k}"], v[f"tok_{k}_chars"] = b["tokens"][name]["tokens"], b["tokens"][name]["chars"]
    v["temp0"], v["temp1"] = (b["temperature"][x]["different_answers"] for x in ("0", "1"))
    small = dev["health"]["qwen2.5-3b__v2"]
    v["q25_quotes"], v["q25_prompt"] = small["quotes"], small["why"]["from_prompt"]
    v["prompt_story"], v["new_story"] = PROMPT_STORY.format(**v), NEW_STORY.format(**v)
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
                    w["examples"] = [f"{e['date']}，{e['stars']} 星：{e['text']}" for e in F.examples(rows, p)]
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
            "alarm": {"tiles": [{"v": f"{v['fa']} 到 {v['fa_day']}", "k": "本规则：一份周报出现误报的机会（两种打乱办法）"}, {"v": f"{v['guard']} 到 {v['sig']}", "k": "平均值加两倍标准差的误报机会（加不加条数和倍数的要求）"},
                                {"v": f"{v['n_true']} / {v['n_alerts']}", "k": f"真实数据里的报警，AI 助手读原文后认为确有其事（合起来是 {v['n_events_share']} 件事）"}],
                      "volume": {"per_week": sorted({r["per_week"] for r in vol}), "lines": [
                          {"name": f"平时占 {pct(b)}", "v": [round(r["found"], 3) for r in vol if r["usual_share"] == b]} for b in (0.05, 0.1, 0.2)]}},
            "text": paragraphs(v)}

"""故意改坏关键代码，看测试会不会变红。一处都没变红，说明那里的测试是摆设。

    python experiments/mutation_check.py                # 写 results/mutation.json，一百来处，约六七分钟
    python experiments/mutation_check.py --part 0 25    # 只做其中一段，结果接着写进同一个文件，电脑忙的时候分几次做

每次把整个仓库复制到临时文件夹里改，不动原文件。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
G, S = "skill/weekly-game-feedback/gfw/", "skill/weekly-game-feedback/scripts/"
BUGS = [
    # 取评论与隐私
    (G + "fetch.py", '"title": _label(entry, "title"),', '"title": _label(entry, "title"), "who": str(entry.get("author")),', "昵称写进了结果"),
    (G + "fetch.py", 'f"{country}:{app_id}:{review_id}"', 'f"{review_id}"', "编号哈希不分游戏和地区"),
    (G + "fetch.py", "if not 1 <= stars <= 5:", "if False:", "不检查星级范围"),
    (G + "fetch.py", 'if c.get("type") == "text"', 'if c.get("type") == "html"', "XML 里读错正文，会带进昵称"),
    (G + "fetch.py", "left.remove(item)", "pass", "取到的页还重复取"),
    (G + "fetch.py", 'if r["key"] not in seen:', "if True:", "重复评论没去掉"),
    # 核对依据
    (G + "evidence.py", 'return "made_up"\n    if q in source', 'return "exact"\n    if q in source', "空依据算通过"),
    (G + "evidence.py", "if squeeze(q) in squeeze(source):", "if set(squeeze(q)) <= set(squeeze(source)):", "字都出现过就算原话"),
    (G + "text.py", 'unicodedata.category(c)[0] in "LN"', "True", "核对时不去标点"),
    (G + "llm.py", 'if evidence.check(x["quote"], source) != "made_up"})', "})", "编造的依据没被丢掉"),
    (G + "llm.py", 'source = full_text(review)[:MAX_CHARS]', 'source = full_text(review)', "没给模型看的部分也算依据"),
    (G + "llm.py", 'rec["bad_format"] += 1', "pass", "格式错误没计数"),
    (G + "llm.py", 'rec["timeouts" if timed_out else "errors"] += 1', 'rec["errors"] += 1', "超时没单独计数"),
    (G + "llm.py", 'if any(x["label"] not in labels or', "if any(", "不在清单里的标签放过了"),
    (G + "llm.py", 'rec["status"] = "no_result"', 'rec["status"] = "ok"', "没有结果却说正常"),
    (G + "evidence.py", "if len(q) >= 4 and in_prompt >= 0.8 and in_prompt > in_source:", "if False:", "抄提示词的认不出来"),
    # 规则和合并
    (G + "rules.py", 'review.get("stars", 1) <= spec["max_stars"]', 'review.get("stars", 1) < spec["max_stars"]', "星级门槛差一"),
    (G + "rules.py", "(?<![a-z]){x}(?![a-z])", "{x}", "英文不按整词匹配"),
    (G + "rules.py", 't = t.replace(s, " ")', "pass", "排除的说法没起作用"),
    (G + "classify.py", "return set(rule or model)", "return set(model or rule)", "合并时先后反了"),
    (G + "classify.py", "return rule & model", "return rule | model", "两边都有才算，写成了任一边"),
    # 统计
    (G + "stats.py", "for k in range(k_now, min(hits, n_now) + 1)", "for k in range(k_now + 1, min(hits, n_now) + 1)", "精确检验少算一项"),
    (G + "stats.py", '"precision": tp / (tp + fp) if tp + fp else None', '"precision": tp / (tp + fn) if tp + fn else None', "查准率算成查全率"),
    (G + "stats.py", "ok = den > 0", "ok = den > -1", "空的类也参加平均"),
    (G + "stats.py", "pe = float(a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean()))", "pe = 0.5", "kappa 没去掉碰巧一致"),
    (G + "stats.py", "z2 / (4 * n * n)", "z2 / (2 * n * n)", "Wilson 区间公式写错"),
    # 报警和周报
    (G + "alerts.py", 'k_now >= cfg["min_hits"] and', "", "两条也报警"),
    (G + "alerts.py", 'and ratio >= cfg["min_ratio"]', "", "只多一点也报警"),
    (G + "alerts.py", 'n_now < cfg["min_now"] or', "", "评论太少也报警"),
    (G + "alerts.py", "    if not complete:", "    if False:", "前几周没取全也报总数"),
    (G + "alerts.py", 'n_now >= cfg["volume_ratio"] * usual', "True", "总数没变多也报"),
    (G + "weekly.py", 'min(r["date"] for r in rows) < start', "True", "历史不够长也当作够"),
    (G + "weekly.py", "not any(a <= week and b >= start for a, b in gaps)", "True", "中间缺页也当作取全了"),
    (G + "alerts.py", "/ (n - 1))", "/ n)", "标准差少除一"),
    (G + "weekly.py", "range(1, weeks_before + 1)", "range(0, weeks_before + 1)", "把本周算进了之前"),
    (G + "weekly.py", "range(1, weeks_before + 1)", "range(1, weeks_before + 2)", "多看了一周"),
    (G + "weekly.py", "d.weekday()", "d.isoweekday() % 7", "一周从周日开始"),
    (G + "weekly.py", 'for x in set(r["labels"]):', 'for x in r["labels"]:', "同一条重复计数"),
    (G + "weekly.py", "s <= 2 for s in stars", "s < 2 for s in stars", "低分只算一星"),
    (G + "report.py", 'if "{{" in out:', "if False:", "模板漏填也不报错"),
    (G + "fetch.py", "if p in pages or not older:", "if p in pages:", "历史更早的页也算缺口"),
    (G + "fetch.py", 'VARIANTS[(r + start) % len(VARIANTS)]', "VARIANTS[r % len(VARIANTS)]", "下次运行不换网址写法"),
    (G + "fetch.py", "> had:", "> '9999':", "更新时没接上的一段没有记下来"),
    (G + "fetch.py", '"_holes": {g: known_gaps(state, g) for g in names}', '"_holes": {}', "每周更新后忘了以前的缺口"),
    ("skill/weekly-game-feedback/scripts/fetch_reviews.py", 'return "enough" if joined else None', "return None", "接上了还一直往前取"),
    (G + "evidence.py", 'if len(parts) > 1 and all(', 'if len(parts) > 1 and any(', "拼接里有一段是编的也算拼接"),
    # 实验脚本
    ("experiments/make_sample.py", 'r["date"] < cut', 'r["date"] <= cut', "切分当天的评论放错段"),
    ("experiments/compile_gold.py", "if missing:", "if False:", "两遍不同又没有裁定也放过"),
    ("experiments/compile_gold.py", "return {k: decided.get(k, one[k]) for k in one}", "return dict(one)", "裁定没有生效"),
    ("experiments/evaluate.py", "clean = ~G.any(1)", "clean = G.any(1)", "没问题的评论取反了"),
    ("experiments/evaluate.py", "stats.macro_f1(G[i], B[i]) - stats.macro_f1(G[i], A[i])", "stats.macro_f1(G[i], A[i]) - stats.macro_f1(G[i], B[i])", "比较时减反了"),
    ("experiments/evaluate.py", 'return {x: "rules" if f(R, j) >= f(M, j) else "model"', 'return {x: "model" if f(R, j) >= f(M, j) else "rules"', "每类挑了更差的一边"),
    ("experiments/evaluate.py", 'if v["diff"] > GAP and v["ci"][0] > 0', 'if v["diff"] > GAP', "区间包含 0 也推荐更复杂的"),
    ("experiments/choose.py", "if v >= top - slack", "if v >= top", "差一点点也换成更复杂的"),
    ("experiments/run_llm.py", '"check": q["check"], "chars": len(q["quote"])}', '"check": q["check"], "chars": len(q["quote"]), "quote": q["quote"]}', "依据原文写进了仓库"),
    ("experiments/score_author.py", 'if v and k in g', 'if k in g', "作者没标的也算进去"),
    ("experiments/alert_study.py", "lo = max(0, w - cfg[\"weeks_before\"])\n    n0, K0", "lo = max(0, w - cfg[\"weeks_before\"] - 3)\n    n0, K0", "报警研究里多看了三周"),
    ("experiments/alert_study.py", "extra = (target - base[j]) / (1 - base[j])", "extra = 0", "人为加的问题没有加上"),
    (G + "report.py", "math.isinf(ratio)", "False", "之前没出现过的类写成无穷倍"),
    # 复核时补的：头 31 处里，原来的测试漏掉 16 处
    (G + "alerts.py", 'n_before < cfg["min_before"]', "n_before < 0", "前几周太少也判断"),
    (G + "alerts.py", "return share_now > mean + 2 * sd", "return share_now > mean + sd", "两倍标准差写成一倍"),
    (G + "alerts.py", 'n_now >= cfg["volume_min_now"] and', "", "总数不到 10 条也报"),
    (G + "stats.py", "return tuple(float(x) for x in np.percentile(vals, [2.5, 97.5]))", "return tuple(float(x) for x in np.percentile(vals, [5, 95]))", "95% 区间写成 90%"),
    (G + "stats.py", "rng.integers(0, n, n)", "rng.permutation(n)", "重抽样写成不放回"),
    (G + "stats.py", '"recall": tp / (tp + fn) if tp + fn else None', '"recall": tp / (tp + fp) if tp + fp else None', "查全率算成查准率"),
    (G + "stats.py", "tp, fp, fn = (G & P).sum(), (~G & P).sum(), (G & ~P).sum()", "tp, fp, fn = (G & P).sum(), 0, (G & ~P).sum()", "微平均漏算误打"),
    (G + "evidence.py", "MIN_CHARS = 2", "MIN_CHARS = 1", "一个字也算依据"),
    (G + "llm.py", "        if bad:\n", "        if False:\n", "编造的不重问"),
    (G + "llm.py", '{"temperature": 0,', '{"temperature": 1,', "温度写成 1"),
    (G + "llm.py", "items = items2", "pass", "重答的结果没用上"),
    (G + "llm.py", "text = full_text(review)[:MAX_CHARS]", 'text = review["text"][:MAX_CHARS]', "标题没给模型看"),
    (G + "rules.py", 'spec["strong"] + (spec["find"] if low else [])', '(spec["find"] if low else [])', "不管几星都算数的说法没起作用"),
    (G + "report.py", "\"min_ratio\": f\"{cfg['min_ratio']:g}\"", '"min_ratio": "3"', "周报里写的规则和实际不一样"),
    (G + "report.py", 'mark = "（要人看过再用）" if it["label"] in weak else ""', 'mark = ""', "说不准的类没有标出来"),
    (G + "report.py", "if a <= end and b >= first_week", "if a <= end and b >= end", "前几周缺页不提醒"),
    (G + "weekly.py", '"no_problem": sum(not r["labels"] for r in this)', '"no_problem": sum(not r["labels"] for r in rows)', "没提到问题的条数算了所有周"),
    (S + "make_report.py", 'key=lambda it: (not it["alert"], -it["k"])', 'key=lambda it: (-it["k"],)', "例子没有先挑报警的类"),
    (S + "make_report.py", '<= weekly.monday(r["date"]) <= week]', '<= weekly.monday(r["date"]) < week]', "这一周的评论没有算进来"),
    (S + "make_report.py", "a.week or weekly.shift(weekly.monday(dt.date.today().isoformat()), -1)", "a.week or weekly.monday(dt.date.today().isoformat())", "默认用了还没过完的一周"),
    (S + "make_report.py", "if a.no_quotes else report.examples", "if False else report.examples", "说了不要原文还是带出原文"),
    ("experiments/evaluate.py", 'q["turn"] == 1]', 'q["turn"] >= 1]', "编造率把重答也算进去"),
    ("experiments/evaluate.py", '"made_up_rate": made / len(q1) if q1', '"made_up_rate": made / len(rows) if q1', "编造率除以评论数"),
    ("experiments/alert_study.py", "L[rng.permutation(len(idx))], weeks)", "L, weeks)", "打乱没有真的打乱"),
    ("experiments/alert_study.py", "int(K0[j]), n0) for j in", "int(K0[j]) + 1, n0) for j in", "报警研究用的规则和周报不一样"),
    ("experiments/score_author.py", 'a = {k: set(author[k]) - {"none"} for k in keys}', 'a = gold("test")', "拿标准答案当成作者的答案"),
    ("experiments/rerun_check.py", 'for r in rows[start:]', "for r in rows", "重做的抽样混进了前面的评论"),
    ("experiments/make_sample.py", "random.Random(seed).shuffle(rows)", "pass", "没有随机抽"),
    ("experiments/facts.py", 's[x]["n_gold"] < MIN_GOLD or', "", "条数太少的类没有标成要人看"),
    ("experiments/build_docs.py", 'raise KeyError(f"模板里用到的 {m.group(1)} 没有算")', 'return ""', "模板里名字写错也不报错"),
    ("experiments/recheck.py", "raise SystemExit(1 if problems else 0)", "raise SystemExit(0)", "另算一遍对不上也说通过"),
    # 复核时新写的代码
    (G + "stats.py", "for i in rng.integers(0, len(parts), len(parts))", "for i in range(len(parts))", "按组重抽样没有抽"),
    (G + "stats.py", "parts = [np.flatnonzero(groups == g) for g in np.unique(groups)]", "parts = [np.array([i]) for i in range(len(groups))]", "按组重抽样又变回一条一条"),
    (G + "evidence.py", 'if len(squeeze(quote or "")) < MIN_CHARS:', "if False:", "只抄一个字的算成改了字"),
    ("experiments/alert_study.py", '(K[w] >= cfg["min_hits"]) &', "", "公平对照漏了最少条数"),
    ("experiments/alert_study.py", '"two_sigma_guarded": sig & enough', '"two_sigma_guarded": sig', "公平对照没有加条件"),
    ("experiments/alert_study.py", "for d in rng.permutation(len(names))]", "for d in range(len(names))]", "整天打乱没有打乱"),
    ("experiments/alert_study.py", "out[np.argsort(which, kind=\"stable\")] = mixed", "out[:] = rng.permutation(len(days))", "整天打乱变成一条一条打乱"),
    ("experiments/relabel_check.py", 'score(keys, again, m)["macro_f1"], "gap": diff(keys, again, r, m)', 'score(keys, g, m)["macro_f1"], "gap": diff(keys, g, r, m)', "重标的答案没有用上"),
    ("experiments/evaluate.py", "both = {k: v1[k] | v2[k] for k in keys}", "both = {k: v1[k] & v2[k] for k in keys}", "更强的关键词对照写成了两版都要命中"),
    ("experiments/evaluate.py", 'if G[:, j].sum() >= 10]', "if G[:, j].sum() >= 1]", "「不算小类」把小类也算进去了"),
    ("experiments/train_small.py", "p = 1 / (1 + np.exp(", "p = 1 / (1 + np.exp(-", "小分类器方向反了"),
]


def run(folder: Path) -> tuple[bool, str]:
    p = subprocess.run([sys.executable, "-m", "pytest", "-x"], cwd=folder, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1"})
    fails = [x for x in p.stdout.splitlines() if x.startswith("FAILED") or x.startswith("ERROR")]
    return p.returncode == 0, (fails[0][:110] if fails else "")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")      # Windows 上写进文件时默认不是 UTF-8，会半路报错
    lo, hi = (int(x) for x in sys.argv[2:4]) if sys.argv[1:2] == ["--part"] else (0, len(BUGS))
    path_out = ROOT / "results" / "mutation.json"
    before = json.loads(path_out.read_text(encoding="utf-8"))["rows"][:lo] if lo else []
    with tempfile.TemporaryDirectory(prefix="sgf_mut_") as tmp:
        box = Path(tmp) / "repo"
        shutil.copytree(ROOT, box, ignore=shutil.ignore_patterns("local", ".git", "__pycache__", "img"))
        subprocess.run([sys.executable, "experiments/build_docs.py"], cwd=box, check=True, capture_output=True)    # 说明里有「改坏几处」这个数，分段做时会变
        ok, why = run(box)
        if not ok:
            raise SystemExit("没改之前测试就不过：" + why)
        rows = []
        for path, old, new, what in BUGS[lo:hi]:
            f = box / path
            src = f.read_text(encoding="utf-8")
            if src.count(old) < 1:
                raise SystemExit(f"找不到要改的地方：{path} {what}")
            f.write_text(src.replace(old, new, 1), encoding="utf-8", newline="\n")
            passed, first = run(box)
            f.write_text(src, encoding="utf-8", newline="\n")
            rows.append({"file": path.split("/")[-1], "bug": what, "caught": not passed, "by": first})
            print("抓到" if not passed else "漏掉", path.split("/")[-1], what, first, flush=True)
    rows = before + rows
    out = {"planted": len(rows), "caught": sum(r["caught"] for r in rows), "rows": rows}
    (ROOT / "results").mkdir(exist_ok=True)
    path_out.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"改坏 {out['planted']} 处，抓到 {out['caught']} 处")
    raise SystemExit(0 if out["planted"] == out["caught"] else 1)


if __name__ == "__main__":
    main()

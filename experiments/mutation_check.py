"""故意改坏关键代码，看测试会不会变红。一处都没变红，说明那里的测试是摆设。

    python experiments/mutation_check.py        # 写 results/mutation.json

每次把整个仓库复制到临时文件夹里改，不动原文件。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
G = "skill/weekly-game-feedback/gfw/"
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
]


def run(folder: Path) -> tuple[bool, str]:
    p = subprocess.run([sys.executable, "-m", "pytest", "-x"], cwd=folder, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    fails = [x for x in p.stdout.splitlines() if x.startswith("FAILED") or x.startswith("ERROR")]
    return p.returncode == 0, (fails[0][:110] if fails else "")


def main():
    with tempfile.TemporaryDirectory(prefix="sgf_mut_") as tmp:
        box = Path(tmp) / "repo"
        shutil.copytree(ROOT, box, ignore=shutil.ignore_patterns("local", ".git", "__pycache__", "img"))
        ok, why = run(box)
        if not ok:
            raise SystemExit("没改之前测试就不过：" + why)
        rows = []
        for path, old, new, what in BUGS:
            f = box / path
            src = f.read_text(encoding="utf-8")
            if src.count(old) < 1:
                raise SystemExit(f"找不到要改的地方：{path} {what}")
            f.write_text(src.replace(old, new, 1), encoding="utf-8", newline="\n")
            passed, first = run(box)
            f.write_text(src, encoding="utf-8", newline="\n")
            rows.append({"file": path.split("/")[-1], "bug": what, "caught": not passed, "by": first})
            print("抓到" if not passed else "漏掉", path.split("/")[-1], what, first, flush=True)
    out = {"planted": len(rows), "caught": sum(r["caught"] for r in rows), "rows": rows}
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "mutation.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n",
                                                    encoding="utf-8", newline="\n")
    print(f"改坏 {out['planted']} 处，抓到 {out['caught']} 处")
    raise SystemExit(0 if out["planted"] == out["caught"] else 1)


if __name__ == "__main__":
    main()

"""一条命令：给评论打标签，汇总，写出一个游戏一周的报告。

    python scripts/make_report.py --data <数据目录> --game sgz_tw [--week 2026-12-21] [--out <报告目录>]

--week 写那一周的周一；不写就用最近一个完整的周。评论要先用 fetch_reviews.py 取好。
默认做法在 config/settings.yaml。报告里的代表性评论是原文，只给内部看；要对外发，加 --no-quotes。
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from gfw import classify, fetch, llm, report, rules, store, weekly  # noqa: E402

METHOD_NAME = {"rules": "关键词规则分类", "model": "本机小模型分类，每个标签都核对过原文依据", "hybrid": "关键词规则加本机小模型分类"}


def pick_examples(reviews: list[dict], tags: dict, summary: dict, per_label: int = 2, top: int = 3) -> list[dict]:
    """报警的类优先，再按条数取前几类；每类挑最短的几条完整评论，读起来快。"""
    order = sorted(summary["items"], key=lambda it: (not it["alert"], -it["k"]))
    used, out = set(), []
    for it in [x for x in order if x["k"]][:top]:
        cand = [r for r in reviews if it["label"] in tags[r["key"]] and r["key"] not in used and len(r["text"]) >= 15]
        for r in sorted(cand, key=lambda r: (len(r["text"]), r["key"]))[:per_label]:
            used.add(r["key"])
            out.append({"date": r["date"], "stars": r["stars"], "labels": tags[r["key"]],
                        "text": " ".join(f"{r['title']}。{r['text']}".split())[:200]})
    return out


def load_gaps(data: Path, game: str) -> list[tuple[str, str]]:
    """没有取到评论的日期范围。没有抓取记录就当作取全了。"""
    path = data / "pages_done.json"
    if not path.exists():
        return []
    state = json.loads(path.read_text(encoding="utf-8"))
    pages = {int(k): tuple(v) for k, v in state.get("_dates", {}).get(game, {}).items()}
    return fetch.gaps(pages, state.get("_last", {}).get(game, fetch.MAX_PAGES))


def missing_note(gaps, first_week: str, end: str) -> list[str]:
    """这一周和用来比较的前几周里，如果有没取到的页，在报告里说清楚。"""
    hit = [(a, b) for a, b in gaps if a <= end and b >= first_week]
    text = "、".join(f"{a} 到 {'现在' if b.startswith('9999') else b}" for a, b in hit)
    return [f"评论没有取全：{text} 之间缺了一部分，这几周的条数偏少，占比也可能不准。先补齐再下结论。"] if hit else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--week", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--config", default=str(HERE / "config"))
    ap.add_argument("--no-quotes", action="store_true")
    a = ap.parse_args()
    conf, data = Path(a.config), Path(a.data)
    cfg = yaml.safe_load((conf / "settings.yaml").read_text(encoding="utf-8"))
    labels, games = llm.load_labels(conf), store.load_games(conf)
    rows = store.read_jsonl(data / "raw" / f"{a.game}.jsonl")
    if not rows:
        raise SystemExit(f"{data / 'raw'} 里没有 {a.game} 的评论，先运行 fetch_reviews.py")
    week = a.week or weekly.shift(weekly.monday(dt.date.today().isoformat()), -1)
    if weekly.monday(week) != week:
        raise SystemExit(f"--week 要写周一的日期，{week} 所在那一周的周一是 {weekly.monday(week)}")
    need = [r for r in rows if weekly.shift(week, -cfg["alert"]["weeks_before"]) <= weekly.monday(r["date"]) <= week]
    cache = data / "labels" / f"{a.game}__{cfg['model'].replace(':', '-')}__{cfg['prompt']}.jsonl"
    tags = classify.run(need, cfg, rules.KeywordRules(conf / cfg["keywords"]), labels,
                        llm.load_prompt(HERE / "prompts" / f"{cfg['prompt']}.md"),
                        done={r["key"]: r for r in store.read_jsonl(cache)}, on_record=lambda r: store.append_jsonl(cache, r))
    gaps = load_gaps(data, a.game)
    older = [{**r, "labels": []} for r in rows if r["date"] < week and r["key"] not in tags]     # 只用来判断历史够不够长
    s = weekly.summarise([{**r, "labels": tags[r["key"]]} for r in need] + older, week, list(labels), cfg["alert"], gaps)
    note_gap = missing_note(gaps, weekly.shift(week, -cfg["alert"]["weeks_before"]), s["end"])
    this = [r for r in need if weekly.monday(r["date"]) == week]
    names = {k: v["name"] for k, v in labels.items()}
    note = "下面是评论原文，只供内部查看。" if not a.no_quotes else ""
    ex = "这份报告不附评论原文。" if a.no_quotes else report.examples(pick_examples(this, tags, s), names, note)
    text = report.render((HERE / "templates" / "weekly_report.md").read_text(encoding="utf-8"), s,
                         game=games[a.game]["name"], labels=labels, cfg=cfg["alert"], method=METHOD_NAME[cfg["method"]],
                         weak=cfg.get("weak_labels", []), examples_md=ex, caveats=note_gap + cfg["caveats"])
    out = Path(a.out or data / "reports")
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{a.game}_{week}.md"
    path.write_text(text, encoding="utf-8", newline="\n")
    print(path)


if __name__ == "__main__":
    main()

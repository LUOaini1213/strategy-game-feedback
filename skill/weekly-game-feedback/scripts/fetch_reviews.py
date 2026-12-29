"""取评论，存到本机的数据目录。可以反复运行：已经有的不会重复计数，没取到的页下次接着取。

    python scripts/fetch_reviews.py --data <数据目录> [--games sgz_tw,rok_us] [--minutes 2.5] [--fresh]

评论原文只写进 <数据目录>/raw/（不要提交到代码仓库）。每次抓取的情况写进 <数据目录>/pull_log.jsonl。
订阅源时好时坏，很多时候返回空页，原因不清楚。默认每次只跑两分半钟，没取全就歇一会儿再运行，下次会换一种网址写法。
每周更新用 --fresh：从第 1 页往后取，碰到已经有的评论就停。没有接上的那段日期会记下来，报告里会提醒。
"""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from gfw import fetch, store  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--config", default=str(HERE / "config"))
    ap.add_argument("--games", default="")
    ap.add_argument("--pages", type=int, default=fetch.MAX_PAGES)
    ap.add_argument("--rounds", type=int, default=50)
    ap.add_argument("--minutes", type=float, default=2.5)
    ap.add_argument("--fresh", action="store_true")
    a = ap.parse_args()
    games, data = store.load_games(a.config), Path(a.data)
    names = a.games.split(",") if a.games else list(games)
    state_file = data / "pages_done.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    if a.fresh:
        had = {g: max((r["date"] for r in store.read_jsonl(data / "raw" / f"{g}.jsonl")), default="") for g in names}
        state = fetch.fresh_state(state, {g: d for g, d in had.items() if d})
    last = state.get("_last", {})
    todo = [(g, p) for p in range(1, a.pages + 1) for g in names
            if p not in state.get(g, []) and p <= last.get(g, a.pages)]

    def on_page(game, page, rows):
        path = data / "raw" / f"{game}.jsonl"
        store.write_jsonl(path, fetch.dedupe(store.read_jsonl(path) + rows))
        state.setdefault(game, []).append(page)
        days = sorted(r["date"] for r in rows)
        state.setdefault("_dates", {}).setdefault(game, {})[str(page)] = [days[0], days[-1]]
        joined = days[0] <= state.get("_had_until", {}).get(game, "")       # 接上了以前的评论，更早的页不用再取
        if joined:
            state.setdefault("_last", {})[game] = page
        state_file.write_text(json.dumps(state), encoding="utf-8")
        return "enough" if joined else None

    data.mkdir(parents=True, exist_ok=True)
    started = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    runs = len(store.read_jsonl(data / "pull_log.jsonl"))
    res = fetch.sweep(todo, games, rounds=a.rounds, on_page=on_page, deadline=time.time() + a.minutes * 60, start=runs)
    state["_last"] = {**res["last"], **state.get("_last", {})}
    state_file.write_text(json.dumps(state), encoding="utf-8")
    ok = sum(1 for x in res["log"] if x["n"])
    store.append_jsonl(data / "pull_log.jsonl", {"started": started, "requests": len(res["log"]), "pages_with_data": ok,
                                                 "errors": sum(1 for x in res["log"] if x["error"]),
                                                 "by_address": {v: [sum(x["variant"] == v and x["n"] > 0 for x in res["log"]),
                                                                    sum(x["variant"] == v for x in res["log"])]
                                                                for v in fetch.VARIANTS},
                                                 "got": [[x["game"], x["page"], x["n"]] for x in res["log"] if x["n"]],
                                                 "left": len(res["left"])})
    for g in names:
        rows = store.read_jsonl(data / "raw" / f"{g}.jsonl")
        d = sorted(r["date"] for r in rows)
        print(f"{g}: {len(rows)} 条，{d[0] if d else '-'} 到 {d[-1] if d else '-'}，"
              f"没取到的页 {sorted(p for x, p in res['left'] if x == g) or '无'}", flush=True)


if __name__ == "__main__":
    main()

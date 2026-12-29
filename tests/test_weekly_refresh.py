"""把取评论的脚本当真的跑：第一次取全，一周后更新，看它会不会接上、接不上时会不会记下来。不联网。"""
import json
import sys

import pytest
from conftest import SKILL
from gfw import fetch, store

sys.path.insert(0, str(SKILL / "scripts"))
import fetch_reviews  # noqa: E402


def page(*days):
    return {"feed": {"entry": [{"id": {"label": d + str(i)}, "im:rating": {"label": "1"}, "im:version": {"label": "1"},
                                "updated": {"label": d}, "title": {"label": ""}, "content": {"label": "x"}}
                               for i, d in enumerate(days)],
                     "link": [{"attributes": {"rel": "last", "href": "https://x/page=3/id=1"}}]}}


@pytest.fixture
def run(tmp_path, monkeypatch):
    conf = tmp_path / "conf"
    conf.mkdir()
    (conf / "games.yaml").write_text('games:\n  g: {name: 測試, app_id: "1", country: tw}\n', encoding="utf-8")
    seen = []

    def go(pages: dict, *extra):
        seen.clear()

        def get(url):
            p = int(url.split("page=")[1].split("/")[0])
            seen.append(p)
            return pages.get(p, {"feed": {}})
        real = fetch.sweep
        monkeypatch.setattr(fetch_reviews.fetch, "sweep", lambda todo, games, **k: real(todo, games, **{**k, "get": get, "sleep": lambda s: None}))
        monkeypatch.setattr(sys, "argv", ["x", "--data", str(tmp_path / "d"), "--config", str(conf), "--rounds", "2", *extra])
        fetch_reviews.main()
        monkeypatch.setattr(fetch_reviews.fetch, "sweep", real)
        state = json.loads((tmp_path / "d" / "pages_done.json").read_text(encoding="utf-8"))
        rows = store.read_jsonl(tmp_path / "d" / "raw" / "g.jsonl")
        return fetch.known_gaps(state, "g"), sorted(r["date"] for r in rows), list(seen)
    return go


FIRST = {1: page("2026-12-01", "2026-12-06"), 2: page("2026-11-10", "2026-11-30"), 3: page("2026-10-01", "2026-11-09")}


def test_first_run_then_a_refresh_that_joins_up_stops_early(run):
    gaps, dates, _ = run(FIRST)
    assert gaps == [] and len(dates) == 6
    gaps, dates, seen = run({1: page("2026-12-05", "2026-12-13"), 2: page("2026-12-01"), 3: page("2026-11-01")}, "--fresh")
    assert gaps == [] and seen == [1] and dates[-1] == "2026-12-13" and len(dates) == 8


def test_refresh_that_does_not_reach_the_old_reviews_is_recorded_until_it_does(run):
    run(FIRST)
    gaps, _, _ = run({1: page("2026-12-20", "2026-12-27")}, "--fresh")
    assert gaps == [("2026-12-06", "2026-12-20")]
    gaps, _, _ = run({2: page("2026-12-04", "2026-12-19")})             # 过一会儿不带 --fresh 再跑，补上了
    assert gaps == []


def test_old_holes_are_not_forgotten_by_a_refresh(run):
    gaps, _, _ = run({1: FIRST[1], 3: FIRST[3]})
    assert gaps == [("2026-11-09", "2026-12-01")]
    gaps, _, _ = run({1: page("2026-12-06", "2026-12-13")}, "--fresh")
    assert gaps == [("2026-11-09", "2026-12-01")]

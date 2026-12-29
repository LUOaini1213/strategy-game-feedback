import pytest
from gfw import fetch


def entry(i, stars="5", name="小明"):
    return {"id": {"label": str(i)}, "im:rating": {"label": stars}, "im:version": {"label": "1.2"},
            "updated": {"label": "2026-12-01T08:00:00-07:00"}, "title": {"label": "標題"},
            "content": {"label": "內容"}, "author": {"name": {"label": name}, "uri": {"label": "https://x/id9"}}}


GAMES = {"a": {"country": "tw", "app_id": "1"}, "b": {"country": "us", "app_id": "2"}}


def test_name_link_and_raw_id_are_dropped():
    r = fetch.parse_page({"feed": {"entry": [entry(12345678901)]}}, "a", "tw", "1")[0]
    assert set(r) == set(fetch.KEPT)
    assert "小明" not in str(r) and "https://" not in str(r) and "12345678901" not in str(r)
    assert r["stars"] == 5 and r["date"] == "2026-12-01"


def test_key_depends_on_country_app_and_id():
    keys = {fetch.review_key("tw", "1", "9"), fetch.review_key("hk", "1", "9"), fetch.review_key("tw", "2", "9")}
    assert len(keys) == 3 and all(len(k) == 16 for k in keys)


def test_single_entry_page_and_app_entry_without_stars():
    assert len(fetch.parse_page({"feed": {"entry": entry(1)}}, "a", "tw", "1")) == 1
    app = {"id": {"label": "0"}, "title": {"label": "遊戲本身"}}
    assert len(fetch.parse_page({"feed": {"entry": [app, entry(1)]}}, "a", "tw", "1")) == 1
    assert fetch.parse_page({"feed": {}}, "a", "tw", "1") == []


XML = """<?xml version="1.0"?><feed xmlns:im="http://itunes.apple.com/rss" xmlns="http://www.w3.org/2005/Atom">
<entry><id>遊戲本身</id><title>x</title></entry>
<entry><updated>2026-12-01T08:00:00-07:00</updated><id>77</id><title>標題</title><content type="text">內容</content>
<im:rating>2</im:rating><im:version>1.2</im:version><author><name>小明</name><uri>https://x/id9</uri></author>
<content type="html">&lt;b&gt;小明&lt;/b&gt;</content></entry></feed>"""


def test_xml_and_json_give_the_same_row():
    a = fetch.parse_page(fetch.parse_xml(XML), "a", "tw", "1")
    assert a == fetch.parse_page({"feed": {"entry": [entry(77, "2")]}}, "a", "tw", "1")


def test_dedupe_keeps_first():
    rows = [{"key": "x", "v": 1}, {"key": "y", "v": 2}, {"key": "x", "v": 3}]
    assert fetch.dedupe(rows) == [{"key": "x", "v": 1}, {"key": "y", "v": 2}]


def test_sweep_retries_empty_pages_with_another_address_and_stops_when_done():
    seen, got = [], []

    def get(url):
        seen.append(url)
        if "/tw/" in url and url.endswith("mostrecent/xml"):     # 第一种写法对这个游戏总是空页
            return {"feed": {}}
        return {"feed": {"entry": [entry(len(seen))]}}

    res = fetch.sweep([("a", 1), ("b", 1)], GAMES, rounds=5, get=get, sleep=lambda s: None,
                      on_page=lambda g, p, rows: got.append((g, p, len(rows))))
    assert res["left"] == [] and got == [("b", 1, 1), ("a", 1, 1)]
    assert len(seen) == 3                            # 取到的页不再重复取


def test_pages_beyond_the_last_one_are_not_asked_for():
    seen = []

    def get(url):
        seen.append(url)
        return {"feed": {"entry": [entry(len(seen))], "link": [{"attributes": {"rel": "last", "href": "https://x/page=2/id=1"}}]}}

    res = fetch.sweep([("a", p) for p in range(1, 6)], GAMES, get=get, sleep=lambda s: None)
    assert len(seen) == 2 and res["left"] == [] and res["last"] == {"a": 2}
    assert fetch.last_page({"feed": {}}) is None
    xml = XML.replace("<entry><id>遊", '<link rel="last" href="https://x/page=7/id=1"/><entry><id>遊')
    assert fetch.last_page(fetch.parse_xml(xml)) == 7


def test_sweep_logs_errors_and_reports_what_is_left():
    def get(url):
        raise OSError("断网")

    res = fetch.sweep([("a", 1)], GAMES, rounds=2, get=get, sleep=lambda s: None)
    assert res["left"] == [("a", 1)] and len(res["log"]) == 2 and "断网" in res["log"][0]["error"]


def test_next_run_starts_with_another_address_form():
    seen = []
    fetch.sweep([("a", 1)], GAMES, rounds=1, get=lambda u: seen.append(u) or {}, sleep=lambda s: None, start=1)
    assert seen[0].endswith(fetch.VARIANTS[1])


def test_sweep_stops_at_deadline():
    res = fetch.sweep([("a", 1)], GAMES, get=lambda u: 1 / 0, sleep=lambda s: None, clock=lambda: 10, deadline=5)
    assert res == {"left": [("a", 1)], "log": [], "last": {}}


@pytest.mark.parametrize("bad", ["0", "6"])
def test_impossible_stars_are_refused(bad):
    with pytest.raises(ValueError):
        fetch.parse_page({"feed": {"entry": [entry(1, bad)]}}, "a", "tw", "1")


def test_review_without_id_is_refused():
    with pytest.raises(ValueError):
        fetch.minimise({"im:rating": {"label": "3"}}, "a", "tw", "1")


def test_missing_pages_are_turned_into_date_ranges():
    pages = {2: ("2026-12-10", "2026-12-20"), 4: ("2026-11-01", "2026-11-20"), 5: ("2026-10-01", "2026-11-01")}
    assert fetch.gaps(pages, 7) == [("2026-12-20", "9999-12-31"), ("2026-11-20", "2026-12-10")]     # 第 6、7 页更早，不算
    assert fetch.gaps({1: ("2026-12-01", "2026-12-02")}, 3) == [] and fetch.gaps({}, 3) == []

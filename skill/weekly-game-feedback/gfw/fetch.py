"""从苹果应用商店公开的评论订阅源取评论。只有这个文件会联网取评论。

订阅源里带有昵称和个人页网址，这里一读到就丢掉，不写进任何文件。
苹果的评论编号换成 SHA-256 的前 16 位，用来去重和对照，不保留原编号。
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET  # noqa: S405 内容来自苹果官方订阅源

# 同一份「最新在前」的评论有几种网址写法，各自单独缓存。一种返回空页时，换一种常常就有。
VARIANTS = ("sortby=mostrecent/xml", "sortby=mostrecent/json", "xml", "json")
ATOM, IM = "{http://www.w3.org/2005/Atom}", "{http://itunes.apple.com/rss}"
URL = "https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={app_id}/{variant}"
LOOKUP = "https://itunes.apple.com/lookup?id={app_id}&country={country}"
MAX_PAGES = 10          # 订阅源最多给 10 页，每页 50 条
USER_AGENT = "weekly-game-feedback/1.0 (personal study; slow and polite)"
KEPT = ("key", "game", "date", "stars", "version", "title", "text")


def review_key(country: str, app_id: str, review_id: str) -> str:
    return hashlib.sha256(f"{country}:{app_id}:{review_id}".encode()).hexdigest()[:16]


def _label(entry: dict, name: str) -> str:
    v = entry.get(name)
    return (v.get("label") or "") if isinstance(v, dict) else ""


def minimise(entry: dict, game: str, country: str, app_id: str) -> dict:
    """只留下分析要用的字段。昵称、个人页网址、原始编号都不留。"""
    rid = _label(entry, "id")
    if not rid:
        raise ValueError("评论没有编号")
    stars = int(_label(entry, "im:rating"))
    if not 1 <= stars <= 5:
        raise ValueError(f"星级不在 1 到 5 之间：{stars}")
    return {"key": review_key(country, app_id, rid), "game": game, "date": _label(entry, "updated")[:10],
            "stars": stars, "version": _label(entry, "im:version"),
            "title": _label(entry, "title"), "text": _label(entry, "content")}


def parse_page(payload: dict, game: str, country: str, app_id: str) -> list[dict]:
    entries = payload.get("feed", {}).get("entry", [])
    if isinstance(entries, dict):       # 一页只有一条时，苹果不放进列表
        entries = [entries]
    return [minimise(e, game, country, app_id) for e in entries if "im:rating" in e]


def parse_xml(text: str) -> dict:
    """XML 写法转成和 JSON 写法一样的结构，后面共用一套处理。昵称在这一步就不读。"""
    entries = []
    for e in ET.fromstring(text).findall(f"{ATOM}entry"):       # noqa: S314
        rating = e.find(f"{IM}rating")
        if rating is None:
            continue
        body = next((c.text for c in e.findall(f"{ATOM}content") if c.get("type") == "text"), "")
        entries.append({"id": {"label": e.findtext(f"{ATOM}id")}, "im:rating": {"label": rating.text},
                        "im:version": {"label": e.findtext(f"{IM}version")},
                        "updated": {"label": e.findtext(f"{ATOM}updated")},
                        "title": {"label": e.findtext(f"{ATOM}title")}, "content": {"label": body}})
    links = [{"attributes": dict(x.attrib)} for x in ET.fromstring(text).findall(f"{ATOM}link")]    # noqa: S314
    return {"feed": {"entry": entries, "link": links}}


def last_page(payload: dict) -> int | None:
    """订阅源自己说一共有几页。没说就返回 None。"""
    for x in payload.get("feed", {}).get("link", []):
        a = x.get("attributes", {})
        m = re.search(r"page=(\d+)", a.get("href", "")) if a.get("rel") == "last" else None
        if m:
            return int(m.group(1))
    return None


def http_page(url: str, timeout: float = 25.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:     # noqa: S310 固定的 https 网址
        text = r.read().decode("utf-8")
    return parse_xml(text) if url.endswith("xml") else json.loads(text)


def dedupe(reviews: list[dict]) -> list[dict]:
    """同一条评论会出现在相邻两页或两次抓取里，留先见到的那条。"""
    seen, out = set(), []
    for r in reviews:
        if r["key"] not in seen:
            seen.add(r["key"])
            out.append(r)
    return out


def gaps(pages: dict[int, tuple[str, str]], last: int) -> list[tuple[str, str]]:
    """没取到的页大概落在哪些日期。pages 是 {页码: (最早日期, 最晚日期)}，页码越小越新。

    夹在两页之间的，日期就在两页之间；比取到的第一页还新的，到 9999-12-31 为止；比最后一页还旧的不算，
    因为那只是历史短一点，不会让已有的周变得不完整。
    """
    out = []
    for p in range(1, last + 1):
        older = [q for q in pages if q > p]
        if p in pages or not older:
            continue
        newer = [q for q in pages if q < p]
        span = (pages[min(older)][1], pages[max(newer)][0] if newer else "9999-12-31")
        if span not in out:
            out.append(span)
    return out


def known_gaps(state: dict, game: str) -> list[tuple[str, str]]:
    """一个游戏所有已知没取到的日期。state 就是 pages_done.json。

    包括：以前留下的缺口；这次抓取里夹在中间没取到的页；这次取到的和以前已有的评论之间没有接上的一段。
    """
    pages = {int(k): tuple(v) for k, v in state.get("_dates", {}).get(game, {}).items()}
    out = [tuple(x) for x in state.get("_holes", {}).get(game, [])]
    out += gaps(pages, state.get("_last", {}).get(game, MAX_PAGES))
    had = state.get("_had_until", {}).get(game)
    if had and pages and min(d[0] for d in pages.values()) > had:
        out.append((had, min(d[0] for d in pages.values())))
    return out


def fresh_state(state: dict, newest: dict[str, str]) -> dict:
    """每周更新从第 1 页重新取。以前的缺口要记住，还要记住以前取到了哪一天，用来判断有没有接上。"""
    names = set(state.get("_dates", {})) | set(state.get("_holes", {}))
    return {"_holes": {g: known_gaps(state, g) for g in names}, "_had_until": newest}


def sweep(todo: list[tuple[str, int]], games: dict, *, rounds: int = 5, pause: float = 4.0,
          get=http_page, sleep=time.sleep, on_page=None, clock=time.time, deadline: float | None = None,
          start: int = 0) -> dict:
    """按「游戏、页码」清单一圈一圈地取。

    这个订阅源时好时坏：同一个网址这一分钟返回空页，下一分钟又有内容。盯着一页反复试没有用，
    所以每一圈把还没取到的页各试一次，每圈换一种网址写法。取到一页就从清单里划掉。
    空页会被缓存一阵子，所以下次运行要换一种写法开始，用 start 指定。
    返回还没取到的页、请求记录、每个游戏一共几页。超过 deadline（时间戳）就提前结束，下次运行接着来。
    """
    left, log, lasts = list(todo), [], {}
    for r in range(rounds):
        variant = VARIANTS[(r + start) % len(VARIANTS)]
        for item in list(left):
            if item not in left:
                continue
            if deadline is not None and clock() > deadline:
                return {"left": left, "log": log, "last": lasts}
            game, page = item
            spec = games[game]
            url = URL.format(country=spec["country"], page=page, app_id=spec["app_id"], variant=variant)
            rows, err = [], None
            try:
                payload = get(url)
                rows = parse_page(payload, game, spec["country"], str(spec["app_id"]))
                last = last_page(payload)
                if rows and last:       # 超过最后一页的都不存在，不用再试
                    lasts[game] = last
                    left = [(g, p) for g, p in left if g != game or p <= last]
            except Exception as e:      # noqa: BLE001 网络或格式错误记下来，下一圈再试
                err = repr(e)[:120]
            log.append({"game": game, "page": page, "round": r + 1, "variant": variant, "n": len(rows), "error": err})
            if rows and item in left:
                left.remove(item)
                if on_page and on_page(game, page, rows) == "enough":       # 接上了以前的评论，更早的页不用取
                    left = [(g, p) for g, p in left if g != game or p < page]
            sleep(pause)
        if not left:
            break
    return {"left": left, "log": log, "last": lasts}

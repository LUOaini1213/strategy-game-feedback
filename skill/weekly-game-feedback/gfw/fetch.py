"""从苹果应用商店公开的评论订阅源取评论。只有这个文件会联网取评论。

订阅源里带有昵称和个人页网址，这里一读到就丢掉，不写进任何文件。
苹果的评论编号换成 SHA-256 的前 16 位，用来去重和对照，不保留原编号。
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request

# 同一份「最新在前」的评论有几种网址写法，各自单独缓存。一种返回空页时，换一种常常就有。
VARIANTS = ("sortby=mostrecent/json", "json", "sortBy=mostRecent/json")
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


def http_json(url: str, timeout: float = 25.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:     # noqa: S310 固定的 https 网址
        return json.loads(r.read().decode("utf-8"))


def dedupe(reviews: list[dict]) -> list[dict]:
    """同一条评论会出现在相邻两页或两次抓取里，留先见到的那条。"""
    seen, out = set(), []
    for r in reviews:
        if r["key"] not in seen:
            seen.add(r["key"])
            out.append(r)
    return out


def sweep(todo: list[tuple[str, int]], games: dict, *, rounds: int = 5, pause: float = 2.0,
          get=http_json, sleep=time.sleep, on_page=None, clock=time.time, deadline: float | None = None) -> dict:
    """按「游戏、页码」清单一圈一圈地取。

    这个订阅源时好时坏：同一个网址这一分钟返回空页，下一分钟又有内容。盯着一页反复试没有用，
    所以每一圈把还没取到的页各试一次，每圈换一种网址写法。取到一页就从清单里划掉。
    返回还没取到的页和请求记录。超过 deadline（时间戳）就提前结束，下次运行接着来。
    """
    left, log = list(todo), []
    for r in range(rounds):
        variant = VARIANTS[r % len(VARIANTS)]
        for item in list(left):
            if deadline is not None and clock() > deadline:
                return {"left": left, "log": log}
            game, page = item
            spec = games[game]
            url = URL.format(country=spec["country"], page=page, app_id=spec["app_id"], variant=variant)
            rows, err = [], None
            try:
                rows = parse_page(get(url), game, spec["country"], str(spec["app_id"]))
            except Exception as e:      # noqa: BLE001 网络或格式错误记下来，下一圈再试
                err = repr(e)[:120]
            log.append({"game": game, "page": page, "round": r + 1, "variant": variant, "n": len(rows), "error": err})
            if rows:
                left.remove(item)
                if on_page:
                    on_page(game, page, rows)
            sleep(pause)
        if not left:
            break
    return {"left": left, "log": log}

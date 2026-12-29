"""调用本机小模型（Ollama）给一条评论打标签，并核对它给的依据。

一条评论的流程：
  1. 把标签定义和评论拼成提示词，要求按固定的 JSON 结构回答；
  2. 解析。格式不对，记一次格式错误，原样重问一次；
  3. 逐条核对依据是不是评论里的原话。不是，就告诉模型哪几句找不到，重问一次；
  4. 仍然找不到的，丢掉那个标签。最后留下的依据一定能在原文里找到。
超时、报错、重问的次数都写进结果，方便以后统计。
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

from . import evidence
from .text import full_text

URL = "http://127.0.0.1:11434/api/chat"
MAX_CHARS = 1200        # 更长的评论只给模型看前面这么多字，结果里会记下来
TIMEOUT = 60.0


def load_labels(config_dir) -> dict:
    return yaml.safe_load((Path(config_dir) / "labels.yaml").read_text(encoding="utf-8"))["labels"]


def load_prompt(path) -> dict:
    """提示词文件：前面一段 YAML（版本说明、要不要给星级、依据放前放后），后面是正文。"""
    raw = Path(path).read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n(.*)", raw, re.S)
    if not m:
        raise ValueError(f"{path} 缺少开头的说明段")
    head = yaml.safe_load(m.group(1))
    return {"name": Path(path).stem, "body": m.group(2).strip(), "quote_first": bool(head.get("quote_first")),
            "stars": bool(head.get("stars")), "why": head.get("why", ""), "change": head.get("change", "")}


def label_lines(labels: dict, detail: bool) -> str:
    if not detail:
        return "\n".join(f"- {k}：{v['name']}" for k, v in labels.items())
    return "\n".join(f"- {k}（{v['name']}）：{v['def']}\n  注意：{v['edge']}" for k, v in labels.items())


def build_messages(prompt: dict, labels: dict, review: dict) -> list[dict]:
    system = (prompt["body"].replace("{labels_short}", label_lines(labels, False))
              .replace("{labels_full}", label_lines(labels, True)))
    text = full_text(review)[:MAX_CHARS]
    stars = f"星级：{review['stars']} 星（满分 5 星）\n" if prompt["stars"] else ""
    return [{"role": "system", "content": system}, {"role": "user", "content": f"{stars}评论：\n{text}"}]


def schema(labels: dict, quote_first: bool) -> dict:
    lab, quote = {"type": "string", "enum": list(labels)}, {"type": "string"}
    props = {"quote": quote, "label": lab} if quote_first else {"label": lab, "quote": quote}
    return {"type": "object", "required": ["problems"], "properties": {"problems": {
        "type": "array", "maxItems": 6,
        "items": {"type": "object", "properties": props, "required": list(props)}}}}


def ollama(model: str, messages: list[dict], fmt=None, timeout: float = TIMEOUT, num_predict: int = 400) -> dict:
    body = {"model": model, "messages": messages, "stream": False, "think": False, "keep_alive": "3m",
            "options": {"temperature": 0, "seed": 1, "num_ctx": 4096, "num_predict": num_predict}}
    if fmt is not None:
        body["format"] = fmt
    if not model.startswith("qwen3"):
        body.pop("think")           # 别的模型不认这个开关
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:     # noqa: S310 本机地址
        d = json.loads(r.read())
    return {"content": d["message"]["content"], "done": d.get("done_reason"),
            "in": d.get("prompt_eval_count"), "out": d.get("eval_count")}


def parse(content: str, labels: dict) -> list[dict] | None:
    """格式对就返回 [{label, quote}]，不对返回 None。标签不在清单里也算格式不对。"""
    try:
        items = json.loads(content)["problems"]
        out = [{"label": x["label"], "quote": x["quote"]} for x in items]
    except (ValueError, KeyError, TypeError):
        return None
    if any(x["label"] not in labels or not isinstance(x["quote"], str) for x in out):
        return None
    return out


def classify(review: dict, model: str, prompt: dict, labels: dict, *, ask=ollama, clock=time.time) -> dict:
    """给一条评论打标签。返回的 first 是没核对之前的标签，final 是核对之后留下的。"""
    source = full_text(review)[:MAX_CHARS]
    messages, fmt = build_messages(prompt, labels, review), schema(labels, prompt["quote_first"])
    t0 = clock()
    rec = {"key": review["key"], "model": model, "prompt": prompt["name"], "cut": len(full_text(review)) > MAX_CHARS,
           "calls": 0, "timeouts": 0, "errors": 0, "bad_format": 0, "first": None, "final": [], "quotes": [],
           "requoted": False, "tokens_in": 0, "tokens_out": 0}

    def call(msgs):
        """问一次。超时或出错重试一次，再不行返回 None。"""
        for _ in range(2):
            rec["calls"] += 1
            try:
                r = ask(model, msgs, fmt)
                rec["tokens_in"] += r.get("in") or 0
                rec["tokens_out"] += r.get("out") or 0
                return r["content"]
            except (TimeoutError, urllib.error.URLError) as e:
                timed_out = isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError)
                rec["timeouts" if timed_out else "errors"] += 1
        return None

    def ask_and_parse(msgs):
        for _ in range(2):
            content = call(msgs)
            if content is None:
                return None, None
            items = parse(content, labels)
            if items is not None:
                return items, content
            rec["bad_format"] += 1
        return None, None

    items, content = ask_and_parse(messages)
    if items is None:
        rec["status"] = "no_result"         # 没有结果就当没打标签，不许从统计里去掉
    else:
        rec["status"] = "ok"
        rec["first"] = sorted({x["label"] for x in items})
        for x in items:
            rec["quotes"].append({"turn": 1, "label": x["label"], "check": evidence.check(x["quote"], source),
                                  "quote": x["quote"]})
        bad = [x for x in items if evidence.check(x["quote"], source) == "made_up"]
        if bad:
            rec["requoted"] = True
            lines = "\n".join(f"- {x['quote']}" for x in bad)
            again = messages + [{"role": "assistant", "content": content}, {"role": "user", "content":
                    f"下面这些依据在评论原文里找不到：\n{lines}\n请重新回答。quote 必须从评论里一字不改地复制，"
                    "不要翻译、不要改写、不要用省略号。找不到原话的标签就去掉。"}]
            items2, _ = ask_and_parse(again)
            if items2 is not None:
                for x in items2:
                    rec["quotes"].append({"turn": 2, "label": x["label"], "quote": x["quote"],
                                          "check": evidence.check(x["quote"], source)})
                items = items2
        rec["final"] = sorted({x["label"] for x in items if evidence.check(x["quote"], source) != "made_up"})
    rec["seconds"] = round(clock() - t0, 2)
    return rec

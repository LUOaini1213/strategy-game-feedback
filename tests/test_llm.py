"""不调用真模型：用写死的回答检查流程。"""
import json
import urllib.error

import pytest
from conftest import SKILL
from gfw import llm


def ans(*pairs):
    return json.dumps({"problems": [{"label": a, "quote": b} for a, b in pairs]}, ensure_ascii=False)


class Fake:
    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def __call__(self, model, messages, fmt):
        self.seen.append(messages)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return {"content": r, "in": 10, "out": 5}


def run(fake, review, labels, prompt="v2"):
    return llm.classify(review, "m", llm.load_prompt(SKILL / "prompts" / f"{prompt}.md"), labels, ask=fake)


def test_good_answer_takes_one_call(review, labels):
    r = run(Fake(ans(("stability", "一打開就閃退"), ("support", "客服只會回罐頭訊息"))), review, labels)
    assert r["final"] == ["stability", "support"] == r["first"] and r["calls"] == 1 and r["status"] == "ok"
    assert [q["check"] for q in r["quotes"]] == ["exact", "exact"] and not r["requoted"]


def test_made_up_quote_is_asked_again_then_dropped(review, labels):
    fake = Fake(ans(("stability", "一打開就閃退"), ("purchase", "扣了我三百塊")), ans(("stability", "一打開就閃退"),
                                                                    ("purchase", "錢沒有退")))
    r = run(fake, review, labels)
    assert r["requoted"] and r["calls"] == 2 and r["first"] == ["purchase", "stability"] and r["final"] == ["stability"]
    assert "扣了我三百塊" in fake.seen[1][-1]["content"] and len(fake.seen[1]) == 4
    assert [(q["turn"], q["check"]) for q in r["quotes"]] == [(1, "exact"), (1, "made_up"), (2, "exact"), (2, "made_up")]


def test_second_try_can_fix_the_quote(review, labels):
    r = run(Fake(ans(("purchase", "我想退錢")), ans(("purchase", "I want a refund"))), review, labels)
    assert r["final"] == ["purchase"]


@pytest.mark.parametrize("bad", ["不是 JSON", '{"problems": 3}', '{"x": []}', ans(("不存在的標籤", "閃退")),
                                 '{"problems":[{"label":"stability"}]}', '{"problems":[{"label":"stability","quote":5}]}'])
def test_bad_format_is_counted_and_retried(review, labels, bad):
    r = run(Fake(bad, ans()), review, labels)
    assert r["bad_format"] == 1 and r["status"] == "ok" and r["final"] == []
    r = run(Fake(bad, bad), review, labels)
    assert r["bad_format"] == 2 and r["status"] == "no_result" and r["final"] == [] and r["first"] is None


def test_timeouts_and_errors_are_counted_separately(review, labels):
    r = run(Fake(TimeoutError(), ans(("stability", "閃退"))), review, labels)
    assert (r["timeouts"], r["errors"], r["final"]) == (1, 0, ["stability"])
    r = run(Fake(urllib.error.URLError(TimeoutError()), urllib.error.URLError("連不上")), review, labels)
    assert (r["timeouts"], r["errors"], r["status"]) == (1, 1, "no_result")


def test_stars_shown_only_when_the_prompt_says_so(review, labels):
    p = llm.load_prompt(SKILL / "prompts" / "v2.md")
    assert "星級" not in llm.build_messages(p, labels, review)[1]["content"]
    assert "星级：1 星" in llm.build_messages({**p, "stars": True}, labels, review)[1]["content"]


def test_title_and_text_are_both_shown_to_the_model(review, labels):
    told = llm.build_messages(llm.load_prompt(SKILL / "prompts" / "v3.md"), labels, review)[1]["content"]
    assert review["title"] in told and review["text"] in told


def test_what_is_sent_to_the_local_model(monkeypatch):
    sent = []

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"message": {"content": "{}"}, "eval_count": 3, "prompt_eval_count": 7}).encode()

    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda req, timeout: sent.append((req, timeout)) or Reply())
    out = llm.ollama("qwen3.5:4b", [{"role": "user", "content": "x"}], {"type": "object"})
    llm.ollama("gemma3:4b", [])
    first, second = (json.loads(r.data) for r, _ in sent)
    assert first["options"]["temperature"] == 0 and first["options"]["seed"] == 1 and first["options"]["num_ctx"] == 4096
    assert first["think"] is False and first["format"] == {"type": "object"} and first["stream"] is False
    assert "think" not in second and "format" not in second and sent[0][1] == 60 and sent[0][0].full_url.startswith("http://127.0.0.1:")
    assert (out["in"], out["out"]) == (7, 3)


def test_long_reviews_are_cut_and_quotes_must_be_in_the_part_shown(labels):
    long = {"key": "k", "stars": 1, "title": "", "text": "好" * llm.MAX_CHARS + "一直閃退"}
    r = run(Fake(ans(("stability", "一直閃退")), ans()), long, labels)
    assert r["cut"] and r["final"] == [] and r["quotes"][0]["check"] == "made_up"


def test_schema_order_and_labels(labels):
    s = llm.schema(labels, True)["properties"]["problems"]["items"]
    assert list(s["properties"]) == ["quote", "label"] and s["properties"]["label"]["enum"] == list(labels)
    assert list(llm.schema(labels, False)["properties"]["problems"]["items"]["properties"]) == ["label", "quote"]


def test_every_prompt_file_loads_and_mentions_every_label(labels, review):
    files = sorted((SKILL / "prompts").glob("v*.md"))
    assert len(files) >= 2
    for f in files:
        p = llm.load_prompt(f)
        text = llm.build_messages(p, labels, review)[0]["content"]
        assert p["change"] and p["why"] and "{labels" not in text and all(k in text for k in labels)

"""三个小实验，用来说明大模型的基本道理。句子都是自己写的，不是玩家评论。需要本机 Ollama。

    python experiments/llm_basics.py

1. 分词：同一句话的繁体、简体、英文各占多少个词元。
2. 温度：同一个问题问 10 次，温度 0 和温度 1 各得到几种不同的回答。
3. 不约束结构：同一批句子，不给 JSON 结构约束时，有几次回答不能直接解析；去掉外面包的代码标记以后，还有几次不能。
"""
import json
import re
import urllib.request

from common import RESULTS, SKILL, save_json

from gfw import llm

MODEL = "qwen3.5:4b"
SENTENCES = {"繁体": "更新之後一直閃退，客服只會回罐頭訊息，儲值的元寶也沒有收到。",
             "简体": "更新之后一直闪退，客服只会回罐头消息，充值的元宝也没有收到。",
             "英文": "It keeps crashing after the update, support only sends canned replies, and I never got the gems I paid for."}
OPEN = "用一句话说说，策略手游的玩家为什么会在版本更新后给一星？"
TRICKY = ["更新之後一直閃退，客服只會回罐頭訊息。", "不花錢也能玩得很開心，推薦給大家。", "抽了兩百抽都沒有想要的武將，機率到底有沒有公開？",
          "Matched against whales again. My alliance quit.", "字太小了，手機上根本看不清楚。", "昨天儲值了，元寶到現在還沒進來！",
          "垃圾", "希望可以出簡體中文和粵語配音。", "被外掛打到退坑，檢舉也沒有人處理。", "還可以，就是太花時間。"]


def raw(messages, **options) -> dict:
    body = {"model": MODEL, "messages": messages, "stream": False, "think": False, "keep_alive": "3m",
            "options": {"seed": options.pop("seed", 1), "num_ctx": 4096, "num_predict": options.pop("num_predict", 300), **options}}
    req = urllib.request.Request(llm.URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:         # noqa: S310 本机地址
        return json.loads(r.read())


def tokens(text: str) -> int:
    """这句话占几个词元：带上它和不带它，差几个。"""
    one = raw([{"role": "user", "content": "。" + text}], temperature=0, num_predict=1)["prompt_eval_count"]
    two = raw([{"role": "user", "content": "。"}], temperature=0, num_predict=1)["prompt_eval_count"]
    return one - two


def main():
    out = {"model": MODEL, "tokens": {k: {"text": v, "chars": len(v), "tokens": tokens(v)} for k, v in SENTENCES.items()}}
    out["temperature"] = {}
    for t in (0, 1):
        got = [raw([{"role": "user", "content": OPEN}], temperature=t, seed=s, num_predict=80)["message"]["content"] for s in range(10)]
        out["temperature"][str(t)] = {"asked": 10, "different_answers": len(set(got)), "first_two": got[:2]}
    labels, prompt = llm.load_labels(SKILL / "config"), llm.load_prompt(SKILL / "prompts" / "v2.md")
    bad = {"free": 0, "unwrapped": 0, "schema": 0}
    for s in TRICKY:
        r = {"title": "", "text": s, "stars": 1}
        msgs = llm.build_messages(prompt, labels, r)
        answer = raw(msgs, temperature=0)["message"]["content"]
        bad["free"] += llm.parse(answer, labels) is None
        bad["unwrapped"] += llm.parse(re.sub(r"^```(json)?|```$", "", answer.strip()).strip(), labels) is None
        bad["schema"] += llm.parse(llm.ollama(MODEL, msgs, llm.schema(labels, False))["content"], labels) is None
    out["format"] = {"asked": len(TRICKY), "bad_without_schema": bad["free"], "bad_after_unwrapping": bad["unwrapped"], "bad_with_schema": bad["schema"]}
    save_json(RESULTS / "llm_basics.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

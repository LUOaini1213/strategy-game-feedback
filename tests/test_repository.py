"""仓库里的数据和文字守不守规矩：没有原文、没有昵称、切分没有串、说明里的数是最新的。"""
import csv
import json
import re

import pytest
from conftest import ROOT, SKILL

DATA = ROOT / "data"


def rows(name):
    with open(DATA / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_tables_only_have_the_allowed_columns():
    allowed = {"sample.csv": ["key", "game", "split", "date"], "gold.csv": ["key", "game", "split", "labels"],
               "labeled.csv": ["key", "game", "date", "stars", "version", "chars", "labels"],
               "rules_v1.csv": ["key", "labels"], "rules_v2.csv": ["key", "labels"],
               "trained.csv": ["key", "labels"],
               "labeling/decisions.csv": ["key", "split", "final", "reason", "note"]}
    for name, cols in allowed.items():
        assert list(rows(name)[0]) == cols, name
    for r in rows("labeled.csv"):
        assert re.fullmatch(r"[0-9a-f]{16}", r["key"]) and re.fullmatch(r"\d{4}-\d\d-\d\d", r["date"]) and r["stars"] in "12345"


def test_model_outputs_carry_no_quotes():
    files = list((DATA / "llm").rglob("*.jsonl"))
    assert files
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            for q in json.loads(line)["quotes"]:
                assert set(q) <= {"turn", "label", "check", "chars", "why"}


def test_every_test_review_is_later_than_every_development_review_of_the_same_game():
    s = rows("sample.csv")
    for g in {r["game"] for r in s if r["split"] == "dev"}:
        dev = [r["date"] for r in s if r["game"] == g and r["split"] == "dev"]
        test = [r["date"] for r in s if r["game"] == g and r["split"] == "test"]
        assert max(dev) < min(test)
    assert len({r["key"] for r in s}) == len(s)
    assert not {r["game"] for r in s if r["split"] == "newgame"} & {r["game"] for r in s if r["split"] != "newgame"}


def test_gold_covers_the_sample():
    a, b = rows("gold.csv"), rows("sample.csv")
    assert {(r["key"], r["split"], r["game"]) for r in a} == {(r["key"], r["split"], r["game"]) for r in b} and len(a) == len(b)


def test_prompt_examples_and_keywords_name_only_known_labels(labels):
    import yaml
    for f in (SKILL / "config").glob("keywords_v*.yaml"):
        assert set(yaml.safe_load(f.read_text(encoding="utf-8"))["labels"]) == set(labels)
    for f in (SKILL / "prompts").glob("v*.md"):
        used = set(re.findall(r'"label":"([a-z_]+)"', f.read_text(encoding="utf-8")))
        assert used <= set(labels)


def test_prompt_examples_quote_themselves_word_for_word():
    """提示词里的例子也要守规矩：依据必须是例子评论里的原话。"""
    from gfw import evidence
    n = 0
    for f in (SKILL / "prompts").glob("v*.md"):
        for review, answer in re.findall(r"评论：(.+)\n回答：(\{.*\})", f.read_text(encoding="utf-8")):
            for x in json.loads(answer)["problems"]:
                assert evidence.check(x["quote"], review) == "exact"
                n += 1
    assert n >= 16


@pytest.mark.skipif(not (ROOT / "README.md").exists(), reason="说明还没生成")
def test_documents_match_the_results():
    import build_docs
    for name, text in build_docs.build().items():
        assert (ROOT / name).read_text(encoding="utf-8") == text, f"{name} 不是最新的，运行 build_docs.py"


def test_hand_written_counts_in_the_samples():
    """周报样例的说明里有几个手写的数，和标签表对一遍。"""
    from gfw import weekly
    t = [r for r in rows("labeled.csv") if r["game"] == "sgz_tw" and weekly.monday(r["date"]) == "2025-05-26"]
    assert len(t) == 19
    t = [r for r in rows("labeled.csv") if r["game"] == "hongtu_tw" and weekly.monday(r["date"]) == "2021-05-10"]
    assert len(t) == 46
    t = [r for r in rows("labeled.csv") if r["game"] == "wos_us" and weekly.monday(r["date"]) == "2026-12-21"]
    by_rule = {r["key"]: r["labels"].split() for r in rows("rules_v2.csv")}
    assert sum("stability" in r["labels"].split() for r in t) == 9 and sum("stability" in by_rule[r["key"]] for r in t) == 5
    review = json.loads((DATA / "alert_review.json").read_text(encoding="utf-8"))
    found = json.loads((ROOT / "results" / "alerts.json").read_text(encoding="utf-8"))["games"]
    assert {(r["game"], r["week"], r["label"]) for r in review["alerts"]} == {
        (g, a["week"], a["label"]) for g, v in found.items() for a in v["real_alerts"]}
    assert {(r["game"], r["week"]) for r in review["volume"]} == {(g, a["week"]) for g, v in found.items() for a in v["volume"]["alerts"]}


def test_every_confirmed_alert_names_the_event_it_belongs_to():
    review = json.loads((DATA / "alert_review.json").read_text(encoding="utf-8"))
    every = review["alerts"] + review["volume"]
    assert all(("event" in r) == r["same_event"] for r in every)


def test_licence_and_readme_say_the_same_thing_about_review_text():
    licence, readme = (" ".join((ROOT / n).read_text(encoding="utf-8").split()) for n in ("LICENSE", "README.md"))
    assert "No review text is included in this repository" in licence and "No review text is stored in this repository" in readme
    assert "excerpts" not in licence and "评论原文只在本机，不进仓库" in readme


def test_skill_ships_with_the_method_the_evaluation_recommends():
    import facts
    import yaml
    d, cfg = facts.load(), yaml.safe_load((SKILL / "config" / "settings.yaml").read_text(encoding="utf-8"))
    assert cfg["method"] == d["test"]["recommended"] and set(cfg["weak_labels"]) == set(facts.weak(d))
    assert cfg["model"] == facts.MODEL_NAME[d["pick"]["model"].split("__")[0]] and cfg["prompt"] == d["pick"]["model"].split("__")[1]
    assert cfg["keywords"] == f"keywords_{d['pick']['rules']}.yaml" and cfg["alert"] == facts.CFG

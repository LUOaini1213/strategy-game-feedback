import pytest
from gfw import evidence, rules, text

SRC = "更新後一直閃退\n昨天更新完，一打開就閃退。客服只會回罐頭訊息！！ I want a refund."


@pytest.mark.parametrize("quote,want", [
    ("一打開就閃退", "exact"),
    ("一打開就閃退客服只會回罐頭訊息", "loose"),        # 只少了标点
    ("i want a REFUND", "loose"),
    ("一打开就闪退", "made_up"),                      # 改成简体就不是原话了
    ("一打開就當機", "made_up"),
    ("一打開...罐頭訊息", "made_up"),                 # 省略中间也不算
    ("", "made_up"), ("退", "made_up"), ("！！", "made_up"),
])
def test_evidence_must_be_the_reviewers_own_words(quote, want):
    assert evidence.check(quote, SRC) == want


@pytest.mark.parametrize("quote,why", [
    ("昨天更新完...只會回罐頭訊息", "spliced"), ("一打开就闪退", "script"), ("昨天更新完，打開遊戲就閃退", "reworded"),
    ("扣了我三百塊錢", "absent"), ("昨天更新完...扣了我三百塊", "absent"), ("", "too_short"), ("退", "too_short")])
def test_failed_quotes_are_sorted_by_what_went_wrong(quote, why):
    assert evidence.check(quote, SRC) == "made_up" and evidence.why_not(quote, SRC) == why


def test_quotes_copied_from_the_prompt_are_recognised():
    prompt = "例子：吃相越來越難看"
    assert evidence.why_not("吃相越来越难看", SRC, prompt) == "from_prompt"
    long = "例子：新玩家一進來就被高等級的盟打爆，根本不該分在同一區"
    assert evidence.why_not("新玩家一進來就被高等級的盟打爆，根本不應該分在同一區", SRC, long) == "from_prompt"   # 改了一个字也认得
    assert evidence.why_not("昨天更新完，打開遊戲就閃退", SRC, prompt) == "reworded"
    assert evidence.why_not("吃相越来越难看", SRC) == "absent" and evidence.why_not("例子", SRC, prompt) == "absent"


def test_normalise_makes_traditional_width_and_case_the_same():
    assert text.normalise("閃退  ＡＢＣ") == "闪退 abc"


def test_full_text_has_title_and_body():
    assert text.full_text({"title": "標題", "text": "內文"}) == "標題\n內文"
    assert text.full_text({"title": "", "text": "內文"}) == "內文"


@pytest.fixture
def rule_file(tmp_path):
    p = tmp_path / "k.yaml"
    p.write_text("""
max_stars: 4
skip_all: [不用花钱]
labels:
  pay: {zh: [花钱, 're:抽.{0,3}不到'], en: ["p2w", "whales?"], max_stars: 3}
  bug: {zh: [闪退], en: ["ads?"], skip: [没有闪退], strong: ["一直.{0,2}黑屏"]}
""", encoding="utf-8")
    return rules.KeywordRules(p)


@pytest.mark.parametrize("t,stars,want", [
    ("要一直花錢", 1, {"pay"}), ("不用花錢也能玩", 1, set()), ("抽了都抽半天不到", 1, {"pay"}),
    ("this is P2W!", 1, {"pay"}), ("whale game", 2, {"pay"}), ("too many ads", 1, {"bug"}),
    ("a sad story", 1, set()), ("閃退", 4, {"bug"}), ("閃退", 5, set()), ("花錢", 4, set()),
    ("沒有閃退", 1, set()), ("一直給我黑屏", 5, {"bug"}), ("閃退又花錢", 1, {"pay", "bug"}),
])
def test_keyword_rules(rule_file, t, stars, want):
    assert set(rule_file.classify({"title": "", "text": t, "stars": stars})) == want

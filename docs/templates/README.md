# 策略手游玩家反馈周报

把策略手游在苹果应用商店的公开评论，自动分成 10 类问题，每周算出哪一类占多少、哪一类突然变多，写成运营能直接用的周报，再把整套做法打包成别人也能用的技能包。

在 {{n_test}} 条没看过的评论上，本机小模型的准确程度（宏平均 F1，0 到 1）是 {{model_macro}}，关键词规则只有 {{rules_macro}}，差距超过事先定的门槛，所以周报用小模型。报警很少误报（一份周报 {{fa}}），真实数据里报过的 {{n_alerts}} 次占比报警和 {{n_jumps}} 次总数报警，读原文后 {{n_true_all}} 次确实是同一件事。

最大的局限有两个。**标准答案是 AI 助手标的，{{author}}**，而 AI 助手和小模型可能错在相似的地方，对小模型有利。另外，会去商店写评论的人很少，三國志・戰略版在台灣一周只有 {{sgz_week}} 条左右，只有出了大事才看得出变化。

- 先看周报样例：[最近的一周](docs/weekly_sample_recent.md)，[一次更新事故](docs/weekly_sample_alert.md)，[评论很少的游戏](docs/weekly_sample_quiet_game.md)，网页版（下载后双击 `docs/index.html`，不用联网）
- 再看：[完整结果](docs/results.md)，[动手之前写的设计](docs/design.md)，[技能包](skill/weekly-game-feedback/SKILL.md)，[换一个游戏的试用记录](docs/new_game_trial.md)

![网页截图](docs/img/page.png)

## 先解释几个词

| 词 | 意思 |
|---|---|
| 查全率 | 真有 10 条这类问题，找出来几条。低，就是漏得多 |
| 查准率 | 它说 10 条是这类，几条真的是。低，就是错得多 |
| F1 | 查全和查准合成的一个数，0 到 1，两个都高它才高 |
| 宏平均 F1 | 10 类各算一个 F1 再平均，小类和大类一样重。本仓的主指标 |
| 提示词 | 写给大模型的说明：要做什么、标签怎么定义、怎么回答 |
| 编造 | 模型给的依据在评论原文里找不到 |
| 95% 区间 | 换一批评论重来，结果大致会落在的范围 |
| 误报 | 其实没有变多，却报了警 |

## 结果一：三种分类哪种准

{{n_test}} 条检验段评论，全部晚于调试用的评论，只跑了一次。

{{overall_test}}

{{labels_test}}

- **用小模型。** 它的宏平均 F1 比关键词规则{{model_vs}}。在 4 GB 显存的笔记本上每条评论约 {{sec}} 秒，一周几十条，几分钟就能跑完。
- **看着错例补关键词，等于背答案。** 关键词在调试段上从 {{rules1_dev}} 补到 {{rules_dev}}，到了新评论只剩 {{rules_macro}}，和一次没调过的第一版（{{rules1_test}}）差不多。
- **两个合起来没有更好。** 比关键词规则{{hybrid_vs}}。
- 小模型的错多半是「打多了」：一条评论里每提到一件事，它就想给一个标签。

## 结果二：提示词改了四版

{{prompt_table}}

{{prompt_story}}

## 结果三：防编造

模型每打一个标签，都要抄一句评论当依据，程序去原文里找。检验段上，{{health}}。

- 这 {{made_up}} 条里，{{changed}} 条是改了几个字，{{from_prompt}} 条是**从提示词的例子里抄来的**：评论没这么说，模型把我写的例子当成了原话。更小的 qwen2.5:3b 更严重，80 条评论上给了 {{q25_quotes}} 条依据，{{q25_prompt}} 条是把标签定义整段抄了过来。
- 找不到的，程序让模型重答一次，再不行就丢掉那个标签。所以报告里的依据一定是原话。
- 但准确率几乎没变（宏平均 F1 核对前 {{unchecked_macro}}，核对后 {{model_macro}}）。**原话是真的，不等于标签是对的。**
- 全部 {{all_n}} 条评论跑下来，{{all_quotes}} 条依据里 {{all_made_up}} 条找不到（{{all_rate}}），格式错误 {{all_bad}} 次，超时 {{all_timeouts}} 次，最后没有结果的 {{all_noresult}} 条。格式错误少，是因为强制它按固定格式写。

## 结果四：报警

「突然变多」的规则：把这一周和前 8 周的评论混在一起随便抽，抽到这么多的机会小于 1%，并且至少 3 条、占比至少是之前的 2 倍。

- **误报少。** 把评论日期打乱 1,000 次来试，一份周报出现误报的机会是 {{fa}}。常见的「超过平均值加两倍标准差」是 {{sig}}。
- **漏报多。** 每周 20 条评论，平时占 10% 的问题翻到 3 倍，只有 {{v20}} 的机会被报出来；每周 80 条是 {{v80}}。
- **真实的报警。** {{n_alert_weeks}} 周里报了 {{n_alerts}} 次，读完原文，{{n_true}} 次说的确实是同一件事。比如鴻圖之下 2021 年 5 月 14 日更新后苹果手机登不进去；最近的一次是寒霜啟示錄 2026 年 12 月 21 日更新后，有玩家打不开游戏。同一周用关键词来分，只找出一半，没有报警。
- **评论少的游戏要另想办法。** 三國志・戰略版平时一周两条，占比没法判断。看过数据之后，又加了一条「评论总数至少 10 条，并且是平时的 3 倍」：在 {{jump_weeks}} 个能判断的周里报了 {{n_jumps}} 次，读原文 {{n_jumps_true}} 次是真事，其中三國志・戰略版 2 次（2023 年 4 月的程序漏洞，2025 年 5 月要求改版一名武将）。这条规则的门槛是看着数据定的，还要在新数据上验证。

## 结果五：换一个没用过的游戏

{{new_story}}

## 哪些类可以直接用

- 可以直接引用数字的：{{good}}。
- 要人看过再用的：{{weak}}。原因是检验段上标准答案不到 10 条，说不准，或者查全率、查准率不到 60%。周报里会自动标出来。

## 怎么运行

```
python -m pip install -r requirements.txt
python -m pytest                       # 全部测试，不联网，不用模型
python experiments/reproduce.py        # 从仓库里的标签重算全部结果、说明和网页
```

想给自己的游戏出一份周报，照 [技能包](skill/weekly-game-feedback/SKILL.md) 做，三条命令。

评论原文不在仓库里。要从头重做分类，先运行 `skill/weekly-game-feedback/scripts/fetch_reviews.py` 取评论（取到的会是新的评论，数字会不同），再运行 `experiments/run_rules.py`；小模型部分用 `experiments/run_llm.py`，需要本机装 Ollama。本机是 4 GB 显存的笔记本，{{model_name}} 每条评论约 {{sec}} 秒。

## 标准答案怎么来，可信到什么程度

{{n_gold}} 条评论由 AI 助手标了两遍，整条完全一样的占 {{same_share}}，不一样的逐条裁定并写了理由。这两遍是同一个 AI 助手做的，一致率高只说明它前后一致，不说明标得对。

**{{author}}。** 核对的办法已经备好：

```
python experiments/make_label_page.py              # 生成 local/作者打分页.html，60 条，只有评论，没有答案
python experiments/score_author.py 下载到的文件.json   # 一条命令算出作者和标准答案的一致率
```

## 局限

- 写评论的只是少数玩家，占比不能当成「多少玩家不满」。
- 三國志・戰略版在台灣商店平均一周只有 {{sgz_week}} 条左右新评论，这个渠道撑不起它的每周报告。要按周看，得加上别的渠道，比如客服工单和游戏内反馈。
- 订阅源经常返回空页，{{requests}} 次请求只有 {{requests_ok}} 次有内容，有几页一直没有取到。
- 占比的区间只算了「碰巧抽到哪些评论」，没有算分类错误。
- 标准答案、裁定和报警核对都由 AI 助手完成（{{author}}）。
- 换到没用过的游戏，小模型宏平均 F1 从 {{model_macro}} 变成 {{new_model}}，新游戏要先抽样核对，再用它的数字。
- 周报用的标签是分两种运行设置跑完的（一部分模型层放处理器，或者全放显卡）。抽 {{rr_n}} 条用原来的设置重做，{{rr_same}} 条完全一样，影响很小，细节在 [完整结果](docs/results.md)。
- 只试了 4 个能在 4 GB 显存上跑的小模型。更大的模型可能更好，这里没有试。

## 数据、隐私和署名

数据来自苹果应用商店公开的评论订阅源，不需要登录。每条只保留编号的哈希、日期、星级、版本、字数和标签，不保存昵称；评论原文只在本机，不进仓库。周报样例和网页里的例子是 AI 助手读完原文后用自己的话写的大意。游戏名称属于各自的权利人，本项目和这些游戏、苹果公司都没有关系。

作者 Wenjie Luo（GitHub LUOaini1213）。个人学习项目，代码、标注和文字由 AI 编程助手协助完成。代码用 MIT 许可。

## English summary

Weekly feedback reports for strategy mobile games, built from {{n_reviews}} public App Store reviews. Reviews are sorted into 10 problem types; the report gives each type's share with an interval and flags sudden increases with an exact test.

On {{n_test}} later, unseen reviews, a 4B model running on a laptop scored a macro F1 of {{model_macro}} against {{rules_macro}} for a tuned keyword list. The keyword list looked good on the development set ({{rules_dev}}) but that was memorisation. Every label must come with a quote that the program finds in the review: {{made_up}} of {{quotes}} quotes failed. On shuffled dates a weekly report raises a false alarm {{fa}} of the time; the usual mean-plus-two-standard-deviations rule does so {{sig}} of the time. The cost is missed alarms when there are few reviews.

Reference labels were made by an AI assistant in two passes and have not been checked by the author yet. No review text is stored in this repository. Personal study project; not affiliated with any of the games or with Apple.

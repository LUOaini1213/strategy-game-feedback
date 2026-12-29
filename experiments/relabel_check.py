"""复核：检验段里另抽 60 条，由另一个 AI 助手会话只看原文和标签定义重标一遍，看标准答案稳不稳、结论会不会变。

    python experiments/relabel_check.py        # 读 data/labeling/relabel60.txt，写 results/relabel60.json

重标的人没有看过这 60 条的标准答案和任何一种做法的输出，但看过每一类一共有几条。仍然是 AI 助手，不能代替作者自己核对。
"""
from common import DATA, RESULTS, load_json, save_json
from compile_gold import CODE
from evaluate import LABELS, diff, gold, matrix, model, rules, score

from gfw import stats


def read(path, full: dict[str, str]) -> dict[str, set]:
    """每行：编号前 6 位 空格 标签字母（没有问题写 -）。full 是 {前 6 位: 完整编号}。"""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, codes = line.split()
        if full[key] in out:
            raise ValueError(f"重复：{key}")
        out[full[key]] = set() if codes == "-" else {CODE[c] for c in codes}
    return out


def compare(again: dict[str, set], g: dict[str, set], r: dict[str, set], m: dict[str, set]) -> dict:
    """again 是重标的答案，g 是原来的标准答案，r 和 m 是关键词和小模型的结果。"""
    keys = sorted(again)
    A, G = matrix(keys, again), matrix(keys, g)
    same = int((A == G).all(1).sum())
    return {"n": len(keys), "same_all": same, "same_all_ci": stats.wilson(same, len(keys)), "kappa_pooled": stats.kappa(A.ravel(), G.ravel()),
            "labels": {x: {"again": int(A[:, j].sum()), "gold": int(G[:, j].sum())} for j, x in enumerate(LABELS)},
            "against_again": {"rules": score(keys, again, r)["macro_f1"], "model": score(keys, again, m)["macro_f1"], "gap": diff(keys, again, r, m)},
            "against_gold": {"rules": score(keys, g, r)["macro_f1"], "model": score(keys, g, m)["macro_f1"], "gap": diff(keys, g, r, m)}}


def main():
    pick, g = load_json(DATA / "choices.json"), gold("test")
    again = read(DATA / "labeling" / "relabel60.txt", {k[:6]: k for k in g})
    out = {"who": "另一个 AI 助手会话，只看原文和标签定义", **compare(again, g, rules(pick["rules"]), model("test", pick["model"]))}
    save_json(RESULTS / "relabel60.json", out)
    print(f"重标 {out['n']} 条，整条一样 {out['same_all']} 条，kappa {out['kappa_pooled']:.2f}；"
          f"按重标的答案算：关键词 {out['against_again']['rules']:.2f}，小模型 {out['against_again']['model']:.2f}")


if __name__ == "__main__":
    main()

"""补一个对照：拿调试段的标准答案训练一个小分类器（字和词的出现次数加逻辑回归），看它比关键词和小模型怎么样。需要本机原文。

    python experiments/train_small.py        # 写 data/trained.csv（只有编号哈希和标签）和 results/trained.json

这一步是复核时补的，那时检验段已经打开过。训练、正则强度和门槛都只用调试段（五折交叉验证），结果只作参考，不改原来的选择。
"""
import csv
import math
import re
from collections import Counter

import numpy as np
from common import DATA, RESULTS, raw_reviews, save_json
from evaluate import LABELS, gold, matrix

from gfw import stats
from gfw.text import full_text, normalise

STRENGTHS, CUTS, FOLDS = (0.3, 1.0, 3.0, 10.0, 30.0), (-0.8, -0.6, -0.4, -0.2, 0.0, 0.2), 5


def pieces(text: str) -> Counter:
    """中文取相邻的 1 到 3 个字，英文取单词和相邻两个单词。"""
    t, out = normalise(text), Counter()
    for seg in re.findall(r"[\u4e00-\u9fff]+", t):
        out.update(seg[i:i + n] for n in (1, 2, 3) for i in range(len(seg) - n + 1))
    words = re.findall(r"[a-z0-9']+", t)
    out.update(f"w:{a}" for a in words)
    out.update(f"w:{a} {b}" for a, b in zip(words, words[1:]))
    return out


class Vectors:
    """每条评论变成一行数：出现次数取对数，太常见的字词压低（TF-IDF），整行长度变成 1。词表只来自训练的评论。"""

    def __init__(self, bags: list[Counter]):
        df = Counter(x for b in bags for x in b)
        self.pos = {x: i for i, x in enumerate(sorted(x for x, c in df.items() if c >= 2))}
        self.idf = np.array([math.log((1 + len(bags)) / (1 + df[x])) + 1 for x in self.pos])

    def __call__(self, bags: list[Counter]) -> np.ndarray:
        X = np.zeros((len(bags), len(self.pos)))
        for i, b in enumerate(bags):
            for x, c in b.items():
                if x in self.pos:
                    X[i, self.pos[x]] = (1 + math.log(c)) * self.idf[self.pos[x]]
        size = np.linalg.norm(X, axis=1, keepdims=True)
        return X / np.where(size == 0, 1, size)


def logistic(A: np.ndarray, y: np.ndarray, c: float, steps: int = 30) -> np.ndarray:
    """牛顿法解逻辑回归，截距不罚；少的那一边按比例加重。返回系数，最后一个是截距。"""
    n = len(y)
    w = np.where(y, n / (2 * max(1, y.sum())), n / (2 * max(1, (~y).sum())))
    A = np.hstack([A, np.ones((n, 1))])
    pen, b = np.eye(A.shape[1]), np.zeros(A.shape[1])
    pen[-1, -1] = 1e-6
    for _ in range(steps):
        p = 1 / (1 + np.exp(-np.clip(A @ b, -30, 30)))
        step = np.linalg.solve(c * (A.T * (w * p * (1 - p))) @ A + pen, c * A.T @ (w * (p - y)) + pen @ b)
        b = b - step
        if np.abs(step).max() < 1e-8:
            break
    return b


def scores(train: list[Counter], Y: np.ndarray, other: list[Counter], c: float) -> np.ndarray:
    """每一类训练一个，给 other 打分。大于 0 表示更像有这个问题。训练里不到两条的类不猜。"""
    vec = Vectors(train)
    X, Z = vec(train), vec(other)
    U, S, V = np.linalg.svd(X, full_matrices=False)     # 评论比字词少得多，先压到评论条数那么多维，结果不变
    out = np.full((len(other), Y.shape[1]), -np.inf)
    for j in range(Y.shape[1]):
        if Y[:, j].sum() >= 2:
            b = logistic(U * S, Y[:, j], c)
            out[:, j] = Z @ V.T @ b[:-1] + b[-1]
    return out


def main():
    raw, g = raw_reviews(), gold("dev")
    keys = sorted(g)
    bags, Y = [pieces(full_text(raw[k])) for k in keys], matrix(keys, g)
    fold = np.random.default_rng(20261229).permutation(len(keys)) % FOLDS
    best = None
    for c in STRENGTHS:
        S = np.empty(Y.shape)
        for f in range(FOLDS):
            tr, te = np.flatnonzero(fold != f), np.flatnonzero(fold == f)
            S[te] = scores([bags[i] for i in tr], Y[tr], [bags[i] for i in te], c)
        for cut in CUTS:
            m = stats.macro_f1(Y, S > cut)
            if best is None or m > best[0]:
                best = (m, stats.micro_f1(Y, S > cut), c, cut)
    _, _, c, cut = best
    later = sorted([*gold("test"), *gold("newgame")])
    P = scores(bags, Y, [pieces(full_text(raw[k])) for k in later], c) > cut
    with open(DATA / "trained.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["key", "labels"])
        w.writerows([k, " ".join(x for x, y in zip(LABELS, row) if y)] for k, row in zip(later, P))
    save_json(RESULTS / "trained.json", {"trained_on": len(keys), "folds": FOLDS, "strength": c, "cut": cut,
                                         "dev_cv_macro_f1": best[0], "dev_cv_micro_f1": best[1]})
    print(f"调试段交叉验证 宏平均 {best[0]:.3f} 微平均 {best[1]:.3f}，强度 {c}，门槛 {cut}")


if __name__ == "__main__":
    main()

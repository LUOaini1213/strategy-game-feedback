"""用到的统计只有三样，都能手算小例子：占比的区间、精确检验、准确率。"""
from __future__ import annotations

import math

import numpy as np

Z95 = 1.959964


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """占比 k/n 的 95% 区间（Wilson 区间）。数量少、占比接近 0 时也不会跑到 0 以下。"""
    if n == 0:
        return (0.0, 1.0)
    p, z2 = k / n, z * z
    mid = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return (0.0 if k == 0 else max(0.0, mid - half), 1.0 if k == n else min(1.0, mid + half))


def _logc(n: int, k: int) -> float:
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def fisher_more(k_now: int, n_now: int, k_before: int, n_before: int) -> float:
    """把两段评论混在一起随便抽 n_now 条，抽到至少 k_now 条这类问题的机会。

    例：这周 5 条里有 3 条，之前 10 条里有 1 条。一共 15 条、4 条是这类。
    从 15 条里抽 5 条，抽到至少 3 条的机会是 (C(4,3)×C(11,2) + C(4,4)×C(11,1)) ÷ C(15,5) = 231 ÷ 3003 = 7.7%。
    """
    total, hits = n_now + n_before, k_now + k_before
    if n_now == 0 or hits == 0:
        return 1.0
    base = _logc(total, n_now)
    p = sum(math.exp(_logc(hits, k) + _logc(total - hits, n_now - k) - base)
            for k in range(k_now, min(hits, n_now) + 1) if n_now - k <= total - hits)
    return min(1.0, p)


def prf(gold: np.ndarray, pred: np.ndarray) -> dict:
    """一类的查准率、查全率、F1。gold 和 pred 都是 0/1。没有可算的写 None，不写 0。"""
    g, p = np.asarray(gold, bool), np.asarray(pred, bool)
    tp, fp, fn = int((g & p).sum()), int((~g & p).sum()), int((g & ~p).sum())
    return {"n_gold": tp + fn, "n_pred": tp + fp, "tp": tp,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None}


def macro_f1(G: np.ndarray, P: np.ndarray) -> float:
    """每一类先算 F1 再平均，大类小类一样重。标准答案和预测里都没有的类不参加平均。"""
    tp, fp, fn = (G & P).sum(0), (~G & P).sum(0), (G & ~P).sum(0)
    den = 2 * tp + fp + fn
    ok = den > 0
    return float((2 * tp[ok] / den[ok]).mean()) if ok.any() else 0.0


def micro_f1(G: np.ndarray, P: np.ndarray) -> float:
    """所有类的对错放在一起算 F1，大类占的份量大。"""
    tp, fp, fn = (G & P).sum(), (~G & P).sum(), (G & ~P).sum()
    return float(2 * tp / (2 * tp + fp + fn)) if tp + fp + fn else 0.0


def kappa(a, b) -> float | None:
    """两遍标注去掉碰巧一致之后的一致程度。两遍都全是同一个答案时没法算，返回 None。"""
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    po = float((a == b).mean())
    pe = float(a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean()))
    return None if pe >= 1 else (po - pe) / (1 - pe)


def boot(fn, n: int, reps: int = 2000, seed: int = 20261229) -> tuple[float, float]:
    """按评论重抽样，给 fn(抽中的下标) 的 95% 区间。"""
    rng = np.random.default_rng(seed)
    vals = [fn(rng.integers(0, n, n)) for _ in range(reps)]
    return tuple(float(x) for x in np.percentile(vals, [2.5, 97.5]))


def boot_groups(fn, groups, reps: int = 2000, seed: int = 20261229) -> tuple[float, float]:
    """按组重抽样：同一周的评论常在说同一件事，不能当成互不相干的，所以一抽就抽一整组。groups 是每条评论属于哪一组。"""
    groups = np.asarray(groups)
    parts = [np.flatnonzero(groups == g) for g in np.unique(groups)]
    rng = np.random.default_rng(seed)
    vals = [fn(np.concatenate([parts[i] for i in rng.integers(0, len(parts), len(parts))])) for _ in range(reps)]
    return tuple(float(x) for x in np.percentile(vals, [2.5, 97.5]))

"""实验脚本共用的路径和小函数。评论原文只在 local/，不进仓库。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skill" / "weekly-game-feedback"
sys.path.insert(0, str(SKILL))

from gfw import store  # noqa: E402

LOCAL, DATA, RESULTS = ROOT / "local", ROOT / "data", ROOT / "results"
RAW = LOCAL / "data" / "raw"


def raw_reviews() -> dict:
    """本机有原文时返回 {编号哈希: 评论}。"""
    out = {}
    for p in sorted(RAW.glob("*.jsonl")):
        for r in store.read_jsonl(p):
            out[r["key"]] = r
    return out


def tidy(x):
    """小数统一留 10 位。不同电脑算出来的最后一两位可能不同，留短一点，重算时文件才会一字不差。"""
    if isinstance(x, float):
        return round(x, 10)
    if isinstance(x, dict):
        return {k: tidy(v) for k, v in x.items()}
    return [tidy(v) for v in x] if isinstance(x, (list, tuple)) else x


def save_json(path, obj) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(tidy(obj), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

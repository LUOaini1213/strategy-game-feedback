"""一条命令，从仓库里的标签和模型结果重算全部数字、说明、周报样例和网页。不联网，不用模型，不需要评论原文。

    python experiments/reproduce.py
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = ("compile_gold.py", "choose.py", "evaluate.py", "relabel_check.py", "alert_study.py", "recheck.py", "build_docs.py")


def main():
    for s in STEPS:
        print("==", s, flush=True)
        subprocess.run([sys.executable, str(HERE / s)], check=True)


if __name__ == "__main__":
    main()

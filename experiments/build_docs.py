"""把结果写进说明、完整结果、周报样例和网页。每个数都从 results/ 和 data/ 取，手写的文字在 docs/templates/。

    python experiments/build_docs.py            # 重写
    python experiments/build_docs.py --check    # 只检查现有文件是不是最新的，不一致就报错
"""
import json
import re
import sys

from common import DATA, ROOT, load_json

import facts
from texts import page_data, values

from gfw import report, weekly

T = ROOT / "docs" / "templates"


def fill(template: str, v: dict) -> str:
    """把 {{名字}} 换成数。名字不存在就报错，多出来没用到的名字不管。"""
    def one(m):
        if m.group(1) not in v:
            raise KeyError(f"模板里用到的 {m.group(1)} 没有算")
        return str(v[m.group(1)])
    return re.sub(r"\{\{(\w+)\}\}", one, template)


def sample(name: str, d: dict, rows: list[dict]) -> str:
    """一份周报样例。例子是转述，不是原文。"""
    para = load_json(DATA / "paraphrases.json")[name]
    gaps = d["pull"]["games"][para["game"]]["gaps"]
    missing = report.missing_note(gaps, weekly.shift(para["week"], -facts.CFG["weeks_before"]), weekly.shift(para["week"], 1))
    s = weekly.summarise([r for r in rows if r["game"] == para["game"]], para["week"], list(facts.LABELS), facts.CFG,
                         gaps)
    note = "下面是 AI 助手读完原文后用自己的话写的大意，不是原文。"
    settings = facts.yaml.safe_load((facts.SKILL / "config" / "settings.yaml").read_text(encoding="utf-8"))
    text = report.render((facts.SKILL / "templates" / "weekly_report.md").read_text(encoding="utf-8"), s,
                         game=facts.GAMES[para["game"]]["name"], labels=facts.LABELS, cfg=facts.CFG, method=report.METHOD_NAME[facts.used(d)[0]],
                         weak=facts.weak(d), examples_md=report.examples(facts.examples(rows, para), facts.NAMES, note),
                         caveats=missing + settings["caveats"] + para.get("notes", []))
    return text.rstrip("\n") + "\n"


def build() -> dict:
    d, rows = facts.load(), facts.labeled()
    v = values(d, rows)
    data = json.dumps(page_data(d, rows), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return {"README.md": fill((T / "README.md").read_text(encoding="utf-8"), v),
            "docs/results.md": fill((T / "results.md").read_text(encoding="utf-8"), v),
            "docs/weekly_sample_alert.md": sample("alert", d, rows),
            "docs/weekly_sample_quiet_game.md": sample("quiet_game", d, rows),
            "docs/weekly_sample_recent.md": sample("recent", d, rows),
            "docs/index.html": (T / "page.html").read_text(encoding="utf-8").replace("__DATA__", data)}


def main():
    old = []
    for name, text in build().items():
        path = ROOT / name
        if "--check" in sys.argv:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                old.append(name)
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
            print("写好", name)
    if old:
        raise SystemExit(f"这些文件和结果对不上，先运行 build_docs.py：{old}")
    if "--check" in sys.argv:
        print("说明、结果、周报样例和网页都和 results/ 一致")


if __name__ == "__main__":
    main()

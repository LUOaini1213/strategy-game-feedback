"""用关键词规则给全部评论打标签，写出 data/rules_v1.csv、data/rules_v2.csv（只有编号哈希和标签）。需要本机原文。"""
import csv

from common import DATA, SKILL, raw_reviews

from gfw.rules import KeywordRules


def main():
    reviews = raw_reviews()
    for path in sorted((SKILL / "config").glob("keywords_v*.yaml")):
        rules, name = KeywordRules(path), path.stem.split("_")[1]
        with open(DATA / f"rules_{name}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["key", "labels"])
            for k in sorted(reviews):
                w.writerow([k, " ".join(rules.classify(reviews[k]))])
        print(path.name, len(reviews))


if __name__ == "__main__":
    main()

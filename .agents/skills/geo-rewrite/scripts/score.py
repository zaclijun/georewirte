"""Single versioned scoring implementation. All numeric inputs are dimension scores."""
import hashlib
import json
import re
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
CARDS = json.loads((ASSETS / "rubrics.json").read_text(encoding="utf-8"))
VERSION = "3.0.0"


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def grade(n):
    return next(g for floor, g in [(90, "S"), (75, "A"), (60, "B"), (40, "C"), (0, "D")] if n >= floor)


def score(asset, article, items):
    card = CARDS[asset]
    keys = card["dimensions"]
    weights = card["weights"]
    indexed = {row["name"]: row for row in items}
    if len(items) != 6 or set(indexed) != set(keys) or len(indexed) != 6:
        raise ValueError("量表需六个唯一维度，缺项或重名不能计分")
    dims = []
    total = 0
    for name, weight in zip(keys, weights):
        row = indexed[name]
        value = row["score"]
        if type(value) is not int or not 0 <= value <= 100:
            raise ValueError("维度分须为 0–100 整数")
        if not row["quote"].strip() or row["quote"] not in article:
            raise ValueError("找不到评分原文片段 " + name)
        if not re.search(r"[0-9]", row["comment"]) or not row["action"].strip():
            raise ValueError("缺少量化依据或建议 " + name)
        total += value * weight
        dims.append({**row, "grade": grade(value), "weight": weight / sum(weights)})
    n = float((Decimal(total) / sum(weights)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    return dict(overall=n, grade=grade(n), dimensions=dims, article_hash=digest(article),
                rubric=asset, version=VERSION, rubric_hash=digest(card),
                counts={"paragraphs": len(re.split(r"\n\s*\n", article.strip())),
                        "numbers": len(re.findall(r"\d+(?:\.\d+)?%?", article)),
                        "headings": len(re.findall(r"^#{1,6} ", article, re.M)),
                        "links": len(re.findall(r"https?://", article))})


def gate(result):
    if result["hard_blockers"]:
        return "needs_material", ["blocked"]
    if result["task"] == "score_only":
        return "review", ["diagnosis_only"]
    flags = []
    delta = result["delta"]
    if delta is not None:
        stop, warn = (-6, -2) if result["asset"] in ("wechat_publish", "zhihu_answer", "xhs_legacy") else (-8, -3)
        if delta <= stop:
            flags.append("not_recommended")
        elif delta <= warn:
            flags.append("degraded")
        elif delta <= 2:
            flags.append("review_delta")
    elif result["score_after"]["overall"] < 80:
        flags.append("review_score")
    if result["missing_sources"] or result["review_notes"]:
        flags.append("review_evidence")
    return ("review" if flags else "ready"), flags

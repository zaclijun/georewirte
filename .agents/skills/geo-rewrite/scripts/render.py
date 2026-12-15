import json
from html import escape
from score import ASSETS


def report(result):
    def section(title, body):
        if body:
            parts.append("<section><h2>" + escape(title) + "</h2>" + body + "</section>")

    def pre(value):
        if not value:
            return ""
        if not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False, indent=2)
        return "<pre>" + escape(value) + "</pre>"

    status = {"ready": "可用", "review": "建议复核", "needs_material": "暂停交付"}
    label = status[result["review_status"]]
    if result["task"] == "score_only":
        label = "仅评分 · 不改变发布状态"
    parts = ["<header>NEOSEE AI　/　GEO　·　" + label + "</header><h1>" + escape(result["title"]) + "</h1>"]
    if result["delta"] is not None:
        parts.append("<b>同口径分差　%+.1f</b>" % result["delta"])
    if result["quality_flags"] and result["task"] != "score_only":
        labels = {"blocked":"须修复", "not_recommended":"不建议发布", "degraded":"分数下降",
                  "review_delta":"建议核对改写收益", "review_score":"建议复核质量", "review_evidence":"核对证据及复核事项"}
        parts.append("<p>" + " · ".join(labels[v] for v in result["quality_flags"]) + "</p>")
    for field, title in [("hard_blockers", "须处理"), ("review_notes", "复核事项"),
                         ("missing_sources", "待补来源"), ("before_blockers", "原稿问题")]:
        section(title, pre("\n".join(result[field])))
    for key, name in (("score_before", "原稿"), ("score_after", "终稿")):
        sc = result[key]
        if not sc:
            continue
        rows = []
        for row in sc["dimensions"]:
            reason = " · ".join(filter(None, (row["comment"], row["action"], row.get("decline_reason"))))
            rows.append("<div><b>%s　%d</b><meter min=0 max=100 value=%d></meter><p>%s</p><q>%s</q></div>" %
                        (escape(row["name"]), row["score"], row["score"], escape(reason), escape(row["quote"])))
        section(f"{name}　{sc['overall']:.1f} / 100　{sc['grade']}", "".join(rows))
    section("修改说明", "".join(pre(x["from"] + " → " + (x["to"] or "删除") + "\n" + x["reason"]) for x in result["changes"]))
    if result["final_article"] and not result["hard_blockers"]:
        section("终稿正文", '<button onclick="copyArticle(this)">复制正文</button><article id="text">' +
                escape(result["final_article"]) + "</article>")
        section("补充问答", pre(result["faq"]))
        section("结构化数据", pre(result["schema"]))
        section("发布建议", pre(result["guide"]))
        section("资料出处", pre("\n".join(x["title"] + " · " + x["locator"] for x in result["sources"])))
    if result["task"] == "optimize":
        section("原稿", pre(result["original"]))
    footer = "量表 v3.0 · 本文评分反映内容质量，不代表实际引用率。"
    return (ASSETS / "report.html").read_text(encoding="utf-8").replace("<!--REPORT-->", "".join(parts) + "<footer>" + footer + "</footer>")

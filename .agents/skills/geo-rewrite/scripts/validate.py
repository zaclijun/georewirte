import re

from score import digest, gate, score


def check_claims(text, claims, evidence, blockers):
    supported = []
    for claim in claims:
        sentence = claim["claim"].strip()
        if not sentence or sentence not in text:
            raise ValueError("陈述与终稿不一致")
        ref = evidence.get(claim["id"])
        quote = claim["excerpt"].strip()
        if not ref or not quote or quote not in ref["text"] or ref["approved"] is not True:
            blockers.append("陈述缺少有效原文依据：" + sentence)
            continue
        if claim["verified"] is not True:
            blockers.append("陈述范围未确认：" + sentence)
            continue
        supported.append(sentence)
        values = r"(?<![\d.])\d+(?:\.\d+)?%?(?![\d.%])"
        if set(re.findall(values, sentence)) - set(re.findall(values, quote)):
            blockers.append("数值与证据不一致：" + sentence)
    remainder = text
    for phrase in sorted(supported, key=len, reverse=True):
        remainder = remainder.replace(phrase, "", 1)
    remainder = re.sub(r"(?m)^\s*\d+[.)、] ", "", remainder)
    if re.search(r"\d|认证|排名|首家|第一名|唯一|获奖", remainder):
        blockers.append("仍有数字或资质等陈述未关联原文证据")
    if not supported:
        blockers.append("未提供核验通过的陈述")


def evaluate(job, snapshot):
    mode, asset = job["task"], job["asset"]
    if mode not in ("generate", "optimize", "score_only"):
        raise ValueError("未知任务")
    before, after = job.get("original", ""), job.get("final_article", "")
    if mode == "generate" and (before or not job.get("topic", "").strip()):
        raise ValueError("新写需选题且不使用原文分")
    if mode != "generate" and len(re.sub(r"\s", "", before)) < 20:
        raise ValueError("请提供至少 20 个有效字符的原文")
    if mode == "score_only" and any(job.get(k) for k in ("final_article", "after", "changes", "schema", "guide", "faq")):
        raise ValueError("仅评分不能生成改稿或附属模块")
    blockers, notes, missing = (list(job[k]) for k in ("hard_blockers", "review_notes", "missing_sources"))
    if snapshot is not None:
        if snapshot["hash"] != digest({k: v for k, v in snapshot.items() if k != "hash"}):
            raise ValueError("证据快照已变更")
        if job["scope"] != snapshot["scope"] or job["snapshot_hash"] != snapshot["hash"]:
            raise ValueError("证据与项目或版本不符")
        if snapshot["status"] != "matched" or snapshot["missing_pins"]:
            notes.append("未匹配资料或部分指定材料不可用")
    evidence = {x["id"]: x for x in snapshot["items"]} if snapshot else {}
    original_title = job.get("original_title", "")
    first = score(asset, (original_title + "\n" + before).strip(), job["before"]) if before else None
    last = None
    delta = None
    changes = job.get("changes", [])
    if mode != "score_only":
        if not after.strip() or not job["title"].strip():
            raise ValueError("缺少终稿或标题")
        if re.search(r"(?im)^(?:#{1,6}\s*)?(?:FAQ\b|常见问题|免责声明|优化策略|评分报告|以下是|我来分析|Schema\b)|需补充来源|application/ld\+json", after):
            blockers.append("附属信息或过程文字混入正文")
        if job.get("schema") and (asset != "web_geo" or job.get("guide") or job.get("need_schema") is False):
            raise ValueError("Schema 只适用于指定官网页面，不能与发布建议并列")
        if not job.get("schema") and not job.get("guide"):
            raise ValueError("缺少发布建议或官网 Schema")
        if mode == "optimize" and job.get("text_only") is True:
            if snapshot or job.get("claims"):
                raise ValueError("仅文字编辑不能混用证据快照")
            notes.append("仅对原文做文字编辑，未完成事实核验，不可直接发布")
            if re.search(r"\d|认证|排名|首家|第一名|唯一|获奖", job["title"] + after):
                blockers.append("需提供数字或资质等陈述的证明材料")
        else:
            check_claims(job["title"] + "\n" + after, job["claims"], evidence, blockers)
        if job["fact_reviewed"] is not True:
            blockers.append("尚未逐条核验关键事实")
        last = score(asset, job["title"] + "\n" + after, job["after"])
        if first:
            delta = round(last["overall"] - first["overall"], 1)
            if before != after and not changes:
                raise ValueError("缺少改动说明")
            for span in job.get("protected_spans", []):
                if span not in before or span not in after:
                    blockers.append("受保护文本发生变更")
            for x in changes:
                if not (x["from"] or x["to"]) or x["from"] not in before or x["to"] not in after or not x["reason"].strip():
                    raise ValueError("改动说明无法对应原文和终稿")
            for old, new in zip(first["dimensions"], last["dimensions"]):
                if old["score"] > new["score"] and not new.get("decline_reason"):
                    raise ValueError("需解释降分 " + new["name"])
    protected = bool(first and mode == "optimize" and first["overall"] >= 80 and not job.get("before_blockers"))
    if protected and before != after and job.get("light_edit_checked") is not True:
        notes.append("高分原稿须复核原有结构、关键事实和引语是否保留")
    result = dict(is_high_quality=protected, original_title=original_title, task=mode, asset=asset, title=job.get("title") or "文章评分",
                  score_before=first, score_after=last, delta=delta, original=before or None,
                  final_article=after or None, changes=changes, hard_blockers=blockers,
                  missing_sources=missing, review_notes=notes, evidence_map=job.get("claims", []),
                  snapshot_hash=snapshot["hash"] if snapshot else None,
                  sources=[{k: r[k] for k in ("title", "locator", "url")} for r in evidence.values()
                           if any(c["id"] == r["id"] for c in job.get("claims", []))],
                  schema=job.get("schema"), guide=job.get("guide"), faq=job.get("faq"),
                  model=job.get("model"), scope=job.get("scope"), before_blockers=job.get("before_blockers", []))
    result["review_status"], result["quality_flags"] = gate(result)
    return result

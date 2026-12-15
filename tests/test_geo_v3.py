"""Run python3 -m unittest discover -s tests -p test_geo_v3.py from the repo."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / ".agents/skills/geo-rewrite/scripts"
sys.path.insert(0, str(SCRIPTS))
import knowledge
from score import CARDS, grade, score
from validate import evaluate
from render import report

SCOPE = dict(workspace_id="demo", brand_id="a", project_id="p1")
TEXT = "选型前应提供工件尺寸和现场可用空间。请在询价前确认图纸版本。"
ORIG = "选型前请先提供资料。请在询价前确认图纸版本。"


def dims(asset, quote, values=None):
    return [dict(name=name, score=n, quote=quote, comment="抽取 1 段进行测试", action="核对段落")
            for name, n in zip(CARDS[asset]["dimensions"], values or [85]*6)]


def request(asset, task, snap):
    data = dict(task=task, asset=asset, missing_sources=[], hard_blockers=[], review_notes=[])
    if task != "generate":
        data.update(original=ORIG, before=dims(asset, ORIG, [60]*6))
    if task != "score_only":
        data.update(scope=SCOPE, topic="选型", title="准备资料", snapshot_hash=snap["hash"],
                    final_article=TEXT, after=dims(asset, TEXT), guide="标注依据", fact_reviewed=True,
                    claims=[dict(claim=TEXT, id="file:m#1", excerpt=TEXT, verified=True)])
    if task == "optimize":
        data.update(changes=[{"from":ORIG, "to":TEXT, "reason":"明确资料范围"}])
    return data


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "manual.md").write_text(TEXT, encoding="utf-8")
        self.doc = dict(project_id="p1", title="资料", is_active=True, file="manual.md", id="m")
        self.config = dict(scope=SCOPE, public_ids=["file:m"], files=[self.doc])
        self.req = dict(scope=SCOPE, providers=["supplied_files"], terms=["工件"])
        self.snap = knowledge.search(self.config, self.req, self.root)
        self.job = request("web_geo", "optimize", self.snap)

    def test_sample_recalculation(self):
        sc = score("web_geo", ORIG, dims("web_geo", ORIG, [70,80,75,65,72,68]))
        self.assertEqual((sc["overall"], sc["grade"]), (72.1, "B"))
        self.assertEqual([grade(x) for x in [39,40,60,75,90]], list("DCBAS"))

    def test_dimension_integrity(self):
        for key, val in (("name", "结构清晰度"), ("score", 101), ("score", True), ("quote", "缺失")):
            rows = dims("web_geo", ORIG)
            rows[0][key] = val
            with self.assertRaises(ValueError):
                score("web_geo", ORIG, rows)
        self.assertIn("问题界定", CARDS["case_story"]["dimensions"])

    def test_scope_and_permission(self):
        for extra in [dict(brand_id="b"), dict(project_id="p2"), dict(is_active=False)]:
            config = dict(self.config, files=[dict(self.doc, **extra)])
            self.assertEqual(knowledge.search(config, self.req, self.root)["status"], "no_match")
        self.config["public_ids"] = []
        self.assertFalse(knowledge.search(self.config, self.req, self.root)["items"])
        with self.assertRaises(PermissionError):
            knowledge.search(self.config, dict(self.req, scope=dict(SCOPE, brand_id="b")), self.root)

    def test_mock_pagination(self):
        config = dict(self.config, base_url="https://example.invalid", public_ids=["api:m","api:b","api:c"])
        req = dict(self.req, providers=["brand_facts"])
        row = dict(self.doc, content=TEXT)
        pages = [[dict(row,id="b",project_id="bad")],[row,dict(row,id="c")]]
        def response(req, **kw):
            import io
            page = int(knowledge.url.parse_qs(knowledge.url.urlsplit(req.full_url).query)["page"][0])
            return io.BytesIO(json.dumps(dict(code=0, data=dict(items=pages[page-1], page=page,total=3))).encode())
        with patch("knowledge.http.build_opener") as opener:
            opener.return_value.open.side_effect = response
            snap = knowledge.search(config, req, self.root)
            self.assertEqual(opener.return_value.open.call_count, 2)
            self.assertEqual(len(snap["items"]), 1)
            self.assertNotEqual(snap["items"][0]["document"], "api:b")

    def test_snapshot(self):
        snap = copy.deepcopy(self.snap)
        snap["items"][0]["text"] = "changed"
        with self.assertRaises(ValueError):
            evaluate(self.job, snap)
        with self.assertRaises(ValueError):
            evaluate(dict(self.job, scope=dict(SCOPE, brand_id="b")), self.snap)

    def test_no_evidence(self):
        for change in [dict(id="x"), dict(excerpt="凭空编造"), dict(verified=False)]:
            job = dict(self.job, claims=[dict(self.job["claims"][0], **change)])
            self.assertEqual(evaluate(job, self.snap)["review_status"], "needs_material")

    def test_blockers(self):
        for extra in [dict(protected_spans=["请先提供资料"]), dict(fact_reviewed=False),
                      dict(final_article=TEXT+" 增长40%"), dict(final_article=TEXT+"\n## FAQ")]:
            result = evaluate(dict(self.job, **extra), self.snap)
            self.assertIn("blocked", result["quality_flags"])
            self.assertNotIn("复制正文", report(result))

    def test_decline(self):
        self.job["after"] = dims("web_geo", TEXT, [50]*6)
        with self.assertRaises(ValueError):
            evaluate(self.job, self.snap)
        for row in self.job["after"]:
            row["decline_reason"] = "失去信息"
        self.assertIn("not_recommended", evaluate(self.job, self.snap)["quality_flags"])

    def test_html_escape(self):
        html = report(evaluate(dict(self.job, title="<script>alert('x')</script>"), self.snap))
        self.assertNotIn("<script>alert", html)
        self.assertNotIn("file:m", html)

    def test_no_rewrite(self):
        with self.assertRaises(ValueError):
            evaluate(dict(self.job, task="score_only"), self.snap)

    def test_protection(self):
        self.job["before"] = dims("web_geo", ORIG, [80]*6)
        result = evaluate(self.job, self.snap)
        self.assertTrue(result["is_high_quality"])
        self.assertEqual(result["review_status"], "review")
        self.job["light_edit_checked"] = True
        self.assertEqual(evaluate(self.job, self.snap)["review_status"], "ready")

    def test_no_lookup(self):
        job = dict(self.job, text_only=True, claims=[])
        self.assertEqual(evaluate(job, None)["review_status"], "review")
        self.assertEqual(evaluate(self.job, None)["review_status"], "needs_material")

    def test_nonweb_schema(self):
        job = request("case_story", "generate", self.snap)
        job["schema"] = {"@type":"Article"}
        del job["guide"]
        with self.assertRaises(ValueError):
            evaluate(job, self.snap)


def example(asset, task):
    def run(self):
        job = request(asset, task, self.snap)
        out = self.root / "result"
        args = [sys.executable, str(SCRIPTS / "geo.py"), "finish", str(self.root / "job.json"), str(out)]
        if task != "score_only":
            args.extend(["--snapshot", str(self.root / "snap.json")])
        for name, data in [("job",job), ("snap",self.snap)]:
            (self.root / (name+".json")).write_text(json.dumps(data), encoding="utf-8")
        subprocess.run(args, check=True, capture_output=True)
        r = json.loads((out / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(r["score_before"] is None, task == "generate")
        self.assertEqual(r["score_after"] is None, task == "score_only")
        self.assertEqual(r["delta"], 25 if task == "optimize" else None)
        self.assertEqual((out / "article.md").exists(), task != "score_only")
        self.assertEqual(r["review_status"], "review" if task == "score_only" else "ready")
        self.assertNotIn("<!--REPORT-->", (out/"report.html").read_text(encoding="utf-8"))
    return run


for asset in CARDS:
    if asset != "xhs_legacy":
        for task in ("score_only","generate","optimize"):
            setattr(Workflow, f"test_{asset}_{task}", example(asset, task))

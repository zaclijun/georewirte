"""Read-only search of one operator-approved project. No automatic source fallback."""
import json
import os
import re
import urllib.parse as url
import urllib.request as http
from pathlib import Path

from score import digest


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("不跟随知识库重定向")


def fetch(config, term):
    base = config["base_url"].rstrip("/")
    u = url.urlsplit(base)
    if (u.username is not None or u.password is not None or u.query or u.fragment or
            not u.hostname or not (u.scheme == "https" or
            (u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1", "::1")))):
        raise ValueError("知识库地址需使用 HTTPS 或本机回环地址")
    project = config["scope"]["project_id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", project):
        raise ValueError("无效项目")
    endpoint = base + "/api/projects/" + project + "/brand-facts?"
    token = os.environ.get("GEO_BRANDFACT_TOKEN")
    headers = {"Authorization": "Bearer " + token} if token else {}
    client = http.build_opener(NoRedirect())
    seen = 0
    for page in range(1, 101):
        query = url.urlencode(dict(is_active="true", keyword=term, page=page, page_size=50))
        with client.open(http.Request(endpoint + query, headers=headers), timeout=12) as response:
            payload = json.loads(response.read(4_000_000))
        if payload["code"] != 0:
            raise ValueError("品牌事实服务未成功返回")
        data = payload["data"]
        if data["page"] != page:
            raise ValueError("知识库分页不一致")
        rows = data["items"]
        for row in rows:
            yield row
        seen += len(rows)
        if seen >= data["total"]:
            return
        if not rows:
            break
    raise ValueError("知识库分页不完整，请缩小查询范围")


def search(config, request, root):
    scope = config["scope"]
    if request["scope"] != scope or not all(scope.get(k) for k in ("project_id", "workspace_id", "brand_id")):
        raise PermissionError("工作区或品牌不匹配")
    terms = list(dict.fromkeys(t.strip().lower() for t in request["terms"] if t.strip()))
    if not terms or len(terms) > 12:
        raise ValueError("需要 1–12 个检索词")
    pinned = set(request.get("pinned_ids", []))
    sources = request["providers"]
    if not sources or not set(sources) <= {"supplied_files", "brand_facts"}:
        raise ValueError("资料来源未指定或不支持")
    rows = []
    if "supplied_files" in sources:
        for f in config["files"]:
            if f["project_id"] != scope["project_id"] or f.get("is_active") is not True:
                continue
            if any(k in f and f[k] != v for k, v in scope.items()):
                continue
            path = (root / f["file"]).resolve()
            if root not in path.parents or path.suffix.lower() not in (".txt", ".md"):
                raise ValueError("资料需位于指定目录且为 UTF-8 文本")
            rows.append(("file", dict(f, content=path.read_text(encoding="utf-8"))))
    if "brand_facts" in sources:
        for term in ([""] if any(x.startswith("api:") for x in pinned) else terms):
            rows.extend(("api", f) for f in fetch(config, term))
    found = {}
    for prefix, f in rows:
        if f.get("project_id") != scope["project_id"] or f.get("is_active") is not True:
            continue
        if any(k in f and f[k] != v for k, v in scope.items()):
            continue
        doc = prefix + ":" + str(f["id"])
        if doc not in config.get("public_ids", []):
            continue
        title = f["title"]
        for i, paragraph in enumerate(re.split(r"\n\s*\n", f["content"]), 1):
            if not paragraph.strip():
                continue
            matches = [t for t in terms if t in (title + "\n" + paragraph).lower()]
            if not matches and doc not in pinned:
                continue
            eid = doc + "#" + str(i)
            item = dict(id=eid, document=doc, title=title, locator="段落 " + str(i),
                        version=f.get("updated_at") or digest(f["content"]), text=paragraph.strip(),
                        url=f.get("source_url"), matched=matches, approved=True)
            if eid in found and found[eid] != item:
                raise ValueError("同一资料存在版本冲突，请重检")
            found[eid] = item
    ordered = sorted(found.values(), key=lambda r: (r["document"] not in pinned, -len(r["matched"]), r["id"]))
    selected, seen = [], set()
    for row in ordered:
        key = re.sub(r"\s+", "", row["text"])
        if key not in seen or row["document"] in pinned:
            selected.append(row)
            seen.add(key)
    missing = sorted(pinned - {r["document"] for r in selected})
    snapshot = dict(scope=scope, items=selected, missing_pins=missing,
                    status="matched" if selected else "no_match")
    return {**snapshot, "hash": digest(snapshot)}

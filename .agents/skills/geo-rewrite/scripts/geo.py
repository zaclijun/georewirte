"""CLI for the agent. Inputs and internal outputs stay in a private task directory."""
import argparse
import json
import os
import sys
import urllib.error
from pathlib import Path

from knowledge import search
from render import report
from score import score
from validate import evaluate


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, obj):
    with path.open("x", encoding="utf-8") as output:
        output.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    lookup = sub.add_parser("search")
    lookup.add_argument("config", type=Path)
    lookup.add_argument("request", type=Path)
    lookup.add_argument("snapshot", type=Path)
    rate = sub.add_parser("score")
    rate.add_argument("assessment", type=Path)
    finish = sub.add_parser("finish")
    finish.add_argument("job", type=Path)
    finish.add_argument("directory", type=Path)
    finish.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    if args.command == "search":
        data = search(read(args.config), read(args.request), args.config.resolve().parent)
        save(args.snapshot, data)
        print(data["status"], len(data["items"]), data["hash"])
    elif args.command == "score":
        a = read(args.assessment)
        print(json.dumps(score(a["asset"], a["text"], a["dimensions"]), ensure_ascii=False))
    else:
        result = evaluate(read(args.job), read(args.snapshot) if args.snapshot else None)
        out = args.directory
        html = report(result)
        out.mkdir(mode=0o700, parents=True, exist_ok=False)
        save(out / "result.json", result)
        (out / "report.html").write_text(html, encoding="utf-8")
        if result["final_article"] and not result["hard_blockers"]:
            (out / "article.md").write_text(result["final_article"], encoding="utf-8")
        print(result["review_status"], *result["quality_flags"])


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as exc:
        sys.exit("access_denied" if exc.code in (401, 403) else "unavailable")
    except PermissionError:
        sys.exit("access_denied")
    except OSError as exc:
        sys.exit("unavailable: " + type(exc).__name__)
    except (TypeError, ValueError, KeyError, AttributeError) as exc:
        sys.exit("invalid_input: " + str(exc))

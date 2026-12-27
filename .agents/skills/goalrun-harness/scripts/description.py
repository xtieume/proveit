"""Check the rendered change description, without executing submitted content."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

TITLES = (
    "Scope", "Summary", "Background and purpose", "Changes by component",
    "Related issues", "Feature and revision", "Verification", "Acceptance criteria",
    "Verification evidence", "Human review required", "Screenshots and Evidence",
    "Implementation decisions", "Review focus", "Rollout and recovery", "Checklist",
)


def errors(body):
    filled = {}
    fence = current = None
    for line in re.sub(r"<!--.*?(?:-->|\Z)", "", body, flags=re.S).splitlines():
        if fence:
            if re.fullmatch(r" {0,3}" + fence[0] + "{" + str(len(fence)) + r",}\s*", line):
                fence = None
            continue
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if marker:
            fence = marker[1]
            continue
        if line.startswith("## "):
            current = line[3:].strip()
            if current in filled:
                return ["Duplicate heading: " + current]
            filled[current] = False
            continue
        line = line.strip()
        if not current or re.match(r"^(?:#|[-*] \[ \]|\| (?:Component or path|Environment|Requirement) \|)", line):
            continue
        value = line.strip("| -*_:.\t")
        if not any(c.isalnum() for c in value) or line.endswith(":"):
            continue
        if value.lower() in ("n/a", "na", "tbd", "todo", "none", "nothing", "not applicable"):
            continue
        filled[current] = True
    if tuple(filled) != TITLES:
        missing = [name for name in TITLES if name not in filled]
        return ["Expected 15 headings in template order. Missing: " + ", ".join(missing)]
    return ["Empty: " + key for key, ok in filled.items() if not ok]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path)
    args = parser.parse_args()
    if args.file:
        body = args.file.read_text(encoding="utf8")
    elif os.getenv("GITHUB_EVENT_PATH"):
        body = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())["pull_request"]["body"]
    else:
        if os.getenv("CI_MERGE_REQUEST_DESCRIPTION_IS_TRUNCATED") == "true":
            parser.error("GitLab truncated the description. Shorten it and rerun.")
        body = os.getenv("CI_MERGE_REQUEST_DESCRIPTION")
    problems = errors(body or "")
    for issue in problems:
        print(issue, file=sys.stderr)
    sys.exit(int(bool(problems)))

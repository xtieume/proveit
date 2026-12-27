"""Discover source instructions, ignoring generated mirrors and symlinks."""
import re


def catalog(root, changes, local, digest):
    result = {}
    for kind, pattern, name, fallback in (
        ("rules", "*.md", "verification.md", """---
description: Evidence and review requirements for each feature.
---
Link each change to a feature and revision. Run its required checks, keep
failure evidence and verify the restored result. Do not waive missing checks.
"""),
        ("skills", "*/SKILL.md", "verify-feature/SKILL.md", """---
name: verify-feature
description: Use when checking a feature before delivery.
---
Read the feature record and its linked spec. Follow the rules listed in the
project index. Run required checks, then scripts/harness verify with a prepared
adapter. Report the tested revision, observed outcomes and unverified cases.
""")):
        entries = {}
        for host in (".claude", ".agents"):
            directory = root / host / kind
            if directory.is_symlink() or directory.parent.is_symlink():
                continue
            for path in sorted(directory.glob(pattern)):
                if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
                    continue
                key = path.parent.name if kind == "skills" else path.stem
                entries.setdefault(key, (path, path.read_bytes()))
        if not entries:
            path = local(root, ".agents/"+kind+"/"+name)
            changes[path] = fallback.encode()
            entries[path.parent.name if kind == "skills" else path.stem] = (path, changes[path])
        result[kind] = {}
        for key, (path, raw) in entries.items():
            front = raw.decode("utf8").partition("\n---\n")[0]
            description = re.search(r"^description: (.+)$", front, re.M)
            patterns = re.findall(r"""^  - ["']?([^"'\n]+)["']?$""", front.partition("paths:")[2], re.M)
            result[kind][key] = {"path":path.relative_to(root).as_posix(),
                                 "description":description[1] if description else key,
                                 "paths":patterns, "sha256":digest(raw)}
    return result

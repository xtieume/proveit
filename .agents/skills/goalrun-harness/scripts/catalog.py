"""Discover project instructions and fill missing lifecycle roles."""
import json
from pathlib import Path
import re
import runpy


def sources(root, kind, pattern):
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
    return entries


def defaults(rules, stages):
    result = {"rules": {}, "skills": {}}
    for key, (title, text) in rules.items():
        result["rules"][key] = f"---\ndescription: {title}\n---\n# {title}\n\n{text}\n"
    for key, trigger, action, output, failure in stages:
        steps = "\n".join(f"{number}. {sentence}" for number, sentence in
                          enumerate(re.split(r"(?<=\.) (?=[A-Z])", action), 1))
        if key in ("define-feature", "implement-feature", "verify-feature"):
            steps = action
        result["skills"][key] = (
            f"---\nname: {key}\ndescription: {trigger}.\n---\n# {trigger}\n\n"
            "## Inputs\n\nRead .harness/workflow.md, applicable project rules and the current request. "
            "For existing features read feature.json and its linked spec. Use .harness/profile.json "
            "for module checks and provider policy.\n\n"
            f"## Procedure\n\n{steps}\n\n## Handoff\n\n{output}\n\n## On failure\n\n{failure}\n")
    return result


def implementation(root, profile, mapping, local, changes):
    """Keep the shared workflow intact. Render only the project-specific slots."""
    import shlex
    template = local(root, ".harness/tools/implement-feature.md.tmpl")
    raw = changes[template] if template in changes else template.read_bytes()
    adapter = local(root, ".harness/verify.sh")
    script = changes[adapter] if adapter in changes else adapter.read_bytes()
    settings = [f"Base branch: {profile.get('branches', {}).get('base', 'main')}. Provider: {mapping['platform']}."]
    for module in mapping["modules"]:
        settings.append(f"- {module['language']} in {module['cwd']} ({module['manifest']})")
    for name, check in profile.get("checks", {}).items():
        settings.append(f"- {name} in {check.get('cwd', '.')}: {shlex.join(check.get('argv', []))}")
    if not profile.get("checks"):
        settings.append("- No checks configured. Bind real tests before reporting verification.")
    notes = local(root, ".harness/implementation.md")
    if notes.is_file():
        settings.extend(["", notes.read_text(encoding="utf8").strip()])
    provider = []
    if mapping["platform"] in ("github", "both"):
        provider.append("- GitHub: gh pr list --head BRANCH, gh pr create --base BASE --head BRANCH --title TITLE --body-file BODY.md, gh pr checks --watch.")
    if mapping["platform"] in ("gitlab", "both"):
        provider.append('- GitLab: glab mr list --source-branch BRANCH, glab mr create --target-branch BASE --source-branch BRANCH --title TITLE --description "$(cat BODY.md)", glab ci status.')
    text = raw.decode("utf8")
    if not (profile.get("verification", {}).get("adapter") == ".harness/verify.sh"
            and b"GOALRUN_TOKEN" in script and b"GOALRUN_RUN" in script):
        text = re.sub(r"<!-- default:start -->.*?<!-- default:end -->",
                      "Use the selected verifier's initialization and ownership rules.", text, flags=re.S)
        text = re.sub(r"<!-- proof:start -->.*?<!-- proof:end -->",
                      "Run ./scripts/harness verify and require current evidence from the selected adapter.", text, flags=re.S)
    parts = {"PROJECT": "\n".join(settings), "PROVIDER": "\n".join(provider)}
    return re.sub(r"{{(PROJECT|PROVIDER)}}", lambda m: parts[m[1]], text)


def catalog(root, changes, local, digest, old, mapping):
    sync_agents = runpy.run_path(str(Path(__file__).with_name("sync_agents.py")))["sync_agents"]
    definitions = runpy.run_path(str(Path(__file__).with_name("lifecycle.py")))
    stages = definitions["STAGES"]
    templates = defaults(definitions["RULES"], stages)
    config = local(root, ".harness/bindings.json")
    bindings = json.loads(config.read_bytes()) if config.exists() else {}
    if not isinstance(bindings, dict) or bindings.keys() - templates.keys():
        raise ValueError("bindings.json accepts only skills and rules")
    if not config.exists() and old.get("bindings"):
        raise ValueError("restore missing .harness/bindings.json")
    result = {"bindings": bindings, "workflow": {}, "scaffolds": {}}
    lines = ["# Project workflow", "", "Use the current feature revision and matching path rules. "
             "Check profile commands in their declared module before running them. "
             "Fixes return to verification and review. Release requires separate authorization. "
             "Run maintenance whenever project inputs change.", "",
             f"Provider: {mapping['platform']}. See [profile](profile.json).", "", "## Modules", ""]
    for module in mapping["modules"]:
        lines.append(f"- {module['language']} in `{module['cwd']}` via `{module['manifest']}`")
    if not mapping["modules"]:
        lines.append("No module detected. Configure a runner before claiming verification.")
    profile_path = local(root, ".harness/profile.json")
    profile = json.loads(changes[profile_path] if profile_path in changes else profile_path.read_bytes())
    templates["skills"]["implement-feature"] = implementation(root, profile, mapping, local, changes)
    lines.extend(["", "## Check plan", "", "Preview a configured stage with "
                  "`python3 -I .harness/tools/gates.py STAGE --plan`. Run each applicable check "
                  "from its declared working directory. A plan alone is not evidence.", ""])
    for stage, checks in sorted(profile.get("gates", {}).items()):
        lines.append(f"- `{stage}` — " + ", ".join(f"`{name}`" for name in checks))
    lines.append(f"- `verify` — `{profile.get('verification', {}).get('adapter', 'configure adapter before verification')}`")
    for kind, pattern in (("rules", "*.md"), ("skills", "*/SKILL.md")):
        entries = sources(root, kind, pattern)
        overrides = bindings.get(kind, {})
        if kind == "skills" and isinstance(overrides, dict):
            overrides = dict(overrides)
            legacy = "create-feature"
            role = "define-feature"
            if legacy in overrides:
                if role in overrides and overrides[role] != overrides[legacy]:
                    raise ValueError("conflicting feature specification bindings")
                overrides[role] = overrides.pop(legacy)
            if legacy in entries and legacy not in overrides.values():
                path, raw = entries[legacy]
                rel = path.relative_to(root).as_posix()
                if old.get("scaffolds", {}).get(rel) == digest(raw):
                    # Only retire an unchanged generated source, never authored material.
                    del entries[legacy]
                    changes[path] = None
                elif role not in entries:
                    overrides.setdefault(role, legacy)
        if not isinstance(overrides, dict) or overrides.keys() - templates[kind].keys():
            raise ValueError(f"unknown {kind} role in bindings.json")
        host = ".claude" if any(p.relative_to(root).parts[0] == ".claude" for p, _ in entries.values()) else ".agents"
        routes = result["workflow"][kind] = {}
        lines.extend(["", "## " + kind.title(), ""])
        for role, text in templates[kind].items():
            key = overrides.get(role, role)
            if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", key):
                raise ValueError(f"invalid binding for {role}")
            if key not in entries:
                if key != role or key in old.get(kind, {}):
                    raise ValueError(f"restore missing {kind} source: {key}")
                name = key + (".md" if kind == "rules" else "/SKILL.md")
                path = local(root, f"{host}/{kind}/{name}")
                if path.exists():
                    raise ValueError(f"occupied instruction path: {path}")
                entries[key] = (path, text.encode())
                changes[path] = text.encode()
            path, raw = entries[key]
            rel = path.relative_to(root).as_posix()
            if not raw.strip():
                raise ValueError(f"empty {kind} source: {key}")
            if key == role and (path in changes or digest(raw) == old.get("scaffolds", {}).get(rel)):
                if raw != text.encode():
                    changes[path] = raw = text.encode()
                    entries[key] = (path, raw)
                result["scaffolds"][rel] = digest(raw)
            routes[role] = key
            lines.append(f"- {role} · [{key}](../{rel})")
        extra = sorted(set(entries) - set(routes.values()))
        if extra:
            lines.extend(["", "Additional project instructions (apply by scope)", ""])
            for key in extra:
                rel = entries[key][0].relative_to(root).as_posix()
                lines.append(f"- [{key}](../{rel})")
        # Project-owned instructions get a bounded handoff. Generated
        # defaults are refreshed as whole files while their hashes match.
        custom = {k: pair for k, pair in entries.items()
                  if pair[0].relative_to(root).as_posix() not in result["scaffolds"]}
        sync_agents(root, kind, custom, routes, profile, mapping, old, result, changes, digest)
        entries.update(custom)
        result[kind] = {}
        for key, (path, raw) in entries.items():
            front = raw.decode("utf8").partition("\n---\n")[0]
            description = re.search(r"^description: (.+)$", front, re.M)
            patterns = re.findall(r"""^  - ["']?([^"'\n]+)["']?$""", front.partition("paths:")[2], re.M)
            result[kind][key] = {"path": path.relative_to(root).as_posix(),
                                 "description": description[1] if description else key,
                                 "paths": patterns, "sha256": digest(raw)}
    lines.extend(["", "## Stage contracts", "",
                  "For feature requests start with implement-feature. Follow the bound sources above.",
                  "Project approval and publication rules take precedence.", ""])
    lines.extend(f"- {role}: {key}" for role, key in result["workflow"]["skills"].items())
    lines.extend(["", definitions["DELIVERY"], ""])
    lines.extend(["", "## Review policy", "",
                  "Use `code-review-expert` when available, alongside any required project reviewer. "
                  "If unavailable, use the checklist below and identify the actual review method. "
                  "Never substitute a local checklist for mandatory independent approval.",
                  "", next(action for role, _, action, _, _ in stages if role == "review-code")])
    for role, trigger, action, output, failure in stages:
        name = result["workflow"]["skills"][role]
        source = result["skills"][name]["path"]
        lines.extend(["", f"### {role} · {trigger}", "", f"Follow [{name}](../{source})."])
        if source in result["scaffolds"]:
            lines.extend(["", f"Deliver: {output}", "", failure])
    guide = local(root, ".harness/workflow.md")
    raw = ("\n".join(lines) + "\n").encode()
    if not guide.exists() or guide.read_bytes() != raw:
        if guide.exists() and digest(guide.read_bytes()) != old.get("workflow_sha256"):
            raise ValueError("preserve and reconcile manual workflow.md edits")
        changes[guide] = raw
    result["workflow_sha256"] = digest(raw)
    return result

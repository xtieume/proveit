"""Defaults and structural checks for opt-in project profiles."""
import json
import re
import hashlib
from pathlib import Path

DEFAULTS = {
    "goalrun": {"scripts_sha256": "5a3a9c960444000385b6e97cc498ae01839d361ad7cf7594b2a90a45ad0182b3", "version": "2.1.5", "repo": "https://github.com/xtieume/proveit.git", "path": ".agents/skills/goalrun", "commit": "ca0ec8afe68bfb38621d7c9f67e61c217d7c34c0", "plugin_glob": ".codex/plugins/cache/*/proveit/{version}/.agents/skills/goalrun/scripts/goalrun.py"},
    "code_review_expert": {"repo": "https://github.com/sanyuan0704/sanyuan-skills.git", "path": "skills/code-review-expert", "commit": "08b6572ef108f22d4e8a3ecf9182a4bbef097744", "version": "08b6572ef108f22d4e8a3ecf9182a4bbef097744"},
    "schema": 2, "discovery": "auto",
    "project": {"name": "", "components": []},
    "branches": {"base": "main", "protected": ["main"]},
    "product_paths": [],
    "specs": {"dir": "docs/specs", "template": "docs/specs/_template.md", "registry": ".harness/features"},
    "cases": {"dimensions": ["State", "Input", "Display", "Integration"], "categories": ["Positive", "Negative", "Boundary"]},
    "tests": {"roots": ["tests"]},
    "checks": {},
    "verification": {"adapter": ".harness/verify.sh"},
    "evidence": {"required": ["revision", "command", "result"]},
    "review": {"required": True},
    "gates": {},
    "ci_areas": {"always": [".harness/**", "scripts/harness", ".github/workflows/**", ".gitlab-ci.yml"]},
    "ci": {"platform": "auto", "systems": []},
    "release": {},
    "guard": {"protected_files": [".harness/profile.json", "scripts/harness"]},
    "entry_limits": {},
    "skill_lint": {"enabled": False},
    "dependencies": {},
    "automation": {"sync_before_delivery": True}
}


def shape(value):
    if isinstance(value, dict):
        return {"type": "object", "required": list(value), "properties": {k:shape(v) for k,v in value.items()}}
    if isinstance(value, list):
        return {"type":"array", "items":{"type":"string"}}
    return {"type": {str:"string", bool:"boolean", int:"integer"}[type(value)]}


def schema():
    result = shape(DEFAULTS)
    result["properties"]["schema"]["const"] = 2
    check = shape({"argv": [], "cwd": ".", "timeout": 300})
    check["properties"]["timeout"]["minimum"] = 1
    check["properties"]["argv"]["minItems"] = 1
    result["properties"]["checks"]["additionalProperties"] = check
    for key in ("dependencies", "ci_areas", "gates"):
        result["properties"][key]["additionalProperties"] = shape([])
    return result


def validate(value, rule, label):
    kind = rule["type"]
    if type(value) is not dict(object=dict, array=list, string=str, integer=int, boolean=bool)[kind]:
        raise ValueError(f"{label}: expected {kind}")
    if "const" in rule and value != rule["const"]:
        raise ValueError(f"{label}: expected {rule['const']}")
    if kind == "object":
        for key in rule.get("required", []):
            if key not in value:
                raise ValueError(f"{label}: missing {key}")
        for key, child in value.items():
            sub = rule.get("properties", {}).get(key, rule.get("additionalProperties"))
            if sub:
                validate(child, sub, label+"."+key)
    if kind == "array":
        if len(value) < rule.get("minItems", 0):
            raise ValueError(f"{label}: too few entries")
        for item in value:
            validate(item, rule["items"], label)
    if kind == "integer" and value < rule.get("minimum", 0):
        raise ValueError(f"{label}: below minimum")


def prepare(profile, platform, modules, old):
    if profile.get("schema") not in (1, 2):
        raise ValueError("unsupported profile schema")
    if profile["schema"] == 1:
        profile = {**DEFAULTS, **profile, "schema": 2}
    for name in ("goalrun", "code_review_expert"):
        pin = profile.setdefault(name, DEFAULTS[name].copy())
        if name == "code_review_expert" and isinstance(pin, dict):
            pin.setdefault("version", pin.get("commit"))
    if isinstance(profile["goalrun"], dict) and profile["goalrun"].get("commit") == DEFAULTS["goalrun"]["commit"]:
        profile["goalrun"].setdefault("scripts_sha256", DEFAULTS["goalrun"]["scripts_sha256"])
    validate(profile, schema(), "profile")
    for name in ("goalrun", "code_review_expert"):
        pin = profile[name]
        path = Path(pin["path"])
        if (not re.fullmatch("[0-9a-f]{40}", pin["commit"]) or not pin["version"].strip()
                or not pin["repo"].strip() or path.is_absolute() or ".." in path.parts or not path.parts):
            raise ValueError(f"invalid {name} dependency pin")
    if profile["ci"]["platform"] in ("auto", old.get("platform")):
        profile["ci"]["platform"] = platform
    if profile["ci"]["platform"] != platform:
        raise ValueError("profile CI platform differs from installed provider")
    if profile["specs"] != DEFAULTS["specs"]:
        raise ValueError("unsupported spec layout")
    if not profile["project"]["components"]:
        profile["project"]["components"] = sorted({m["cwd"] for m in modules})
    checks = profile["checks"]
    # Track the test selection independently of who owns each command.
    previous = old.get("generated_test_gate", list(old.get("generated_checks", {})))
    generated_test_gate = None
    if previous and profile["gates"].get("test") == previous:
        profile["gates"].pop("test")
    if "test" not in profile["gates"] and checks:
        selected = [name for name in checks if any(name.startswith(m["cwd"]+"/"+m["manifest"]+":") for m in modules)]
        if selected:
            generated_test_gate = sorted(selected)
            profile["gates"]["test"] = generated_test_gate
    for stage, names in profile["gates"].items():
        if not names or set(names) - checks.keys():
            raise ValueError(f"{stage}: empty or unknown checks")
    for stage in profile["release"].values():
        if stage not in profile["gates"]:
            raise ValueError(f"unknown release stage {stage}")
    areas = profile["ci_areas"]
    for key, targets in profile["dependencies"].items():
        if key not in areas or set(targets)-areas.keys():
            raise ValueError(f"unknown dependency {key}")
    for name, check in checks.items():
        if set(check.get("areas", []))-areas.keys():
            raise ValueError(f"{name}: unknown area")
    return profile, generated_test_gate


def verify_checkout(name, checkout):
    """Check a local dependency without executing its code or fetching a remote."""
    import subprocess
    pin = json.loads(Path(".harness/profile.json").read_bytes())[name]
    root = Path(checkout).resolve(strict=True)

    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()

    folder = (root / pin["path"]).resolve(strict=True)
    if (not folder.is_relative_to(root) or not (folder / "SKILL.md").is_file()
            or git("rev-parse", "HEAD") != pin["commit"]
            or git("status", "--porcelain", "--untracked-files=all", "--", pin["path"])):
        raise ValueError(f"{name}: expected clean checkout at {pin['commit']}")
    if name == "goalrun":
        manifest = json.loads(git("show", "HEAD:.claude-plugin/plugin.json"))
        if manifest["version"] != pin["version"]:
            raise ValueError("goalrun: inconsistent version and commit")
    return folder


def check_engine(filename):
    pin = json.loads(Path(".harness/profile.json").read_bytes())["goalrun"]
    engine = Path(filename).resolve(strict=True)
    digest = hashlib.sha256()
    for script in sorted(engine.parent.glob("*.py")):
        digest.update(script.name.encode() + b"\0" + script.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    if engine.name != "goalrun.py" or digest.hexdigest() != pin["scripts_sha256"]:
        raise SystemExit("Goalrun source differs from pinned scripts")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("name", choices=("goalrun", "code_review_expert", "engine"))
    parser.add_argument("checkout")
    args = parser.parse_args()
    if args.name == "engine":
        check_engine(args.checkout)
    else:
        print(verify_checkout(args.name, args.checkout))

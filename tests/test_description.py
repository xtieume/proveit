import importlib.util
from pathlib import Path
import unittest
import json
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("description", ROOT / ".agents/skills/goalrun-harness/scripts/description.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class Description(unittest.TestCase):
    def test_shared_scope(self):
        self.assertTrue(check.covers("docs/file.md", "docs/*"))
        for pattern in ("docs/*", "docs/", "docs/*.md"):
            self.assertFalse(check.covers("docs/specs/id/file.md", pattern))
        self.assertTrue(check.covers("docs/specs/id/file.md", "docs/**"))
        self.assertTrue(check.covers("docs/file.md", "docs/**/*.md"))

    def test_sections(self):
        template = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text()
        self.assertEqual(len(check.errors(template)), 15)
        parts = ["## " + title + "\nN/A — no affected service.\n" for title in check.TITLES]
        self.assertFalse(check.errors("".join(parts)))
        for n in range(15):
            self.assertTrue(check.errors("".join(parts[:n]+parts[n+1:])))
        for blank in ("<!-- details -->", "N/A", "TBD", "- [ ] unchecked", "| | |", "Nothing"):
            self.assertTrue(check.errors("## Scope\n"+blank+"\n"+"".join(parts[1:])))
        self.assertTrue(check.errors("".join(parts+parts[:1])))
        self.assertTrue(check.errors("~~~\n"+"".join(parts)+"~~~"))


class FeatureRefs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        for n in (1, 2):
            key = f"F-000{n}"
            record = self.root / ".harness/features" / key / "feature.json"
            record.parent.mkdir(parents=True)
            path = f"docs/specs/{key}/spec.md"
            spec = self.root / path
            spec.parent.mkdir(parents=True)
            spec.write_text(f"---\nid: {key}\nrevision: 3\n---\n")
            record.write_text(json.dumps(dict(id=key, spec=path, revision=3, allowed_paths=[f"{n}/**"])))
            (self.root / str(n)).mkdir()
            (self.root / str(n) / "a").write_text("old")
        self.commit()
        self.base = self.git("rev-parse", "HEAD")
        self.git("mv", "1/a", "2/b")
        self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=x@example.org",
                                        "-c", "commit.gpgsign=false", *args], cwd=self.root, text=True).strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "test")

    def invoke(self, ref, ok=False, provider=""):
        body = "".join("## " + title + "\n" + (ref if title == "Feature and revision" else "Checked.") +
                       "\n" for title in check.TITLES)
        file = self.root / "body"
        file.write_text(body)
        env = dict(os.environ)
        env.pop("GITHUB_EVENT_PATH", None)
        args = [file, "--base", self.base]
        if provider == "github":
            file.write_text(json.dumps({"pull_request": {"base": {"sha": self.base}, "body": body}}))
            env["GITHUB_EVENT_PATH"] = str(file)
            args = []
        elif provider == "gitlab":
            env.update(CI_MERGE_REQUEST_DESCRIPTION=body, CI_MERGE_REQUEST_DIFF_BASE_SHA=self.base,
                       CI_MERGE_REQUEST_DESCRIPTION_IS_TRUNCATED="false")
            args = []
        proc = subprocess.run([sys.executable, "-I", spec.origin, *args], cwd=self.root, env=env,
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0 if ok else 1, proc.stderr)

    def test_union_and_providers(self):
        for platform in ("", "github", "gitlab"):
            self.invoke("- F-0001 r3\n- F-0002 r3", True, platform)
            self.invoke("F-0002 r3", False, platform)

    def test_bad_refs(self):
        for ref in ("<!-- F-0001 r3 -->", "Example: F-0001 r3", "`F-0001 r3`",
                    "~~~\nF-0001 r3\n~~~", "F-0001 r2", "F-0003 r3"):
            self.invoke(ref + "\nF-0002 r3")
        path = self.root / "docs/specs/F-0001/spec.md"
        path.write_text("---\nid: F-0001\nrevision: 4\n---\n")
        self.invoke("F-0001 r3\nF-0002 r3")


if __name__ == "__main__":
    unittest.main()

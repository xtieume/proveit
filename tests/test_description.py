import importlib.util
from pathlib import Path
import unittest
import json
import runpy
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
        for blank in ("<!-- details -->", "N/A", "TBD", "- [ ] unchecked", "| | |", "Nothing", "[ref]: https://example.org"):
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
        self.head = self.git("rev-parse", "HEAD")
        self.git("commit", "--allow-empty", "-qm", "synthetic merge")

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=x@example.org",
                                        "-c", "commit.gpgsign=false", *args], cwd=self.root, text=True).strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "test", "-m", "Feature: F-0001 r3\nFeature: F-0002 r3")

    def invoke(self, ref, ok=False, provider="", review="Checked.", target=""):
        body = "".join("## " + title + "\n" + (ref if title == "Feature and revision" else review if title == "Human review required" else "Checked.") +
                       "\n" for title in check.TITLES)
        file = self.root / "body"
        file.write_text(body)
        env = dict(os.environ)
        env.pop("GITHUB_EVENT_PATH", None)
        args = [file, "--base", self.base]
        if provider == "github":
            file.write_text(json.dumps({"pull_request": {"head": {"sha": self.head}, "base": {"sha": self.base}, "body": body}}))
            env["GITHUB_EVENT_PATH"] = str(file)
            args = []
        elif provider in ("gitlab", "detached"):
            env.update(CI_MERGE_REQUEST_SOURCE_BRANCH_SHA=self.head, CI_COMMIT_SHA=self.git("rev-parse", "HEAD"),
                       CI_MERGE_REQUEST_DESCRIPTION=body, CI_MERGE_REQUEST_DIFF_BASE_SHA=self.base,
                       CI_MERGE_REQUEST_DESCRIPTION_IS_TRUNCATED="false", PROVEIT_TARGET_SHA=target)
            if provider == "detached":
                env.update(CI_MERGE_REQUEST_SOURCE_BRANCH_SHA="", CI_COMMIT_SHA=self.head)
            args = []
        proc = subprocess.run([sys.executable, "-I", spec.origin, *args], cwd=self.root, env=env,
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0 if ok else 1, proc.stderr)

    def test_union_and_providers(self):
        for platform in ("github", "gitlab", "detached"):
            self.invoke("- F-0001 r3\n- F-0002 r3", True, platform)
            self.invoke("F-0002 r3", False, platform)

        self.invoke("F-0001 r3\nF-0002 r3")
        self.git("checkout", "-q", self.head)
        self.invoke("F-0001 r3\nF-0002 r3", True)

    def test_provider_requires_matching_trailers(self):
        for trailers in ("", "Feature: F-0001 r3", "Feature: F-0001 r3\nFeature: F-0002 r2"):
            self.git("commit", "--allow-empty", "-qm", "candidate", "-m", trailers)
            self.head = self.git("rev-parse", "HEAD")
            for provider in ("github", "gitlab", "detached"):
                self.invoke("F-0001 r3\nF-0002 r3", False, provider)

    def test_duplicate_spec_fields(self):
        index = runpy.run_path(str(Path(spec.origin).with_name("harness.py")))["index_features"]
        specs = self.root / "docs/specs"
        for duplicate in ("id: F-0002", "revision: 4", "revision:"):
            (specs / "F-0001/spec.md").write_text(f"---\nid: F-0001\nrevision: 3\n{duplicate}\n---\n")
            with self.assertRaisesRegex(ValueError, "invalid spec"):
                index(self.root, specs, ["F-0001"], {}, {})
            self.invoke("F-0001 r3\nF-0002 r3", False, "github")

    def test_protected_paths_use_target_policy_and_require_visible_evidence(self):
        self.git("checkout", "-q", self.base)
        profile = self.root / ".harness/profile.json"
        profile.write_text(json.dumps({"guard": {"protected_files": ["1/**"]}}))
        self.commit()
        self.base = self.git("rev-parse", "HEAD")
        self.git("mv", "1/a", "2/b")
        profile.write_text(json.dumps({"guard": {"protected_files": []}}))
        record = self.root / ".harness/features/F-0001/feature.json"
        value = json.loads(record.read_text())
        value["allowed_paths"].extend([".harness/profile.json", ".harness/features/**"])
        record.write_text(json.dumps(value))
        self.commit()
        self.head = self.git("rev-parse", "HEAD")
        refs = "F-0001 r3\nF-0002 r3"
        evidence = "Protected changes review: https://git.example.org/group/project/reviews/7"
        for provider in ("github", "gitlab"):
            self.invoke(refs, False, provider)
            self.invoke(refs, False, provider, "Checked.\n<!-- " + evidence + " -->")
            self.invoke(refs, True, provider, evidence)

    def test_gitlab_current_target_policy_after_divergence(self):
        self.git("checkout", "-q", self.base)
        (self.root / ".harness/profile.json").write_text(json.dumps({"guard": {"protected_files": ["1/**"]}}))
        self.commit()
        target = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", self.head)
        refs = "F-0001 r3\nF-0002 r3"
        self.invoke(refs, False, "gitlab", target=target)
        self.invoke(refs, True, "gitlab", "Protected changes review: https://git.example.org/p/reviews/7", target)

    def test_bad_refs(self):
        self.git("checkout", "-q", self.head)
        for ref in ("<!-- F-0001 r3 -->", "Example: F-0001 r3", "`F-0001 r3`",
                    "~~~\nF-0001 r3\n~~~", "F-0001 r2", "F-0003 r3"):
            self.invoke(ref + "\nF-0002 r3")
        path = self.root / "docs/specs/F-0001/spec.md"
        path.write_text("---\nid: F-0001\nrevision: 4\n---\n")
        self.invoke("F-0001 r3\nF-0002 r3")


if __name__ == "__main__":
    unittest.main()

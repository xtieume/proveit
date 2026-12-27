import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("description", ROOT / ".agents/skills/goalrun-harness/scripts/description.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class Description(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()

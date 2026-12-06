"""Summary-tier documents and answer keys follow their contract (summaries.key_issues / validate)."""
import glob, io, json, os, sys, unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import summaries as S  # noqa: E402

DIR = os.path.join(ROOT, "assets", "summaries")


class SummaryKeys(unittest.TestCase):
    def test_pairs_and_json(self):
        md = {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(DIR, "*.md"))} - {"SPEC"}
        js = {os.path.basename(p)[:-5] for p in glob.glob(os.path.join(DIR, "*.json"))}
        self.assertEqual(md, js, "every document needs both <id>.md and <id>.json")
        for i in js:
            with open(os.path.join(DIR, i + ".json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["id"], i)  # the loader skips broken keys silently, so catch them here

    def test_every_document_has_a_spec(self):
        self.assertEqual({d["id"] for d in S.DOCS}, set(S.DOC_SPECS), "add the document to summaries.DOC_SPECS")

    def test_keys_valid(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            n = S.validate()
        self.assertEqual(n, 0, buf.getvalue())


if __name__ == "__main__":
    unittest.main()

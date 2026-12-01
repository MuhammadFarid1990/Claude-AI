import shutil
import tempfile
import unittest
from pathlib import Path

import config
from knowledge.rag import Knowledge, split_passages
from tests.fake_embed import fake_embed


class RagTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.corpus = self.tmp / "corpus"
        shutil.copytree(config.CORPUS_DIR, self.corpus)
        self.kb = Knowledge(self.tmp / "k.db", self.corpus, fake_embed)

    def test_passages_have_sources(self):
        ps = split_passages(self.corpus / "fed_hiking_cycles.md")
        self.assertTrue(all(p["source"] == "fed_hiking_cycles.md" for p in ps))
        self.assertGreaterEqual(len(ps), 3)

    def test_recall_top3_with_sources(self):
        hits = self.kb.recall("last three rate hike cycles start dates")
        self.assertEqual(len(hits), 3)
        self.assertEqual(hits[0]["source"], "fed_hiking_cycles.md")
        self.assertTrue(any("2004-06-30" in h["text"] for h in hits))

    def test_recession_question(self):
        hits = self.kb.recall("NBER recession peak trough Great Recession 2007")
        self.assertIn("nber_recessions.md", [h["source"] for h in hits])

    def test_rebuilds_when_corpus_changes(self):
        self.kb.build()
        self.assertTrue(self.kb.is_current())
        (self.corpus / "extra.md").write_text("# Extra\n\n## Zebra\nzebra stripes zebra\n")
        self.assertFalse(self.kb.is_current())
        self.assertEqual(self.kb.recall("zebra stripes")[0]["source"], "extra.md")

    def test_every_corpus_todo_is_a_comment(self):
        for f in self.corpus.glob("*.md"):
            for line in f.read_text().splitlines():
                if "TODO" in line:
                    self.assertIn("<!--", f.read_text())


if __name__ == "__main__":
    unittest.main()

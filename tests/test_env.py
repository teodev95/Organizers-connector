import os
import tempfile
import unittest
from pathlib import Path

from organizers_connector.cli import load_env_file


class LoadEnvFileTest(unittest.TestCase):
    def test_reads_values_and_keeps_existing(self):
        os.environ.pop("OC_TEST_A", None)
        os.environ["OC_TEST_B"] = "from-env"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ".env"
            p.write_text('# comment\nOC_TEST_A="abc"\nOC_TEST_B=from-file\nEMPTY=\n', encoding="utf-8")
            load_env_file(p)
        self.assertEqual(os.environ["OC_TEST_A"], "abc")
        self.assertEqual(os.environ["OC_TEST_B"], "from-env")
        self.assertNotIn("EMPTY", os.environ)

    def test_missing_file_is_ignored(self):
        load_env_file(Path("/nonexistent/.env"))


if __name__ == "__main__":
    unittest.main()

"""The source notebook is checked in without precomputed outputs."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class QuickstartNotebookTests(unittest.TestCase):
    def test_notebook_contains_runnable_cells_and_pinned_dependencies(self):
        nb = json.loads((ROOT / "examples/quickstart.ipynb").read_text())
        self.assertEqual(nb["nbformat"], 4)
        cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
        self.assertEqual(len(cells), 6)
        for cell in cells:
            self.assertEqual(cell["outputs"], [])
            self.assertIsNone(cell["execution_count"])
            compile("".join(cell["source"]), "<notebook>", "exec")
        install = "".join(cells[0]["source"])
        self.assertIn("/releases/download/v0.3.0/toolslice-0.3.0-py3-none-any.whl#sha256=870f465f47e907097a715fd54aae01c19b27c6e8f98d7b42f6735eda48821339", install)
        self.assertIn("tiktoken==0.14.0", install)
        self.assertIn('version("toolslice") == "0.3.0"', install)
        scope = "".join(cells[-1]["source"])
        self.assertIn("expected_calls=expected", scope)
        self.assertIn("len(payload) - 1", scope)
        readme = (ROOT / "README.md").read_text()
        self.assertIn("colab.research.google.com/github/Akashsinghpanwar/toolslice/blob/main/examples/quickstart.ipynb", readme)

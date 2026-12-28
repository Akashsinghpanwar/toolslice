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
        self.assertEqual(len(cells), 5)
        for cell in cells:
            self.assertEqual(cell["outputs"], [])
            self.assertIsNone(cell["execution_count"])
            compile("".join(cell["source"]), "<notebook>", "exec")
        install = "".join(cells[0]["source"])
        self.assertIn("@90158f87b0c6777679f5ad9ae01360655a0c59c5", install)
        self.assertIn("tiktoken==0.14.0", install)
        readme = (ROOT / "README.md").read_text()
        self.assertIn("colab.research.google.com/github/Akashsinghpanwar/toolslice/blob/main/examples/quickstart.ipynb", readme)

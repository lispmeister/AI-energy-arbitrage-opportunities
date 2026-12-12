import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from revisions import OUTPUT_PATHS, SOURCE_CODE, validate_stage10_snapshot, write_stage10_snapshot


class Stage10RevisionTests(unittest.TestCase):
    def make_tree(self, root):
        for name in SOURCE_CODE:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"source {name}\n", encoding="utf-8")
        for name in OUTPUT_PATHS:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"artifact {name}\n", encoding="utf-8")
        (root / "data/raw").mkdir(parents=True, exist_ok=True)
        (root / "data/raw/MANIFEST.csv").write_text("path,sha256\n", encoding="utf-8")
        (root / "data/curated/reviews").mkdir(parents=True)
        (root / "data/curated/reviews/batch01.csv").write_text("site_id,deal_status\n", encoding="utf-8")

    def test_snapshot_accepts_new_review_file_then_rejects_unregenerated_snapshot(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            self.make_tree(root)
            write_stage10_snapshot(root)
            validate_stage10_snapshot(root)
            (root / "data/curated/reviews/batch02.csv").write_text("site_id,deal_status\nEIA-1,acquired\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                validate_stage10_snapshot(root)

    def test_snapshot_detects_stage10_grid_raw_manifest_and_output_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            self.make_tree(root)
            write_stage10_snapshot(root)
            (root / "scripts/grid.py").write_text("changed grid behavior\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                validate_stage10_snapshot(root)
            (root / "scripts/grid.py").write_text("source scripts/grid.py\n", encoding="utf-8")
            write_stage10_snapshot(root)
            (root / "data/raw/MANIFEST.csv").write_text("path,sha256\ninput,a\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                validate_stage10_snapshot(root)
            write_stage10_snapshot(root)
            (root / OUTPUT_PATHS[0]).write_text("modified output\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "outputs changed"):
                validate_stage10_snapshot(root)


if __name__ == "__main__":
    unittest.main()

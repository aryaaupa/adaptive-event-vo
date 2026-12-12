import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.build_release import build_release, release_spec, source_manifest


class ReleaseTests(unittest.TestCase):
    def make_root(self, root):
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        (root / "docs").mkdir()
        (root / "docs/notes.md").write_text("Release notes")
        (root / "pyproject.toml").write_text('[project]\nname = "adaptive-event-vo"\nversion = "0.9.0"\n')
        (root / "CITATION.cff").write_text('cff-version: 1.2.0\nversion: "0.9.0"\n')
        (root / "release.json").write_text(json.dumps({"version": "0.9.0", "tag": "v0.9.0", "notes": "docs/notes.md", "prerelease": True}))
        for name in ("README.md", "LICENSE"): (root / name).write_text(name)
        (root / "configs").mkdir(); (root / "configs/budget_protocol.json").write_text("{}")

    def test_release_versions_and_notes_must_agree(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); self.make_root(root)
            self.assertEqual(release_spec(root)["tag"], "v0.9.0")
            spec = json.loads((root / "release.json").read_text()); spec["tag"] = "v1.0.0"
            (root / "release.json").write_text(json.dumps(spec))
            with self.assertRaises(ValueError): release_spec(root)

    def test_source_archive_selection_excludes_local_data_and_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); self.make_root(root)
            for name in ("data/raw.txt", "outputs/log.txt", ".venv/local.txt"):
                p = root / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text("local")
            (root / ".env").write_text("local configuration")
            (root / "examples").mkdir()
            (root / "examples/events.csv").write_text("x,y,t,polarity\n1,1,0,1\n")
            names = {r["path"] for r in source_manifest(root)}
            self.assertIn("configs/budget_protocol.json", names)
            self.assertIn("examples/events.csv", names)
            self.assertFalse(any(n.startswith(("data/", "outputs/", ".venv/")) or n == ".env" for n in names))

    def test_build_rejects_old_assets_without_overwriting_them(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); self.make_root(root)
            output = root / "dist"; output.mkdir()
            old_wheel = output / "adaptive_event_vo-0.8.0-py3-none-any.whl"
            old_wheel.write_bytes(b"previous release")
            with patch("scripts.build_release.subprocess.run") as build:
                with self.assertRaisesRegex(ValueError, "output directory must be empty"):
                    build_release(root, output)
                build.assert_not_called()
            self.assertEqual(old_wheel.read_bytes(), b"previous release")
            self.assertEqual(list(output.iterdir()), [old_wheel])

    @unittest.skipUnless(importlib.util.find_spec("reportlab"), "install the release extra for PDF rendering")
    def test_research_note_and_talk_render_as_pdf(self):
        from scripts.render_report import render_markdown
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "note.md"; source.write_text("# Example\n\n## Question\n\nA **known** result.\n\n- One point\n\n## Limits\n\nNo invented measurements.\n")
            for slides in (False, True):
                output = root / ("talk.pdf" if slides else "note.pdf")
                render_markdown(source, output, slides=slides)
                self.assertTrue(output.read_bytes().startswith(b"%PDF"))
                self.assertGreater(output.stat().st_size, 1000)

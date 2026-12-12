"""Build source, wheel, report and checksums from a reviewed repository snapshot."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile


ROOT_FILES = {"README.md", "LICENSE", "CITATION.cff", "references.bib", "CHANGELOG.md", "CONTRIBUTING.md",
              "pyproject.toml", "requirements-reference.txt", "MANIFEST.in", "release.json", ".gitignore"}
ROOT_DIRS = {"src", "scripts", "tests", "configs", "docs", "results", "examples", ".github"}


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""): h.update(block)
    return h.hexdigest()


def release_spec(root):
    root = Path(root)
    spec = json.loads((root / "release.json").read_text())
    version = re.search(r'^version\s*=\s*"([^"]+)"', (root / "pyproject.toml").read_text(), re.M).group(1)
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) or spec["version"] != version or spec["tag"] != "v" + version:
        raise ValueError("release intent must match the package version and tag")
    if not isinstance(spec["prerelease"], bool):
        raise ValueError("prerelease must be a boolean")
    notes = (root / spec["notes"]).resolve()
    if not notes.is_relative_to(root.resolve()) or not notes.is_file():
        raise ValueError("release notes must be a local repository file")
    citation = (root / "CITATION.cff").read_text()
    if not re.search(r'^version:\s*[\'"]?' + re.escape(version) + r'[\'"]?\s*$', citation, re.M):
        raise ValueError("software citation version differs from the release")
    return spec


def source_manifest(root):
    root = Path(root)
    names = set(subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=root, text=True).strip("\0").split("\0"))
    records = []
    for name in sorted(names):
        path = root / name
        if not name or not path.is_file() or path.is_symlink(): continue
        if name not in ROOT_FILES and Path(name).parts[0] not in ROOT_DIRS: continue
        if any(part in {"__pycache__", ".venv", "data", "outputs", "build", "dist"} or part.endswith(".egg-info") for part in Path(name).parts): continue
        records.append({"path": name, "bytes": path.stat().st_size, "sha256": digest(path)})
    required = {"README.md", "LICENSE", "CITATION.cff", "pyproject.toml", "release.json", "configs/budget_protocol.json"}
    if not required.issubset({r["path"] for r in records}):
        raise ValueError("public source snapshot is missing required release files")
    return records


def build_release(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    spec = release_spec(root)
    if output.exists() and any(output.iterdir()):
        raise ValueError("release output directory must be empty; choose a new --output-dir to avoid mixing builds")
    output.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "build", "--no-isolation", "--outdir", str(output)], cwd=root, check=True)
    records = source_manifest(root)
    manifest_path = output / "source-manifest.json"
    manifest_path.write_text(json.dumps({"version": spec["version"], "files": records}, indent=2) + "\n")
    source_zip = output / f"adaptive-event-vo-{spec['version']}-source.zip"
    with zipfile.ZipFile(source_zip, "w") as archive:
        for record in records:
            info = zipfile.ZipInfo(f"adaptive-event-vo-{spec['version']}/" + record["path"], date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED; info.external_attr = 0o100644 << 16
            archive.writestr(info, (root / record["path"]).read_bytes())
    from render_report import render_markdown
    render_markdown(root / "docs/technical_note.md", output / "research-note.pdf")
    render_markdown(root / "docs/talk.md", output / "research-talk.pdf", slides=True)
    assets = [p for p in output.iterdir() if p.is_file() and p.name != "SHA256SUMS"]
    (output / "SHA256SUMS").write_text("".join(f"{digest(path)}  {path.name}\n" for path in sorted(assets)))
    return {"version": spec["version"], "assets": [p.name for p in sorted(assets)], "source_files": len(records)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("dist/release"))
    args = parser.parse_args()
    print(json.dumps(build_release(Path(__file__).resolve().parents[1], args.output_dir), indent=2))

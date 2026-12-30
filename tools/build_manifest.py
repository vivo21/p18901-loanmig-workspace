from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_DIRS = {
    ".git",
    ".run",
    ".pytest_cache",
    "__pycache__",
    "node_modules",
    "dist",
}
EXCLUDED_SUFFIXES = {".pyc", ".log"}
EXCLUDED_FILES = {"MANIFEST.sha256"}


def included(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    if any(part in EXCLUDED_DIRS for part in relative.parts):
        return False
    if path.name in EXCLUDED_FILES or path.suffix in EXCLUDED_SUFFIXES:
        return False
    return path.is_file()


def main() -> int:
    rows = []
    for path in sorted((p for p in ROOT.rglob("*") if included(p)), key=lambda p: p.as_posix()):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append(f"{digest}  {path.relative_to(ROOT).as_posix()}")
    output = ROOT / "MANIFEST.sha256"
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(rows) + "\n")
    print(f"manifest_files={len(rows)} output={output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

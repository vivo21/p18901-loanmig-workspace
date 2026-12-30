from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WHEELHOUSE = ROOT / "wheelhouse"
REQUIREMENTS = ROOT / "loanmig" / "requirements"


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def install(venv_name: str, requirement_files: list[str]) -> None:
    venv = ROOT / venv_name
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    python = venv_python(venv)
    command = [
        str(python),
        "-m",
        "pip",
        "install",
        "--no-index",
        "--find-links",
        str(WHEELHOUSE),
        "--disable-pip-version-check",
    ]
    for name in requirement_files:
        command += ["-r", str(REQUIREMENTS / name)]
    print("offline install:", " ".join(command), flush=True)
    subprocess.run(command, check=True)


def main() -> int:
    if sys.version_info[:2] != (3, 13):
        print(
            f"Python 3.13 is required to create the two environments, got {sys.version}",
            file=sys.stderr,
        )
        return 2
    if not WHEELHOUSE.is_dir():
        print(f"wheelhouse not found: {WHEELHOUSE}", file=sys.stderr)
        return 2
    wheels = list(WHEELHOUSE.glob("*.whl"))
    if len(wheels) < 31:
        print(f"wheelhouse is incomplete: {len(wheels)} wheels", file=sys.stderr)
        return 2
    install(".venv-legacy", ["legacy.txt"])
    install(".venv-new", ["new.txt", "verifier.txt"])
    print("offline environments ready:", ROOT / ".venv-legacy", ROOT / ".venv-new")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

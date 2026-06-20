#!/usr/bin/env python3
"""Cross-platform environment check wrapper.

Use this entry point from Windows, macOS, and Linux:

    python scripts/env/run.py

It mirrors run.sh without requiring bash, WSL, or a POSIX shell.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path


def _candidate_commands() -> list[list[str]]:
    candidates: list[list[str]] = []
    if sys.executable:
        candidates.append([sys.executable])
    candidates.extend([["python3"], ["python"], ["py", "-3"]])
    return candidates


def _command_key(cmd: list[str]) -> tuple[str, ...]:
    return tuple(cmd)


def _find_python() -> list[str] | None:
    seen: set[tuple[str, ...]] = set()
    for cmd in _candidate_commands():
        key = _command_key(cmd)
        if key in seen:
            continue
        seen.add(key)
        executable = cmd[0]
        if Path(executable).exists() or shutil.which(executable):
            return cmd
    return None


def main() -> int:
    python_cmd = _find_python()
    if python_cmd is None:
        print("Python not found", file=sys.stderr)
        return 1

    check_script = Path(__file__).with_name("check.py")
    proc = subprocess.run(
        [*python_cmd, str(check_script)],
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.stdout:
        try:
            parsed = json.loads(proc.stdout)
            print(json.dumps(parsed, ensure_ascii=False))
        except json.JSONDecodeError:
            print(proc.stdout, end="")
    if proc.stderr:
        print(proc.stderr, end="", file=sys.stderr)
    return proc.returncode


if __name__ == "__main__":
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())

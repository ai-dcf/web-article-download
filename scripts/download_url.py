#!/usr/bin/env python3
"""Cross-platform URL archive entry point.

This wrapper lets users run downloads without changing directories, setting
shell-specific environment variables, or relying on bash:

    python scripts/download_url.py --url "https://example.com/article"
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from download.dispatcher import URLDispatcher  # noqa: E402


def _default_output_dir() -> Path:
    project_root = os.environ.get("WEB_ARCHIVER_PROJECT_ROOT")
    if project_root:
        return Path(project_root).expanduser().resolve()
    return Path.cwd().resolve()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="在线链接下载到本地")
    parser.add_argument("--url", required=True, help="在线链接 URL")
    parser.add_argument(
        "--output_dir",
        "--output-dir",
        default=str(_default_output_dir()),
        help="输出目录；默认写入当前目录，并按标题创建子目录",
    )
    parser.add_argument(
        "--mode",
        choices=["auto", "scrapling", "basic"],
        default="auto",
        help="抓取模式：auto（自动）、scrapling、basic",
    )
    args = parser.parse_args(argv)

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    result = URLDispatcher().dispatch(args.url, str(output_dir), mode=args.mode)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("done") else 1


if __name__ == "__main__":
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())

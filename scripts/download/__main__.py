#!/usr/bin/env python3
"""CLI entry point: python -m download --url <url>

Also callable as: from download.__main__ import main; main()
"""

import argparse
import json
import os
import sys

from .dispatcher import URLDispatcher

# The caller may set WEB_ARCHIVER_PROJECT_ROOT before running from the skill's
# scripts directory. If absent, use the current directory.
_PROJECT_ROOT = os.environ.get("WEB_ARCHIVER_PROJECT_ROOT", os.getcwd())
DEFAULT_DOWNLOAD_DIR = _PROJECT_ROOT


def main():
    parser = argparse.ArgumentParser(description="在线链接下载到本地")
    parser.add_argument("--url", required=True, help="在线链接URL")
    parser.add_argument("--output_dir", default=DEFAULT_DOWNLOAD_DIR,
                        help=f"输出目录（默认: {DEFAULT_DOWNLOAD_DIR}）")
    parser.add_argument("--mode", choices=["auto", "scrapling", "basic"],
                        default="auto",
                        help="抓取模式：auto（自动）、scrapling、basic")
    args = parser.parse_args()

    args.output_dir = os.path.abspath(os.path.expanduser(args.output_dir))
    os.makedirs(args.output_dir, exist_ok=True)

    dispatcher = URLDispatcher()
    result = dispatcher.dispatch(args.url, args.output_dir, mode=args.mode)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()

#!/usr/bin/env python3
"""Install optional dependency groups with the current Python interpreter."""

from __future__ import annotations

import argparse
import subprocess
import sys


BASE_DEPS = [
    "PyMuPDF==1.25.5",
    "python-docx==1.1.2",
    "beautifulsoup4==4.12.3",
    "lxml==5.3.0",
    "requests",
    "html2text",
]
SCRAPLING_DEPS = [
    "scrapling[fetchers]",
    "html2text",
]
FEISHU_DEPS = [
    "requests",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="安装 web-article-download Python 依赖")
    parser.add_argument(
        "--group",
        choices=["base", "scrapling", "feishu", "all"],
        default="base",
        help="依赖组：base、scrapling、feishu、all",
    )
    args = parser.parse_args(argv)

    deps: list[str] = []
    if args.group in {"base", "all"}:
        deps.extend(BASE_DEPS)
    if args.group in {"scrapling", "all"}:
        deps.extend(SCRAPLING_DEPS)
    if args.group in {"feishu", "all"}:
        deps.extend(FEISHU_DEPS)

    # Keep order while removing duplicates.
    deps = list(dict.fromkeys(deps))
    return subprocess.call([sys.executable, "-m", "pip", "install", *deps])


if __name__ == "__main__":
    raise SystemExit(main())

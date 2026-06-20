#!/usr/bin/env python3
"""Wrapper for scrapling_fetch.py subprocess calls.

Encapsulates path resolution, uv/python selection, subprocess execution,
and result parsing. Used by WechatDownloader, GitHubDownloader, WebpageDownloader.
"""

import json
import os
import subprocess
import sys

from .utils import safe_title, write_md_file, resolve_download_dir


def _resolve_scrapling_script() -> str:
    """Resolve path to scrapling_fetch.py (now in the same download/ directory)."""
    pkg_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(pkg_dir, "scrapling_fetch.py")


def try_scrapling_fetch(url: str, output_dir: str) -> dict | None:
    """Try to fetch a URL via scrapling_fetch.py.

    Returns a result dict on success, or None on failure.
    """
    scrapling_script = _resolve_scrapling_script()
    if not os.path.exists(scrapling_script):
        return None

    try:
        # Prefer uv (auto-installs scrapling dependencies)
        cmd = None
        try:
            uv_check = subprocess.run(
                ["uv", "--version"], capture_output=True, timeout=5)
            if uv_check.returncode == 0:
                cmd = ["uv", "run", "--with", "scrapling[fetchers]",
                       "--with", "html2text",
                       "python", scrapling_script, url, "--json"]
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

        # Fallback: direct python (requires scrapling + html2text pre-installed)
        if cmd is None:
            cmd = [sys.executable, scrapling_script, url, "--json"]

        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=60, encoding="utf-8")
        if result.returncode != 0:
            return None

        data = json.loads(result.stdout.strip())
        title = data.get("title", "webpage")
        markdown = data.get("markdown", "")
        cover_url = data.get("cover_url", "")

        if not markdown.strip():
            return None

        s_title = safe_title(title) if title else "webpage"
        article_dir = resolve_download_dir(output_dir, title or "webpage")
        filepath = os.path.join(article_dir, f"{s_title}.md")

        write_md_file(filepath, title, markdown,
                      source_url=url, cover_url=cover_url)

        # Save JSON metadata alongside the .md
        json_filepath = os.path.join(article_dir, f"{s_title}.json")
        with open(json_filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        return {"done": True, "code": 0, "file_path": filepath,
                "file_type": ".md", "title": title, "cover_url": cover_url,
                "json_path": json_filepath, "fetch_mode": "scrapling"}
    except (subprocess.TimeoutExpired, json.JSONDecodeError, Exception):
        return None

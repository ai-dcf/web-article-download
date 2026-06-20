#!/usr/bin/env python3
"""Shared result schema helpers for web-article-download downloaders."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from urllib.parse import urlparse


SCHEMA_VERSION = "web-article-download.result.v1"


def finalize_result(result: dict, *, source_url: str, downloader: str) -> dict:
    """Normalize a downloader result and write a manifest when possible.

    This is intentionally additive: existing downloader-specific fields remain
    untouched, while common fields become available for all successful downloads.
    """
    if not isinstance(result, dict):
        return result

    result.setdefault("schema", SCHEMA_VERSION)
    result.setdefault("source_url", source_url)
    result.setdefault("downloader", downloader)
    result.setdefault("notices", [])
    _append_notice(result)

    if not result.get("done"):
        return result

    files = _normalize_files(result)
    result["files"] = files

    manifest_dir = _result_directory(result)
    if not manifest_dir:
        return result

    manifest_path = os.path.join(manifest_dir, "manifest.json")
    manifest = build_manifest(result, source_url=source_url, downloader=downloader)
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)

    result["manifest_path"] = manifest_path
    result["files"]["manifest"] = manifest_path
    return result


def build_manifest(result: dict, *, source_url: str, downloader: str) -> dict:
    parsed = urlparse(source_url)
    return {
        "schema": SCHEMA_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "url": source_url,
            "host": parsed.hostname or "",
            "resolved_source_url": result.get("resolved_source_url"),
            "resolved_from_url": result.get("resolved_from_url"),
        },
        "download": {
            "downloader": downloader,
            "fetch_mode": result.get("fetch_mode"),
            "title": result.get("title"),
            "author": result.get("author"),
            "file_path": result.get("file_path"),
            "file_type": result.get("file_type"),
            "files": _normalize_files(result),
            "media_links": result.get("media_links", []),
        },
        "status": {
            "done": result.get("done"),
            "code": result.get("code"),
            "message": result.get("msg"),
            "notices": result.get("notices", []),
        },
        "diagnostics": {
            "github_type": result.get("github_type"),
            "feishu_cli_error": result.get("feishu_cli_error"),
            "feishu_cli_notice": result.get("feishu_cli_notice"),
            "feishu_obj_type": result.get("feishu_obj_type"),
            "feishu_obj_token": result.get("feishu_obj_token"),
        },
    }


def _normalize_files(result: dict) -> dict:
    files = dict(result.get("files") or {})
    file_path = result.get("file_path")
    file_type = (result.get("file_type") or "").lower()
    if file_path and not any(path == file_path for path in files.values()):
        if file_type == ".md":
            key = "md"
        elif file_type == ".html":
            key = "html"
        elif file_type:
            key = file_type.lstrip(".")
        else:
            key = "primary"
        files.setdefault(key, file_path)
    return files


def _result_directory(result: dict) -> str | None:
    file_path = result.get("file_path")
    if file_path:
        return os.path.dirname(os.path.abspath(file_path))

    for path in (result.get("files") or {}).values():
        if path:
            return os.path.dirname(os.path.abspath(path))
    return None


def _append_notice(result: dict) -> None:
    notices = result.setdefault("notices", [])
    if not isinstance(notices, list):
        notices = []
        result["notices"] = notices

    cli_notice = result.get("feishu_cli_notice")
    if not cli_notice:
        return

    cli_error = result.get("feishu_cli_error") or {}
    notice = {
        "type": "feishu_cli",
        "category": cli_error.get("category"),
        "message": cli_notice,
    }
    if cli_error.get("console_url"):
        notice["console_url"] = cli_error["console_url"]

    if notice not in notices:
        notices.append(notice)

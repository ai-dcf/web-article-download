#!/usr/bin/env python3
"""FeishuDownloader -- handles Feishu/Lark doc-style links.

Priority:
1. If lark-cli is installed, try authenticated Feishu export/download first.
2. If that fails, fetch the public page and look for a stronger upstream source
   such as a WeChat article or GitHub URL.
3. If no stronger source works, save a best-effort public-page snapshot.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from html import unescape
from urllib.parse import urljoin, urlparse

from .base import BaseDownloader
from .utils import filename_from_url, resolve_download_dir, safe_title, write_md_file

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

_SOURCE_TEXT_HINTS = (
    "\u539f\u6587",
    "\u539f\u6587\u94fe\u63a5",
    "source",
    "source url",
    "read original",
)

_LOW_PRIORITY_TEXT_HINTS = (
    "\u4f1a\u8bae\u7eaa\u8981",
    "\u76f4\u64ad\u56de\u653e",
)

_FEISHU_PATH_HINTS = (
    "/wiki/",
    "/docx/",
    "/docs/",
    "/doc/",
    "/drive/file/",
    "/sheets/",
    "/base/",
    "/slides/",
    "/minutes/",
)

_EXPORT_FORMATS = {
    "docx": "markdown",
    "doc": "docx",
    "sheet": "xlsx",
    "bitable": "base",
    "slides": "pptx",
}

_TERMINAL_CLI_CATEGORIES = {
    "app_scope_missing",
    "scope_or_permission_missing",
    "unsupported_obj_type",
    "token_parse_failed",
}


class FeishuDownloader(BaseDownloader):
    """Download Feishu/Lark documents with CLI-first fallback behavior."""

    def can_handle(self, url: str) -> bool:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if not (
            host == "feishu.cn"
            or host.endswith(".feishu.cn")
            or host == "larksuite.com"
            or host.endswith(".larksuite.com")
        ):
            return False
        return any(hint in parsed.path.lower() for hint in _FEISHU_PATH_HINTS)

    def download(self, url: str, output_dir: str, *, mode: str = "auto") -> dict:
        cli_result = self._try_lark_cli_export(url, output_dir)
        if cli_result.get("done"):
            return cli_result

        page = self._fetch_public_page(url)
        if not page.get("done"):
            if cli_result:
                page["feishu_cli_error"] = cli_result
                page["feishu_cli_notice"] = self._friendly_cli_notice(cli_result)
            return page

        html = page["html"]
        source_url = self._find_best_source_url(html, url)
        if source_url:
            resolved = self._dispatch_source(source_url, output_dir, mode)
            if resolved.get("done"):
                resolved["fetch_mode"] = "feishu_resolved_source"
                resolved["resolved_source_url"] = source_url
                resolved["resolved_from_url"] = url
                if cli_result:
                    resolved["feishu_cli_error"] = cli_result
                    resolved["feishu_cli_notice"] = self._friendly_cli_notice(cli_result)
                return resolved

        fallback = self._save_public_page(url, html, output_dir)
        if cli_result:
            fallback["feishu_cli_error"] = cli_result
            fallback["feishu_cli_notice"] = self._friendly_cli_notice(cli_result)
        if source_url:
            fallback["resolved_source_url"] = source_url
            fallback["resolved_from_url"] = url
            fallback["msg"] = (
                "Resolved a likely source link from the Feishu page, "
                "but downstream download failed; saved a best-effort public snapshot instead."
            )
        return fallback

    def _try_lark_cli_export(self, url: str, output_dir: str) -> dict:
        cli = self._find_lark_cli()
        if not cli:
            return {
                "done": False,
                "code": 3100,
                "msg": "lark-cli not found; skipped Feishu authenticated export",
                "lark_cli_available": False,
                "category": "cli_not_installed",
            }

        token = self._extract_url_token(url)
        if not token:
            return {
                "done": False,
                "code": 3101,
                "msg": "Could not extract Feishu token from URL",
                "lark_cli_available": True,
                "category": "token_parse_failed",
            }

        path = urlparse(url).path.lower()
        if "/drive/file/" in path:
            return self._download_drive_file_with_cli(cli, token, output_dir, url)

        node_result = self._resolve_node_with_cli(cli, token, path)
        if not node_result.get("done"):
            return node_result

        node = node_result["node"]
        obj_type = node.get("obj_type") or self._infer_obj_type_from_path(path)
        obj_token = node.get("obj_token") or token
        title = node.get("title") or "feishu_document"

        if obj_type == "file":
            return self._download_drive_file_with_cli(cli, obj_token, output_dir, url, title)

        if obj_type not in _EXPORT_FORMATS:
            return {
                "done": False,
                "code": 3105,
                "msg": f"Unsupported Feishu object type for CLI export: {obj_type}",
                "lark_cli_available": True,
                "category": "unsupported_obj_type",
                "feishu_obj_type": obj_type,
                "feishu_obj_token": obj_token,
            }

        return self._export_with_cli(cli, obj_token, obj_type, title, output_dir, url)

    def _find_lark_cli(self) -> str | None:
        return shutil.which("lark-cli") or shutil.which("lark-cli.cmd")

    def _extract_url_token(self, url: str) -> str | None:
        parts = [p for p in urlparse(url).path.split("/") if p]
        for marker in ("wiki", "docx", "docs", "doc", "sheets", "base", "slides", "file"):
            if marker in parts:
                idx = parts.index(marker)
                if idx + 1 < len(parts):
                    return parts[idx + 1]
        return parts[-1] if parts else None

    def _infer_obj_type_from_path(self, path: str) -> str:
        if "/docx/" in path:
            return "docx"
        if "/docs/" in path or "/doc/" in path:
            return "doc"
        if "/sheets/" in path:
            return "sheet"
        if "/base/" in path:
            return "bitable"
        if "/slides/" in path:
            return "slides"
        if "/drive/file/" in path:
            return "file"
        return "wiki"

    def _resolve_node_with_cli(self, cli: str, token: str, path: str) -> dict:
        obj_type = self._infer_obj_type_from_path(path)
        params = {"token": token}
        if obj_type != "wiki":
            params["obj_type"] = obj_type

        last_error = {
            "done": False,
            "code": 3102,
            "msg": "lark-cli get_node failed",
            "lark_cli_available": True,
            "category": "cli_get_node_failed",
        }
        for identity in ("user", "bot"):
            result = self._run_cli(
                cli,
                [
                    "wiki",
                    "spaces",
                    "get_node",
                    "--as",
                    identity,
                    "--params",
                    json.dumps(params, ensure_ascii=False),
                    "--format",
                    "json",
                ],
                timeout=20,
            )
            if result["returncode"] == 0:
                data = self._parse_cli_json(result)
                node = data.get("data", {}).get("node") or data.get("node")
                if node:
                    return {
                        "done": True,
                        "code": 0,
                        "node": node,
                        "lark_cli_available": True,
                        "lark_cli_identity": identity,
                    }
                last_error = {
                    "done": False,
                    "code": 3103,
                    "msg": "lark-cli get_node succeeded but returned no node",
                    "lark_cli_available": True,
                    "lark_cli_identity": identity,
                    "category": "cli_empty_node",
                    "lark_cli_output": data,
                }
                continue
            last_error = self._cli_error_result(result, 3102, "lark-cli get_node failed", identity)
            if self._is_terminal_cli_error(last_error):
                break
        return last_error

    def _export_with_cli(
        self,
        cli: str,
        token: str,
        obj_type: str,
        title: str,
        output_dir: str,
        source_url: str,
    ) -> dict:
        file_extension = _EXPORT_FORMATS[obj_type]
        article_dir = resolve_download_dir(output_dir, title)
        before = self._snapshot_files(article_dir)
        file_name = f"{safe_title(title)}.{file_extension}"

        last_error = {
            "done": False,
            "code": 3104,
            "msg": "lark-cli export failed",
            "lark_cli_available": True,
            "category": "cli_export_failed",
        }
        for identity in ("user", "bot"):
            result = self._run_cli(
                cli,
                [
                    "drive",
                    "+export",
                    "--as",
                    identity,
                    "--token",
                    token,
                    "--doc-type",
                    obj_type,
                    "--file-extension",
                    file_extension,
                    "--file-name",
                    file_name,
                    "--output-dir",
                    article_dir,
                    "--overwrite",
                ],
                timeout=60,
            )
            if result["returncode"] == 0:
                data = self._parse_cli_json(result)
                downloaded = self._find_new_or_named_file(article_dir, before, file_name)
                if not downloaded:
                    downloaded = self._poll_and_download_export(
                        cli, identity, token, data, article_dir, file_name, before
                    )
                if downloaded:
                    return {
                        "done": True,
                        "code": 0,
                        "file_path": downloaded,
                        "file_type": os.path.splitext(downloaded)[1].lower(),
                        "title": title,
                        "fetch_mode": "feishu_lark_cli_export",
                        "source_url": source_url,
                        "feishu_obj_type": obj_type,
                        "feishu_obj_token": token,
                        "lark_cli_available": True,
                        "lark_cli_identity": identity,
                        "files": {
                            "export": downloaded,
                        },
                    }
                last_error = {
                    "done": False,
                    "code": 3106,
                    "msg": "lark-cli export succeeded but no local file was found",
                    "lark_cli_available": True,
                    "lark_cli_identity": identity,
                    "category": "cli_export_no_file",
                    "lark_cli_output": data,
                }
                continue
            last_error = self._cli_error_result(result, 3104, "lark-cli export failed", identity)
            if self._is_terminal_cli_error(last_error):
                break
        return last_error

    def _download_drive_file_with_cli(
        self,
        cli: str,
        file_token: str,
        output_dir: str,
        source_url: str,
        title: str | None = None,
    ) -> dict:
        dir_title = title or filename_from_url(source_url, default=file_token)
        article_dir = resolve_download_dir(output_dir, dir_title)
        before = self._snapshot_files(article_dir)

        last_error = {
            "done": False,
            "code": 3108,
            "msg": "lark-cli download failed",
            "lark_cli_available": True,
            "category": "cli_download_failed",
        }
        for identity in ("user", "bot"):
            result = self._run_cli(
                cli,
                [
                    "drive",
                    "+download",
                    "--as",
                    identity,
                    "--file-token",
                    file_token,
                ],
                timeout=60,
                cwd=article_dir,
            )
            if result["returncode"] == 0:
                downloaded = self._find_new_or_named_file(article_dir, before, None)
                if downloaded:
                    return {
                        "done": True,
                        "code": 0,
                        "file_path": downloaded,
                        "file_type": os.path.splitext(downloaded)[1].lower(),
                        "title": os.path.splitext(os.path.basename(downloaded))[0],
                        "fetch_mode": "feishu_lark_cli_download",
                        "source_url": source_url,
                        "feishu_obj_type": "file",
                        "feishu_obj_token": file_token,
                        "lark_cli_available": True,
                        "lark_cli_identity": identity,
                        "files": {
                            "download": downloaded,
                        },
                    }
            last_error = self._cli_error_result(result, 3108, "lark-cli download failed", identity)
            if self._is_terminal_cli_error(last_error):
                break
        return last_error

    def _poll_and_download_export(
        self,
        cli: str,
        identity: str,
        source_token: str,
        export_data: dict,
        article_dir: str,
        file_name: str,
        before: set[str],
    ) -> str | None:
        ticket = (
            export_data.get("ticket")
            or export_data.get("data", {}).get("ticket")
            or export_data.get("result", {}).get("ticket")
        )
        file_token = (
            export_data.get("file_token")
            or export_data.get("fileToken")
            or export_data.get("data", {}).get("file_token")
            or export_data.get("data", {}).get("fileToken")
        )

        if ticket and not file_token:
            for _ in range(5):
                time.sleep(2)
                poll = self._run_cli(
                    cli,
                    [
                        "drive",
                        "+task_result",
                        "--as",
                        identity,
                        "--scenario",
                        "export",
                        "--ticket",
                        ticket,
                        "--file-token",
                        source_token,
                    ],
                    timeout=30,
                )
                if poll["returncode"] != 0:
                    continue
                data = self._parse_cli_json(poll)
                file_token = (
                    data.get("file_token")
                    or data.get("fileToken")
                    or data.get("data", {}).get("file_token")
                    or data.get("data", {}).get("fileToken")
                )
                if file_token:
                    break

        if not file_token:
            return None

        result = self._run_cli(
            cli,
            [
                "drive",
                "+export-download",
                "--as",
                identity,
                "--file-token",
                file_token,
                "--file-name",
                file_name,
                "--output-dir",
                article_dir,
                "--overwrite",
            ],
            timeout=90,
        )
        if result["returncode"] != 0:
            return None
        return self._find_new_or_named_file(article_dir, before, file_name)

    def _run_cli(
        self,
        cli: str,
        args: list[str],
        timeout: int = 60,
        cwd: str | None = None,
    ) -> dict:
        try:
            result = subprocess.run(
                [cli, *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                cwd=cwd,
            )
            return {
                "returncode": result.returncode,
                "stdout": result.stdout or "",
                "stderr": result.stderr or "",
                "cmd": [cli, *args],
            }
        except subprocess.TimeoutExpired as exc:
            return {
                "returncode": 124,
                "stdout": exc.stdout or "",
                "stderr": exc.stderr or "",
                "cmd": [cli, *args],
            }
        except Exception as exc:
            return {
                "returncode": 1,
                "stdout": "",
                "stderr": str(exc),
                "cmd": [cli, *args],
            }

    def _parse_cli_json(self, result: dict) -> dict:
        raw = (result.get("stdout") or "").strip() or (result.get("stderr") or "").strip()
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            match = re.search(r"(\{[\s\S]*\})", raw)
            if match:
                try:
                    return json.loads(match.group(1))
                except json.JSONDecodeError:
                    pass
        return {"raw": raw}

    def _cli_error_result(self, result: dict, code: int, prefix: str, identity: str) -> dict:
        data = self._parse_cli_json(result)
        err = data.get("error", {}) if isinstance(data, dict) else {}
        message = err.get("message") or data.get("message") or (result.get("stderr") or result.get("stdout") or "").strip()
        out = {
            "done": False,
            "code": code,
            "msg": f"{prefix}: {message or 'unknown error'}",
            "lark_cli_available": True,
            "lark_cli_identity": identity,
            "lark_cli_returncode": result.get("returncode"),
        }
        if err.get("hint"):
            out["hint"] = err["hint"]
        if err.get("console_url"):
            out["console_url"] = err["console_url"]
        out["category"] = self._classify_cli_error(out)
        notice = self._friendly_cli_notice(out)
        if notice:
            out["notice"] = notice
        if data:
            out["lark_cli_output"] = data
        return out

    def _friendly_cli_notice(self, cli_result: dict | None) -> str:
        if not cli_result:
            return ""
        category = cli_result.get("category") or self._classify_cli_error(cli_result)
        if category == "cli_not_installed":
            return "lark-cli was not found, so Feishu authenticated export was skipped."

        console_url = cli_result.get("console_url", "")
        if category == "user_authorization_required":
            return (
                "lark-cli is installed, but the current user has not authorized the required Feishu scope. "
                "Run lark-cli auth login with the missing scope, then retry."
            )
        if category == "app_scope_missing":
            if console_url:
                return (
                    "lark-cli is installed, but the current Feishu app lacks wiki:node:read. "
                    f"Enable it here: {console_url}"
                )
            return "lark-cli is installed, but the current Feishu app lacks a required API scope."
        if category == "document_permission_denied":
            return (
                "lark-cli is installed and authorized, but the selected identity cannot access this Feishu document."
            )
        if category == "export_task_timeout":
            return (
                "lark-cli started a Feishu export task, but it did not finish inside the polling window. "
                "Retrying later may succeed."
            )
        if category in {"scope_or_permission_missing", "cli_export_failed", "cli_download_failed", "cli_get_node_failed"}:
            return (
                "lark-cli is installed, but Feishu rejected the authenticated export because a required scope "
                "or permission is missing."
            )
        return "lark-cli authenticated export failed; web-article-download used the fallback path."

    def _classify_cli_error(self, cli_result: dict | None) -> str:
        if not cli_result:
            return ""
        if cli_result.get("category"):
            return cli_result["category"]
        if not cli_result.get("lark_cli_available"):
            return "cli_not_installed"

        combined = " ".join(
            str(cli_result.get(key, ""))
            for key in ("msg", "hint", "console_url")
        ).lower()
        output = cli_result.get("lark_cli_output")
        if output:
            combined += " " + json.dumps(output, ensure_ascii=False).lower()

        if "need_user_authorization" in combined:
            return "user_authorization_required"
        if "app scope not enabled" in combined or "scope-apply" in combined:
            return "app_scope_missing"
        if "permission denied" in combined or "forbidden" in combined or "no permission" in combined:
            return "document_permission_denied"
        if "timed_out" in combined or "timeout" in combined or "polling window" in combined:
            return "export_task_timeout"
        if "scope" in combined or "permission" in combined:
            return "scope_or_permission_missing"
        return "cli_error"

    def _is_terminal_cli_error(self, cli_result: dict | None) -> bool:
        if not cli_result:
            return False
        category = cli_result.get("category") or self._classify_cli_error(cli_result)
        return category in _TERMINAL_CLI_CATEGORIES

    def _snapshot_files(self, directory: str) -> set[str]:
        if not os.path.isdir(directory):
            return set()
        return {
            os.path.join(root, name)
            for root, _, files in os.walk(directory)
            for name in files
        }

    def _find_new_or_named_file(
        self,
        directory: str,
        before: set[str],
        file_name: str | None,
    ) -> str | None:
        if file_name:
            named = os.path.join(directory, file_name)
            if os.path.exists(named):
                return named
        after = self._snapshot_files(directory)
        new_files = sorted(after - before, key=lambda p: os.path.getmtime(p), reverse=True)
        return new_files[0] if new_files else None

    def _fetch_public_page(self, url: str) -> dict:
        try:
            import requests
        except ImportError:
            return {
                "done": False,
                "code": 1001,
                "msg": "requests is required for Feishu public page fetching",
            }

        try:
            resp = requests.get(url, headers=_HEADERS, timeout=20)
            resp.raise_for_status()
            resp.encoding = resp.encoding or "utf-8"
            return {"done": True, "code": 0, "html": resp.text}
        except requests.exceptions.TooManyRedirects:
            return {
                "done": False,
                "code": 3001,
                "msg": (
                    "Feishu page redirected too many times. "
                    "This often means the link requires authenticated export "
                    "or a Feishu-specific downloader path."
                ),
            }
        except Exception as exc:
            return {
                "done": False,
                "code": 1002,
                "msg": f"Feishu public page request failed: {exc}",
            }

    def _find_best_source_url(self, html: str, page_url: str) -> str | None:
        anchors = self._extract_anchor_candidates(html, page_url)
        ranked: list[tuple[int, str]] = []
        for href, text in anchors:
            score = self._score_source_url(href, text)
            if score > 0:
                ranked.append((score, href))
        if not ranked:
            return None
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return ranked[0][1]

    def _extract_anchor_candidates(self, html: str, page_url: str) -> list[tuple[str, str]]:
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            return self._extract_regex_candidates(html)

        soup = BeautifulSoup(html, "lxml")
        seen: set[str] = set()
        results: list[tuple[str, str]] = []
        for anchor in soup.select("a[href]"):
            href = (anchor.get("href") or "").strip()
            if not href:
                continue
            href = unescape(urljoin(page_url, href))
            if href in seen:
                continue
            seen.add(href)
            results.append((href, anchor.get_text(" ", strip=True)))
        for href, text in self._extract_regex_candidates(html):
            if href in seen:
                continue
            seen.add(href)
            results.append((href, text))
        return results

    def _extract_regex_candidates(self, html: str) -> list[tuple[str, str]]:
        patterns = [
            r"https://mp\.weixin\.qq\.com/s/[^\s\"'<>]+",
            r"https://github\.com/[^\s\"'<>]+",
            r"https://raw\.githubusercontent\.com/[^\s\"'<>]+",
            r"https://[^\s\"'<>]+\.(?:pdf|docx|doc|md|txt|xlsx|csv)(?:\?[^\s\"'<>]+)?",
        ]
        results: list[tuple[str, str]] = []
        seen: set[str] = set()
        for pattern in patterns:
            for href in re.findall(pattern, html):
                href = unescape(href.strip())
                if href in seen:
                    continue
                seen.add(href)
                results.append((href, ""))
        return results

    def _score_source_url(self, href: str, text: str) -> int:
        if not href or "..." in href:
            return -1

        parsed = urlparse(href)
        host = (parsed.hostname or "").lower()
        if not host:
            return -1
        if host == "feishu.cn" or host.endswith(".feishu.cn") or host.endswith(".larksuite.com"):
            return -1

        score = 0
        if host == "mp.weixin.qq.com":
            score += 100
        elif host == "raw.githubusercontent.com":
            score += 90
        elif host == "github.com" or host.endswith(".github.io"):
            score += 80
        elif re.search(r"\.(pdf|docx|doc|md|txt|xlsx|csv)$", parsed.path.lower()):
            score += 70
        else:
            score += 20

        text_lower = (text or "").strip().lower()
        if any(hint in text_lower for hint in _SOURCE_TEXT_HINTS):
            score += 50
        if any(hint in text for hint in _LOW_PRIORITY_TEXT_HINTS):
            score -= 20
        return score

    def _dispatch_source(self, source_url: str, output_dir: str, mode: str) -> dict:
        from .file_downloader import FileDownloader
        from .github_downloader import GitHubDownloader
        from .wechat_downloader import WechatDownloader
        from .webpage_downloader import WebpageDownloader

        for downloader in (
            WechatDownloader(),
            GitHubDownloader(),
            FileDownloader(),
            WebpageDownloader(),
        ):
            if downloader.can_handle(source_url):
                return downloader.download(source_url, output_dir, mode=mode)
        return {"done": False, "code": 3002, "msg": f"No downstream downloader for {source_url}"}

    def _save_public_page(self, url: str, html: str, output_dir: str) -> dict:
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            return {
                "done": False,
                "code": 1001,
                "msg": "beautifulsoup4 is required for Feishu snapshot fallback",
            }

        soup = BeautifulSoup(html, "lxml")
        title = self._extract_title(soup) or "feishu_document"
        page_text = self._extract_text(soup)
        links = self._extract_external_links(soup, url)

        body = page_text.strip()
        if links:
            body += "\n\n---\n\n## External Links\n\n"
            body += "\n".join(f"- {href}" for href in links)

        article_dir = resolve_download_dir(output_dir, title)
        safe = safe_title(title)
        md_path = os.path.join(article_dir, f"{safe}.md")
        html_path = os.path.join(article_dir, f"{safe}.html")

        write_md_file(md_path, title, body, source_url=url)
        with open(html_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(html)

        return {
            "done": True,
            "code": 0,
            "file_path": md_path,
            "file_type": ".md",
            "title": title,
            "fetch_mode": "feishu_public_page",
            "files": {
                "md": md_path,
                "html": html_path,
            },
            "media_links": [],
            "msg": (
                "Saved a best-effort public Feishu page snapshot. "
                "For a complete export, prefer an upstream source link or a Feishu-authenticated export path."
            ),
        }

    def _extract_title(self, soup) -> str:
        for selector in ('meta[property="og:title"]', "h1", "title"):
            node = soup.select_one(selector)
            if not node:
                continue
            value = (node.get("content") or "").strip() if selector.startswith("meta") else node.get_text(" ", strip=True)
            if value and value.lower() != "docs":
                return value.replace(" - \u98de\u4e66\u4e91\u6587\u6863", "").strip()
        return ""

    def _extract_text(self, soup) -> str:
        for selector in (".page-main", ".page-main-item.editor", ".garr-container-docx", "main", "article", "body"):
            node = soup.select_one(selector)
            if not node:
                continue
            text = re.sub(r"\n{3,}", "\n\n", node.get_text("\n", strip=True))
            if text:
                return text
        return ""

    def _extract_external_links(self, soup, page_url: str) -> list[str]:
        seen: set[str] = set()
        links: list[str] = []
        page_host = (urlparse(page_url).hostname or "").lower()
        for anchor in soup.select("a[href]"):
            href = unescape(urljoin(page_url, (anchor.get("href") or "").strip()))
            host = (urlparse(href).hostname or "").lower()
            if not href or not host or host == page_host:
                continue
            if host == "feishu.cn" or host.endswith(".feishu.cn") or host.endswith(".larksuite.com"):
                continue
            if href in seen:
                continue
            seen.add(href)
            links.append(href)
        return links

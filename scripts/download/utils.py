#!/usr/bin/env python3
"""Download package shared utilities."""

from __future__ import annotations

import os
import re
import urllib.error
import urllib.request
from urllib.parse import unquote, urljoin, urlparse

FILE_EXTS = (".pdf", ".docx", ".doc", ".md", ".txt", ".xlsx", ".csv")

# WeChat article tail noise markers to strip from converted markdown.
NOISE_MARKERS = [
    "Scan with Weixin to",
    "微信扫一扫可打开此内容",
    "轻触阅读原文",
    "预览时标签不可点",
    "Got It",
    "Cancel",
    "Allow",
]

_WINDOWS_RESERVED = frozenset({
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})


def safe_title(title: str, max_len: int = 80) -> str:
    """Sanitize a string for use as a directory/file name on all platforms."""
    if not title:
        return "untitled"

    # Keep source readable: use escaped ranges instead of literal control bytes.
    result = re.sub(r"[\x00-\x1f\x7f]", "", str(title))
    result = re.sub(r'[\\/:*?"<>|]', "_", result)
    result = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", result)
    result = result.strip().strip(".").rstrip()
    result = re.sub(r"[_\s]{2,}", "_", result)

    if result.upper() in _WINDOWS_RESERVED:
        result = f"_{result}"

    if len(result) > max_len:
        result = result[:max_len].rstrip().rstrip(".")

    return result or "untitled"


def safe_filename(filename: str, default: str = "downloaded_file") -> str:
    """Sanitize a file name while preserving a normal extension."""
    filename = unquote(filename or "").replace("\\", "/").split("/")[-1]
    if not filename or filename in {".", ".."}:
        filename = default

    stem, ext = os.path.splitext(filename)
    safe_stem = safe_title(stem or default)
    safe_ext = re.sub(r"[^A-Za-z0-9.]", "", ext)[:16]
    return f"{safe_stem}{safe_ext}" if safe_ext else safe_stem


def filename_from_url(url: str, default: str = "downloaded_file") -> str:
    """Return a filesystem-safe filename inferred from a URL path."""
    parsed = urlparse(url)
    return safe_filename(os.path.basename(parsed.path), default=default)


def resolve_download_dir(base_dir: str, title: str) -> str:
    """Create and return the title-based subdirectory under ``base_dir``."""
    parent = os.path.abspath(os.path.expanduser(base_dir))
    s_title = safe_title(title) if title else "download"
    target_dir = os.path.join(parent, s_title)
    os.makedirs(target_dir, exist_ok=True)
    return target_dir


def write_md_file(filepath: str, title: str, body: str, *,
                  source_url: str = "", author: str = "",
                  publish_time: str = "", cover_url: str = "") -> None:
    """Write a markdown file with standard header fields."""
    with open(filepath, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# {title}\n\n")
        if source_url:
            f.write(f"来源: {source_url}\n\n")
        if author:
            f.write(f"作者: {author}\n\n")
        if publish_time:
            f.write(f"发布时间: {publish_time}\n\n")
        if cover_url:
            f.write(f"封面: {cover_url}\n\n")
        f.write("---\n\n")
        f.write(body or "")


def download_binary(url: str, output_path: str, *,
                    headers: dict | None = None,
                    timeout: int = 30) -> dict:
    """Download a binary file from url to output_path."""
    if headers is None:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
        }
    req = urllib.request.Request(url, headers=headers)
    try:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            content = resp.read()
        with open(output_path, "wb") as f:
            f.write(content)
        ext = os.path.splitext(output_path)[1].lower()
        return {"done": True, "code": 0, "file_path": output_path, "file_type": ext}
    except Exception as e:
        return {"done": False, "code": 1002, "msg": f"下载文件失败: {e}"}


def is_file_url(url: str) -> bool:
    """Check whether URL points to a directly downloadable file."""
    path = urlparse(url).path.lower()
    return any(path.endswith(ext) for ext in FILE_EXTS)


def normalize_html_for_images(html: str) -> str:
    """Convert WeChat img data-src attributes to src so html2text sees them."""
    def _replace(m):
        before = re.sub(r'\ssrc=""', "", m.group(1))
        url = m.group(2)
        after = re.sub(r'\ssrc="[^"]*"', "", m.group(3))
        return f'<img{before} src="{url}"{after}>'

    return re.sub(
        r'<img([^>]*?)\sdata-src="([^"]+)"([^>]*?)>',
        _replace,
        html,
        flags=re.IGNORECASE,
    )


def strip_tail_noise(markdown: str) -> str:
    """Remove WeChat article footer noise from converted markdown."""
    cut_positions = [markdown.find(marker) for marker in NOISE_MARKERS if marker in markdown]
    cut_positions = [p for p in cut_positions if p >= 0]
    if cut_positions:
        markdown = markdown[: min(cut_positions)]

    while "\n\n\n" in markdown:
        markdown = markdown.replace("\n\n\n", "\n\n")

    return markdown.strip()


def is_github_url(url: str) -> bool:
    """Check whether URL is a GitHub-related link."""
    host = (urlparse(url).hostname or "").lower()
    return host in {"github.com", "raw.githubusercontent.com", "gist.github.com"} or host.endswith(".github.io")


def _decode_response_body(resp) -> str:
    content = resp.read()
    head = content[:4096].decode("ascii", errors="ignore")
    meta = re.search(
        r'<meta[^>]+charset=["\']?\s*([A-Za-z0-9._-]+)',
        head,
        flags=re.IGNORECASE,
    )
    charset = meta.group(1) if meta else (resp.headers.get_content_charset() or "utf-8")
    return content.decode(charset, errors="replace")


def fetch_with_beautifulsoup(url: str, *,
                             headers: dict | None = None,
                             timeout: int = 20) -> dict:
    """Fetch and parse a webpage using HTTP + BeautifulSoup."""
    if headers is None:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html = _decode_response_body(resp)
    except Exception as e:
        return {"done": False, "code": 1002, "msg": f"网页请求失败: {e}"}

    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "lxml")

        for tag in soup.select("nav, header, footer, aside, .ad, .sidebar, .comment"):
            tag.decompose()

        title = ""
        title_el = soup.select_one("h1") or soup.select_one("title")
        if title_el:
            title = title_el.get_text(strip=True)

        content_el = (soup.select_one("article")
                      or soup.select_one("main")
                      or soup.select_one(".content")
                      or soup.body)
        content_text = ""
        if content_el:
            content_text = content_el.get_text(separator="\n", strip=True)

        media_links: list[str] = []
        if content_el:
            for img in content_el.select("img"):
                src = img.get("data-src") or img.get("src", "")
                if not src or src.startswith("data:"):
                    continue
                media_links.append(urljoin(url, src))

        return {"done": True, "title": title, "content_text": content_text,
                "media_links": media_links}
    except ImportError:
        return {"done": False, "code": 1001,
                "msg": "beautifulsoup4 not installed", "raw_html": html}

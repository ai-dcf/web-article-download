#!/usr/bin/env python3
"""WebpageDownloader -- handles generic web page downloads."""

import os

from .base import BaseDownloader
from .utils import safe_title, write_md_file, fetch_with_beautifulsoup, resolve_download_dir
from .scrapling_helper import try_scrapling_fetch


class WebpageDownloader(BaseDownloader):
    """Download generic web pages as .md files."""

    def can_handle(self, url: str) -> bool:
        """Always returns True -- this is the fallback downloader."""
        return True

    def download(self, url: str, output_dir: str, *,
                 mode: str = "auto") -> dict:
        if mode != "basic":
            scrapling_result = try_scrapling_fetch(url, output_dir)
            if scrapling_result is not None:
                return scrapling_result

        # Fallback: BeautifulSoup
        bs_result = fetch_with_beautifulsoup(url)
        if not bs_result.get("done"):
            # If BS failed due to import error, save raw HTML
            raw_html = bs_result.get("raw_html")
            if raw_html:
                article_dir = resolve_download_dir(output_dir, "webpage_raw")
                filepath = os.path.join(article_dir, "webpage_raw.html")
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(raw_html)
                return {"done": True, "code": 0, "file_path": filepath,
                        "file_type": ".html",
                        "msg": "未安装 beautifulsoup4，已保存原始HTML"}
            return bs_result

        title = bs_result.get("title", "webpage")
        content_text = bs_result.get("content_text", "")
        media_links = bs_result.get("media_links", [])

        body = content_text
        if media_links:
            body += "\n\n---\n\n## 媒体资源\n\n"
            for link in media_links:
                body += f"- {link}\n"

        article_dir = resolve_download_dir(output_dir, title or "webpage")
        s_title = safe_title(title) if title else "webpage"
        filepath = os.path.join(article_dir, f"{s_title}.md")
        write_md_file(filepath, title, body, source_url=url)

        return {"done": True, "code": 0, "file_path": filepath,
                "file_type": ".md", "title": title,
                "media_links": media_links,
                "fetch_mode": "beautifulsoup"}

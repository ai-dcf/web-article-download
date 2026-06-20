#!/usr/bin/env python3
"""URLDispatcher -- routes URLs to the appropriate downloader."""

from typing import Optional

from .base import BaseDownloader
from .feishu_downloader import FeishuDownloader
from .file_downloader import FileDownloader
from .wechat_downloader import WechatDownloader
from .github_downloader import GitHubDownloader
from .webpage_downloader import WebpageDownloader
from .result_schema import finalize_result


class URLDispatcher:
    """Route URLs to the first matching downloader.

    Order matters: more specific matchers first, generic fallback last.
    Default chain: [WechatDownloader, GitHubDownloader, FileDownloader,
                    WebpageDownloader(fallback)]

    GitHub before File: raw.githubusercontent.com/.../README.md
    should route to GitHubDownloader, not FileDownloader (.md extension).
    """

    def __init__(self, downloaders: Optional[list] = None):
        if downloaders is None:
            self._downloaders: list[BaseDownloader] = [
                WechatDownloader(),
                GitHubDownloader(),
                FeishuDownloader(),
                FileDownloader(),
                WebpageDownloader(),  # must be last (can_handle() -> True)
            ]
        else:
            self._downloaders = list(downloaders)

    def dispatch(self, url: str, output_dir: str, *,
                 mode: str = "auto") -> dict:
        """Find the first downloader that can handle the URL and execute it."""
        for downloader in self._downloaders:
            if downloader.can_handle(url):
                result = downloader.download(url, output_dir, mode=mode)
                return finalize_result(
                    result,
                    source_url=url,
                    downloader=downloader.__class__.__name__,
                )

        raise ValueError(f"No downloader found for URL: {url}")

    def register(self, downloader: BaseDownloader,
                 before: Optional[type] = None,
                 after: Optional[type] = None) -> None:
        """Register a custom downloader into the chain.

        If neither before nor after is specified, insert before the
        fallback (WebpageDownloader).
        """
        if before is not None:
            for i, d in enumerate(self._downloaders):
                if isinstance(d, before):
                    self._downloaders.insert(i, downloader)
                    return
        if after is not None:
            for i, d in enumerate(self._downloaders):
                if isinstance(d, after):
                    self._downloaders.insert(i + 1, downloader)
                    return
        # Default: insert before the last (fallback) downloader
        if self._downloaders and isinstance(self._downloaders[-1], WebpageDownloader):
            self._downloaders.insert(-1, downloader)
        else:
            self._downloaders.append(downloader)

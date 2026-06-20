#!/usr/bin/env python3
"""Download package -- URL-type-aware download dispatcher.

Usage:
    from download import URLDispatcher
    dispatcher = URLDispatcher()
    result = dispatcher.dispatch(url, output_dir, mode="auto")
"""

from .base import BaseDownloader
from .dispatcher import URLDispatcher
from .feishu_downloader import FeishuDownloader
from .file_downloader import FileDownloader
from .wechat_downloader import WechatDownloader
from .github_downloader import GitHubDownloader
from .webpage_downloader import WebpageDownloader
from .result_schema import finalize_result
from .utils import safe_title, write_md_file, download_binary

__all__ = [
    "BaseDownloader",
    "URLDispatcher",
    "FeishuDownloader",
    "FileDownloader",
    "WechatDownloader",
    "GitHubDownloader",
    "WebpageDownloader",
    "finalize_result",
    "safe_title",
    "write_md_file",
    "download_binary",
]

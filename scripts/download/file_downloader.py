#!/usr/bin/env python3
"""FileDownloader -- handles direct file URLs (.pdf, .docx, etc.)."""

import os

from .base import BaseDownloader
from .utils import is_file_url, download_binary, filename_from_url, resolve_download_dir


class FileDownloader(BaseDownloader):
    """Download files from direct file URLs."""

    def can_handle(self, url: str) -> bool:
        return is_file_url(url)

    def download(self, url: str, output_dir: str, *,
                 mode: str = "auto") -> dict:
        filename = filename_from_url(url)
        dir_title = os.path.splitext(filename)[0] or filename
        article_dir = resolve_download_dir(output_dir, dir_title)
        filepath = os.path.join(article_dir, filename)
        return download_binary(url, filepath)

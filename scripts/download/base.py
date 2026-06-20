#!/usr/bin/env python3
"""BaseDownloader ABC -- Strategy pattern interface for all downloaders."""

from abc import ABC, abstractmethod


class BaseDownloader(ABC):
    """All platform downloaders must implement this interface."""

    @abstractmethod
    def can_handle(self, url: str) -> bool:
        """Return True if this downloader supports the given URL.

        Must be fast (no network calls). Only inspect URL string.
        """

    @abstractmethod
    def download(self, url: str, output_dir: str, *,
                 mode: str = "auto") -> dict:
        """Execute the download.

        Args:
            url: The URL to download.
            output_dir: Directory to write output files into (guaranteed to exist).
            mode: "auto" (try scrapling, fallback), "scrapling" (force scrapling),
                  "basic" (skip scrapling entirely).

        Returns:
            dict with at least {"done": bool, "code": int}.
            On success: {"done": True, "code": 0, "file_path": str, "file_type": str, ...}
            On failure: {"done": False, "code": int, "msg": str}
        """

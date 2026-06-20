#!/usr/bin/env python3
"""GitHubDownloader -- handles GitHub URLs (raw, blob, release, repo, gist, etc.)."""

import json
import os
import urllib.request
import urllib.error
from urllib.parse import urlparse

from .base import BaseDownloader
from .utils import safe_filename, safe_title, download_binary, filename_from_url, is_github_url, resolve_download_dir
from .scrapling_helper import try_scrapling_fetch


class GitHubDownloader(BaseDownloader):
    """Download content from GitHub URLs."""

    def can_handle(self, url: str) -> bool:
        return is_github_url(url)

    def download(self, url: str, output_dir: str, *,
                 mode: str = "auto") -> dict:
        kind, owner, repo, info = _parse_github_url(url)

        # GitHub Pages -> delegate to WebpageDownloader via lazy import
        if kind == "github_pages":
            from .webpage_downloader import WebpageDownloader
            return WebpageDownloader().download(url, output_dir, mode=mode)

        # Raw file -> direct download
        if kind == "raw_file":
            filename = filename_from_url(url)
            dir_title = os.path.splitext(filename)[0] or filename
            article_dir = resolve_download_dir(output_dir, dir_title)
            return download_binary(url, os.path.join(article_dir, filename))

        # Blob -> convert to raw URL and download
        if kind == "blob":
            branch = info.get("branch", "main")
            filepath = info.get("filepath", "")
            raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{filepath}"
            filename = safe_filename(filepath.split("/")[-1])
            dir_title = f"{repo}_{os.path.splitext(filename)[0]}"
            article_dir = resolve_download_dir(output_dir, dir_title)
            result = download_binary(raw_url, os.path.join(article_dir, filename))
            if result.get("done"):
                result["github_type"] = "blob"
            return result

        # Release -> direct download
        if kind == "release":
            filename = safe_filename(info.get("filename", filename_from_url(url)))
            tag = info.get("tag", "")
            dir_title = f"{repo}_{tag}_{os.path.splitext(filename)[0]}"
            article_dir = resolve_download_dir(output_dir, dir_title)
            return download_binary(url, os.path.join(article_dir, filename))

        # Gist -> scrapling then GitHub API fallback
        if kind == "gist":
            return self._download_gist(url, output_dir, owner, repo, info, mode)

        # Tree directory -> try README.md, fallback scrapling
        if kind == "tree_dir":
            return self._download_tree_dir(url, output_dir, owner, repo, info, mode)

        # Repo home -> scrapling README, fallback raw README
        if kind == "repo_home":
            return self._download_repo_home(url, output_dir, owner, repo, mode)

        return {"done": False, "code": 1002,
                "msg": f"不支持的 GitHub URL 类型: {kind}"}

    def _should_try_scrapling(self, mode: str) -> bool:
        return mode != "basic"

    def _download_gist(self, url, output_dir, owner, repo, info, mode):
        if self._should_try_scrapling(mode):
            scrapling_result = try_scrapling_fetch(url, output_dir)
            if scrapling_result is not None:
                scrapling_result["github_type"] = "gist"
                return scrapling_result

        # Fallback: GitHub API for gist content
        gist_id = repo if repo else info.get("gist_id", "")
        if gist_id:
            api_url = f"https://api.github.com/gists/{gist_id}"
            try:
                req = urllib.request.Request(api_url, headers={"User-Agent": "Python"})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                files = data.get("files", {})
                if files:
                    first_file = next(iter(files.values()))
                    content = first_file.get("content", "")
                    filename = first_file.get("filename", "gist_file")
                    article_dir = resolve_download_dir(output_dir, f"gist_{gist_id}")
                    s_name = safe_title(filename)
                    filepath = os.path.join(article_dir, s_name)
                    with open(filepath, "w", encoding="utf-8") as f:
                        f.write(content)
                    return {"done": True, "code": 0, "file_path": filepath,
                            "file_type": os.path.splitext(filename)[1].lower() or ".md",
                            "title": filename, "github_type": "gist"}
            except Exception:
                pass
        return {"done": False, "code": 1002,
                "msg": "Gist 下载失败，Scrapling 和 GitHub API 均不可用"}

    def _download_tree_dir(self, url, output_dir, owner, repo, info, mode):
        branch = info.get("branch", "main")
        dirpath = info.get("dirpath", "")
        readme_path = f"{dirpath}/README.md" if dirpath else "README.md"
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{readme_path}"
        article_dir = resolve_download_dir(output_dir, f"{owner}_{repo}")
        filename = f"{safe_title(owner + '_' + repo)}_README.md"
        result = download_binary(raw_url, os.path.join(article_dir, filename))
        if result.get("done"):
            result["github_type"] = "tree_dir"
            return result
        # Fallback: scrapling
        if self._should_try_scrapling(mode):
            scrapling_result = try_scrapling_fetch(url, output_dir)
            if scrapling_result is not None:
                scrapling_result["github_type"] = "tree_dir"
                return scrapling_result
        return {"done": False, "code": 1002,
                "msg": f"目录 README 下载失败: {raw_url}"}

    def _download_repo_home(self, url, output_dir, owner, repo, mode):
        if self._should_try_scrapling(mode):
            scrapling_result = try_scrapling_fetch(url, output_dir)
            if scrapling_result is not None:
                scrapling_result["github_type"] = "repo_home"
                return scrapling_result

        # Fallback: raw README.md (main / master)
        for branch in ("main", "master"):
            raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/README.md"
            try:
                req = urllib.request.Request(raw_url, headers={
                    "User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    content = resp.read().decode("utf-8")
                if content.strip():
                    article_dir = resolve_download_dir(output_dir, f"{owner}_{repo}")
                    s_title = safe_title(repo)
                    filepath = os.path.join(article_dir, f"{s_title}_README.md")
                    with open(filepath, "w", encoding="utf-8") as f:
                        f.write(f"# {owner}/{repo}\n\n来源: {url}\n\n---\n\n")
                        f.write(content)
                    return {"done": True, "code": 0, "file_path": filepath,
                            "file_type": ".md", "title": f"{owner}/{repo}",
                            "github_type": "repo_home"}
            except (urllib.error.HTTPError, urllib.error.URLError):
                continue

        return {"done": False, "code": 1002,
                "msg": f"GitHub 仓库 {owner}/{repo} README 下载失败"}


def _parse_github_url(url: str) -> tuple:
    """Parse GitHub URL, return (kind, owner, repo, info_dict).

    Kind is one of: raw_file, blob, release, repo_home, tree_dir,
    gist, github_pages.
    """
    parsed = urlparse(url)
    host = parsed.hostname or ""
    path = parsed.path.rstrip("/")

    # Raw file
    if host == "raw.githubusercontent.com":
        parts = path.strip("/").split("/")
        if len(parts) >= 4:
            return ("raw_file", parts[0], parts[1],
                    {"branch": parts[2], "filepath": "/".join(parts[3:])})
        return ("raw_file", "", "", {})

    # Gist
    if host == "gist.github.com":
        parts = path.strip("/").split("/")
        if len(parts) >= 2 and parts[1]:
            return ("gist",
                    parts[0] if parts[0] != "gist.github.com" else "",
                    parts[1], {})
        return ("gist", "", "", {})

    # GitHub Pages
    if host.endswith(".github.io"):
        return ("github_pages", "", "", {})

    # github.com paths
    parts = path.strip("/").split("/")
    if len(parts) < 2 or not parts[0] or not parts[1]:
        return ("repo_home", "", "", {})

    owner, repo = parts[0], parts[1]

    if len(parts) >= 6 and parts[2] == "releases" and parts[3] == "download":
        return ("release", owner, repo,
                {"tag": parts[4], "filename": parts[5]})

    if len(parts) >= 5 and parts[2] == "blob":
        return ("blob", owner, repo,
                {"branch": parts[3], "filepath": "/".join(parts[4:])})

    if len(parts) >= 5 and parts[2] == "tree":
        return ("tree_dir", owner, repo,
                {"branch": parts[3], "dirpath": "/".join(parts[4:])})

    return ("repo_home", owner, repo, {})
